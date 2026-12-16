"""Reuse supervisor initialisation, but run the original checks on every request."""

import hashlib
import io
import os
import socket
import stat
import threading
from pathlib import Path

from django.core.management import call_command
from django.db import connections

from .worker_probe import SOCKET_PATH


def secret_fingerprint():
    # This is the only file-backed setting consumed at settings import. Fail closed
    # on changes, rather than allowing a warm process to conceal a missing/rotated file.
    name = os.getenv("RESUME_AI_API_KEY_FILE", "").strip()
    if not name:
        return None
    return hashlib.sha256(Path(name).read_bytes()).digest()


def full_local_health_check():
    # Django database connections are thread-local. These calls do not close the
    # processing loop's connection, and force the same new connection as a cold probe.
    connections.close_all()
    try:
        call_command(
            "check_resume_operations",
            local_worker=True,
            skip_checks=False,
            stdout=io.StringIO(),
            stderr=io.StringIO(),
        )
    finally:
        connections.close_all()


class WorkerProbeServer:
    def __init__(self, path=SOCKET_PATH):
        self.path = Path(path)
        self.secret = secret_fingerprint()
        self.stopped = threading.Event()
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        if self.path.exists() or self.path.is_symlink():
            info = self.path.lstat()
            if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid():
                self.socket.close()
                raise RuntimeError("Unsafe worker probe path")
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as previous:
                previous.settimeout(1)
                try:
                    previous.connect(str(self.path))
                except ConnectionRefusedError:
                    self.path.unlink()
                else:
                    self.socket.close()
                    raise RuntimeError("Worker probe already running")
        self.socket.bind(str(self.path))
        self.path.chmod(0o600)
        self.socket.listen(1)
        self.socket.settimeout(0.2)
        self.thread = threading.Thread(target=self.serve, name="resume-health-check", daemon=True)
        self.thread.start()

    def serve(self):
        while not self.stopped.is_set():
            try:
                client, _ = self.socket.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with client:
                client.settimeout(10)
                answer = b"unhealthy\n"
                try:
                    if client.recv(16) == b"check\n" and self.secret == secret_fingerprint():
                        full_local_health_check()
                        answer = b"healthy\n"
                except Exception:
                    # No database error text, configuration values or secret contents in logs.
                    pass
                try:
                    client.sendall(answer)
                except OSError:
                    pass

    def close(self):
        self.stopped.set()
        self.socket.close()
        self.thread.join(timeout=1)
        if not self.thread.is_alive():
            self.path.unlink(missing_ok=True)
