import os
import socket
from unittest.mock import patch

import pytest
from django.core.management.base import SystemCheckError
from django.db import OperationalError
from talent.worker_probe import healthy
from talent.worker_probe_server import WorkerProbeServer, full_local_health_check

pytestmark = pytest.mark.skipif(not hasattr(socket, "SO_PEERCRED"), reason="Linux peer credentials")


def test_each_probe_runs_full_checks_and_stops_with_server(tmp_path):
    path = str(tmp_path / "health.sock")
    with patch("talent.worker_probe_server.full_local_health_check") as check:
        server = WorkerProbeServer(path)
        try:
            assert healthy(path, expected_pid=os.getpid())
            assert healthy(path, expected_pid=os.getpid())
            assert check.call_count == 2
            assert not healthy(path, expected_pid=os.getpid() + 1)
        finally:
            server.close()
        assert not healthy(path, expected_pid=os.getpid())


@pytest.mark.parametrize("error", [SystemCheckError("synthetic"), OperationalError("synthetic")])
def test_database_and_system_check_failures_are_not_success(tmp_path, error):
    path = str(tmp_path / "health.sock")
    with patch("talent.worker_probe_server.full_local_health_check", side_effect=error):
        server = WorkerProbeServer(path)
        try:
            assert not healthy(path, expected_pid=os.getpid())
        finally:
            server.close()


def test_original_checks_and_fresh_database_connection_are_required():
    with patch("talent.worker_probe_server.call_command") as command, patch(
        "talent.worker_probe_server.connections.close_all"
    ) as close:
        full_local_health_check()
        assert close.call_count == 2
        assert command.call_args.args == ("check_resume_operations",)
        assert command.call_args.kwargs["local_worker"] is True
        assert command.call_args.kwargs["skip_checks"] is False


def test_connection_closes_when_original_check_fails():
    with patch("talent.worker_probe_server.call_command", side_effect=OperationalError), patch(
        "talent.worker_probe_server.connections.close_all"
    ) as close:
        with pytest.raises(OperationalError):
            full_local_health_check()
        assert close.call_count == 2


def test_unsafe_socket_permissions_and_changed_secret_fail_closed(tmp_path):
    path = str(tmp_path / "health.sock")
    with patch("talent.worker_probe_server.secret_fingerprint", return_value=b"initial") as secret:
        server = WorkerProbeServer(path)
        try:
            os.chmod(path, 0o666)
            assert not healthy(path, expected_pid=os.getpid())
            os.chmod(path, 0o600)
            secret.return_value = b"changed"
            assert not healthy(path, expected_pid=os.getpid())
        finally:
            server.close()


def test_existing_regular_file_is_never_removed(tmp_path):
    path = tmp_path / "health.sock"
    path.write_text("preserve")
    with pytest.raises(RuntimeError, match="Unsafe"):
        WorkerProbeServer(str(path))
    assert path.read_text() == "preserve"



def test_primary_worker_identity_does_not_mistake_tini_for_python():
    from pathlib import Path

    from talent.worker_probe import supervisor_pid

    commands = {
        "/proc/1/cmdline": b"docker-init\0--\0python\0manage.py\0run_resume_worker\0",
        "/proc/7/cmdline": b"python\0manage.py\0run_resume_worker\0",
    }
    with patch.object(Path, "read_text", return_value="7 19"), patch.object(
        Path, "read_bytes", autospec=True, side_effect=lambda path: commands[str(path)]
    ):
        assert supervisor_pid() == 7
