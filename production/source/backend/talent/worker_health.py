"""Cheap process-local liveness probe; deliberately imports no Django or parser libraries."""

import json
import os
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_PATH = "/tmp/enter-resume-worker-heartbeat.json"


def write_heartbeat(state, max_age, path=None):
    target = Path(path or os.getenv("RESUME_WORKER_HEARTBEAT_FILE", DEFAULT_PATH))
    data = {"pid": os.getpid(), "seen": time.monotonic(), "max_age": max_age, "state": state}
    descriptor, name = tempfile.mkstemp(prefix=target.name + ".", dir=target.parent)
    try:
        with os.fdopen(descriptor, "w") as stream:
            json.dump(data, stream)
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)


def healthy(path=None):
    try:
        target = Path(path or os.getenv("RESUME_WORKER_HEARTBEAT_FILE", DEFAULT_PATH))
        data = json.loads(target.read_text())
        pid = data["pid"]
        if type(pid) is not int or pid <= 0:
            return False
        os.kill(pid, 0)
        age = time.monotonic() - data["seen"]
        return data["state"] in {"idle", "processing"} and 0 <= age <= min(
            float(data["max_age"]), 3600
        )
    except (OSError, ValueError, TypeError, KeyError):
        return False


if __name__ == "__main__":
    sys.exit(0 if healthy() else 1)
