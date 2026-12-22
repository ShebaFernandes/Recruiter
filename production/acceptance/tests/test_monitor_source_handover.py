"""The signup alert update must preserve the old monitor until an exact replacement."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from monitor_source_handover import replace_monitor  # noqa: E402


def test_monitor_update_and_rollback_preserve_permissions(tmp_path, monkeypatch):
    target = tmp_path / "monitor_safe.py"
    target.write_bytes(b"existing monitor\n")
    target.chmod(0o600)
    monkeypatch.setattr(os, "chown", lambda *args: None)
    monkeypatch.setattr(
        "monitor_source_handover.subprocess.check_output",
        lambda *args, **kwargs: "active\n",
    )
    monkeypatch.setattr(
        "monitor_source_handover.Path.lstat",
        lambda path: type("Info", (), {
            "st_mode": target.stat().st_mode, "st_nlink": 1, "st_uid": 0, "st_gid": 0,
        })(),
    )
    replace_monitor(target, b"existing monitor\n", b"signup alert monitor\n")
    assert target.read_bytes() == b"signup alert monitor\n"
    assert target.stat().st_mode & 0o777 == 0o600
    replace_monitor(target, b"signup alert monitor\n", b"existing monitor\n", require_timer=False)
    assert target.read_bytes() == b"existing monitor\n"


def test_monitor_drift_blocks_replacement(tmp_path, monkeypatch):
    target = tmp_path / "monitor_safe.py"
    target.write_bytes(b"different\n")
    monkeypatch.setattr(
        "monitor_source_handover.Path.lstat",
        lambda path: type("Info", (), {
            "st_mode": target.stat().st_mode, "st_nlink": 1, "st_uid": 0, "st_gid": 0,
        })(),
    )
    with pytest.raises(RuntimeError, match="monitor_source_drift"):
        replace_monitor(target, b"expected\n", b"new\n", require_timer=False)
    assert target.read_bytes() == b"different\n"
