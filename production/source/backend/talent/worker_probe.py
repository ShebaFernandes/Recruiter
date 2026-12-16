"""Stdlib-only client for the resume supervisor's full health validation."""

import os
import socket
import stat
import struct
from pathlib import Path

SOCKET_PATH = "/tmp/enter-resume-worker-probe.sock"


def supervisor_pid():
    """Accept only the container's primary worker, never a parsing child."""
    candidates = [1]
    try:
        candidates += [int(value) for value in Path("/proc/1/task/1/children").read_text().split()]
        for pid in candidates:
            args = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
            if (
                args
                and Path(args[0].decode()).name.startswith("python")
                and b"run_resume_worker" in args
                and any(Path(arg.decode()).name == "manage.py" for arg in args if arg)
            ):
                return pid
    except (OSError, UnicodeError, ValueError):
        return None
    return None


def healthy(path=SOCKET_PATH, *, expected_pid=None):
    """No heartbeat cache: a success requires this request's full server check."""
    try:
        info = Path(path).lstat()
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid():
            return False
        if stat.S_IMODE(info.st_mode) != 0o600:
            return False
        expected_pid = expected_pid or supervisor_pid()
        if not expected_pid:
            return False
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(10)
            client.connect(path)
            pid, uid, _ = struct.unpack(
                "3i", client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            )
            if pid != expected_pid or uid != os.geteuid():
                return False
            client.sendall(b"check\n")
            return client.recv(16) == b"healthy\n"
    except (OSError, ValueError, struct.error):
        return False


def main():
    return 0 if healthy() else 1
