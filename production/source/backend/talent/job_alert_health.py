"""Private warm readiness RPC; every success performs the original fresh checks.

The probe client imports only the standard library. No cached readiness, mail
sending, network listener or production timeout/configuration change is involved.
"""

import copy
import io
import os
import secrets
import socket
import socketserver
import stat
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

DIRECTORY = Path('/tmp/enter-job-alert-health')
SOCKET = DIRECTORY / 'probe.sock'
TIMEOUT = 10  # Existing Docker probe timeout; strict deployment margin stays <5s.


def healthy(path=SOCKET, timeout=TIMEOUT):
    nonce = secrets.token_hex(16).encode()
    deadline = time.monotonic() + timeout
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(timeout)
            client.connect(str(path))
            client.sendall(nonce + b'\n')
            response = b''
            while b'\n' not in response and len(response) < 64:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                client.settimeout(remaining)
                chunk = client.recv(64 - len(response))
                if not chunk:
                    break
                response += chunk
            return response == nonce + b' OK\n'
    except OSError:
        return False


def fresh_readiness(real_delivery, deadline=None):
    # These imports run inside the already initialized worker, never the client.
    from django.core.management import call_command
    from django.db import connection, transaction

    deadline = min(deadline or float("inf"), time.monotonic() + TIMEOUT)
    connection.close()  # Do not accept a cached connection/readiness result.
    original = connection.settings_dict
    connection.settings_dict = copy.deepcopy(original)
    if connection.vendor == 'postgresql':
        options = connection.settings_dict.setdefault('OPTIONS', {})
        options['connect_timeout'] = min(int(options.get('connect_timeout') or TIMEOUT), TIMEOUT)

    statement_ms = 0

    def bounded(execute, sql, params, many, context):
        remaining = int((deadline - time.monotonic()) * 1000)
        if remaining <= 0:
            raise TimeoutError('readiness deadline')
        # Each fresh query shares the same original ten-second request bound.
        if connection.vendor == 'postgresql':
            limit = min(remaining, statement_ms) if statement_ms > 0 else remaining
            execute("SELECT set_config('statement_timeout', %s, true)",
                    [str(limit)], False, context)
        return execute(sql, params, many, context)

    try:
        with transaction.atomic():
            if connection.vendor == 'postgresql':
                with connection.cursor() as cursor:
                    cursor.execute('SET TRANSACTION READ ONLY')
                    cursor.execute("SELECT setting::bigint FROM pg_settings "
                                   "WHERE name='statement_timeout'")
                    statement_ms = cursor.fetchone()[0]
            with connection.execute_wrapper(bounded):
                call_command('check_candidate_job_alerts', worker=True,
                             real_delivery=real_delivery, skip_checks=False, stdout=io.StringIO())
        if time.monotonic() >= deadline:
            raise TimeoutError('readiness deadline')
    finally:
        connection.close()
        connection.settings_dict = original


@contextmanager
def warm_health(real_delivery, path=SOCKET, check=None):
    """One serialized bounded check at a time, independent of the delivery loop."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    info = path.parent.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise RuntimeError('unsafe readiness directory')
    if path.exists() or path.is_symlink():
        info = path.lstat()
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid():
            raise RuntimeError('unsafe readiness socket')
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
            try:
                probe.connect(str(path))
            except ConnectionRefusedError:
                path.unlink()  # Only an owned, demonstrably stale socket.
            else:
                raise RuntimeError('readiness server already running')

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            self.request.settimeout(TIMEOUT)
            try:
                deadline = time.monotonic() + TIMEOUT
                nonce = b''
                while len(nonce) < 33:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return
                    self.request.settimeout(remaining)
                    chunk = self.request.recv(33 - len(nonce))
                    if not chunk:
                        return
                    nonce += chunk
                if len(nonce) != 33 or nonce[-1:] != b'\n':
                    return
                if any(c not in b'0123456789abcdef' for c in nonce[:-1]):
                    return
                try:
                    if check:
                        check(real_delivery)
                    else:
                        fresh_readiness(real_delivery, deadline=deadline)
                    status = b' OK\n'
                except Exception:
                    status = b' FAIL\n'  # Never expose settings, query values or errors.
                self.wfile.write(nonce[:-1] + status)
            except OSError:
                pass

    with socketserver.UnixStreamServer(str(path), Handler) as server:
        path.chmod(0o600)
        thread = threading.Thread(target=server.serve_forever,
                                  kwargs={'poll_interval': 0.1}, daemon=True)
        thread.start()
        try:
            yield
        finally:
            server.shutdown()
            thread.join(timeout=TIMEOUT)
            path.unlink(missing_ok=True)


def main(args):
    if not args:
        return 0 if healthy() else 1
    if args != ['--worker']:
        return 2
    # Wrap the existing delivery command; do not change its loop/catalog/settings.
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    import django
    django.setup()
    from django.core.management import call_command
    with warm_health(real_delivery=True):
        call_command('run_candidate_job_alerts', loop=True, skip_checks=False)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
