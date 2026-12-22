"""Atomically replace the existing monitor source while preserving rollback bytes."""

import os
import stat
import subprocess
from pathlib import Path


def replace_monitor(path, expected, replacement, *, require_timer=True):
    path = Path(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != 0:
        raise RuntimeError("unsafe_monitor_source")
    if path.read_bytes() != expected:
        raise RuntimeError("monitor_source_drift")
    if require_timer and subprocess.check_output(
        ["systemctl", "is-active", "enter-monitor.timer"], text=True, timeout=15
    ).strip() != "active":
        raise RuntimeError("monitor_timer_inactive")
    pending = path.with_name(path.name + ".google-signup-r2.pending")
    descriptor = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(replacement)
            stream.flush()
            os.fsync(stream.fileno())
        os.chown(pending, info.st_uid, info.st_gid)
        os.chmod(pending, stat.S_IMODE(info.st_mode))
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)
