"""Shared job-alert replacement/rollback logic. No production CLI or implicit activation.

The local rehearsal calls this exact controller against an isolated Compose project.
A future authorised production adapter must supply real admission/monitor gates;
this module never changes health checks, limits, schema or queue contents.
"""

import copy
import os
import stat
import tempfile
import time
from datetime import datetime
from pathlib import Path


class GateError(RuntimeError):
    pass


class RollbackError(RuntimeError):
    pass


def require(condition, code):
    if not condition:
        raise GateError(code)


def environment(entries):
    result = {}
    for entry in entries or []:
        key, separator, value = entry.partition("=")
        require(separator and key and key not in result, "ambiguous_environment")
        result[key] = value
    return result


def unordered_unique(items):
    values = list(items or [])
    require(len(values) == len(set(values)), "duplicate_unordered_setting")
    return sorted(values)


def normal_mounts(mounts):
    result = {}
    for item in mounts:
        destination = item["Destination"]
        require(destination not in result, "duplicate_mount_destination")
        result[destination] = item
    return result


def runtime_signature(row):
    config = copy.deepcopy(row["Config"])
    for key in ["Image", "Hostname", "Labels"]:
        config.pop(key, None)
    config["Env"] = environment(config.get("Env"))
    # Compose regenerates bookkeeping labels; retain project/service and all custom labels.
    config["Labels"] = {
        key: value
        for key, value in row["Config"].get("Labels", {}).items()
        if key
        not in {
            "com.docker.compose.config-hash",
            "com.docker.compose.image",
            "com.docker.compose.replace",
            "com.docker.compose.version",
        }
    }
    host = copy.deepcopy(row["HostConfig"])
    # These are sets of bindings/capabilities; command, DNS and security-option order
    # remain strict. Do not sort arbitrary lists or normalise away real differences.
    for key in ["Binds", "CapAdd", "CapDrop"]:
        host[key] = unordered_unique(host.get(key))
    return {"config": config, "host": host, "mounts": normal_mounts(row["Mounts"])}


def validate_replacement(before, after, image):
    require(after["Image"] == image, "unexpected_image")
    require(after["State"]["Running"], "worker_not_running")
    generated = before["Config"].get("Hostname") == before["Id"][:12]
    if generated:
        require(after["Config"].get("Hostname") == after["Id"][:12], "generated_hostname_changed")
    else:
        require(
            before["Config"].get("Hostname") == after["Config"].get("Hostname"),
            "custom_hostname_changed",
        )
    require(runtime_signature(before) == runtime_signature(after), "runtime_configuration_changed")


def validate_others(before, after, target):
    require(len({r["Name"] for r in before}) == len(before), "duplicate_container_inventory")
    require(len({r["Name"] for r in after}) == len(after), "duplicate_container_inventory")
    old = {row["Name"]: row for row in before if row["Name"] != target}
    new = {row["Name"]: row for row in after if row["Name"] != target}
    require(old.keys() == new.keys(), "other_service_inventory_changed")
    for name, row in old.items():
        current = new[name]
        require(
            all(row[key] == current[key] for key in ["Id", "Image"]),
            "other_service_identity_changed",
        )
        require(
            row["State"]["StartedAt"] == current["State"]["StartedAt"], "other_service_restarted"
        )
        require(current["State"]["Running"], "other_service_stopped")
        require(
            current["State"].get("Health", {}).get("Status") != "unhealthy",
            "other_service_unhealthy",
        )


def seconds(start, end):
    try:
        return (
            datetime.fromisoformat(end.replace("Z", "+00:00"))
            - datetime.fromisoformat(start.replace("Z", "+00:00"))
        ).total_seconds()
    except (ValueError, TypeError):
        raise GateError("invalid_probe_timestamp") from None


def completed_probes(row, maximum_seconds=5):
    state = row["State"]
    require(state["Running"], "worker_stopped")
    require(row.get("RestartCount", 0) == 0, "worker_restarted")
    health = state.get("Health", {})
    require(health.get("Status") != "unhealthy", "worker_unhealthy")
    result = {}
    for item in health.get("Log", []):
        # An unfinished record is not a failure. Docker still enforces the unchanged timeout.
        if not item.get("End") or item["End"].startswith("0001-"):
            continue
        duration = seconds(item["Start"], item["End"])
        require(item["ExitCode"] == 0, "health_probe_failed")
        require(0 <= duration < maximum_seconds, "insufficient_probe_margin")
        result[item["Start"]] = duration
    return result


def atomic_write(path, data):
    path = Path(path)
    require(not path.is_symlink(), "unsafe_configuration_symlink")
    metadata = path.stat()
    require(stat.S_ISREG(metadata.st_mode), "configuration_not_regular_file")
    fd, name = tempfile.mkstemp(prefix=".job-alert-pending-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), metadata.st_mode & 0o777)
            os.fchown(stream.fileno(), metadata.st_uid, metadata.st_gid)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if Path(name).exists():
            Path(name).unlink()


def observe(adapter, baseline, target, image, count, deadline, max_seconds, poll=1):
    found = {}
    while time.monotonic() < deadline:
        adapter.safety_gate()
        rows = adapter.snapshot()
        validate_others(baseline, rows, target["Name"])
        current = next((row for row in rows if row["Name"] == target["Name"]), None)
        require(current is not None, "worker_missing_after_replacement")
        validate_replacement(target, current, image)
        found.update(completed_probes(current, max_seconds))
        if len(found) >= count and current["State"].get("Health", {}).get("Status") == "healthy":
            return {"probes": found, "image": image, "container": current["Id"]}
        time.sleep(poll)
    raise GateError("observation_deadline")


def restore(adapter, before_bytes, proposed, baseline, target, timeout=120, count=2):
    current = adapter.path.read_bytes()
    if current not in [before_bytes, proposed]:
        raise RollbackError("independent_configuration_drift_not_overwritten")
    if current != before_bytes:
        atomic_write(adapter.path, before_bytes)
    adapter.rollback_mode = True
    adapter.up()
    # A prior safety-stop remains an audit event, not an endless rollback trigger.
    # Rollback admission still checks resources and other services; it never changes
    # their configuration, clears a health failure or bypasses Docker probe criteria.
    try:
        return observe(
            adapter, baseline, target, target["Image"], count, time.monotonic() + timeout, 10
        )
    except BaseException as exc:
        raise RollbackError("rollback_not_verified_healthy") from exc


def replace(adapter, image, count=6, timeout=300):
    adapter.admission_gate(image)
    before = adapter.path.read_bytes()
    baseline = adapter.snapshot()
    target = next(row for row in baseline if row["Name"] == adapter.target)
    proposed = adapter.proposed(image)
    require(adapter.path.read_bytes() == before, "preactivation_configuration_drift")
    try:
        atomic_write(adapter.path, proposed)
        adapter.up()
        adapter.after_up()
        result = observe(adapter, baseline, target, image, count, time.monotonic() + timeout, 5)
        return dict(
            result, before_bytes=before, proposed=proposed, baseline=baseline, target=target
        )
    except BaseException as cause:
        # Inspect the actual file, not a flag set after rename: exceptions after
        # atomic rename must still restore the previous configuration.
        try:
            restore(adapter, before, proposed, baseline, target)
        except BaseException as failure:
            raise RollbackError("rollback_failed_or_blocked") from failure
        raise GateError("replacement_failed_rollback_verified:" + str(cause)) from cause


def resource_gate(free_bytes, available_bytes, cpu_samples, admission=False, load1=None):
    """Existing hard floors; admission retains the existing 64 MiB disk reserve."""
    reserve = 64 * 1024**2 if admission else 0
    require(free_bytes > 5 * 1024**3 + reserve, "disk_safety_gate")
    require(available_bytes > 1280 * 1024**2, "memory_safety_gate")
    if len(cpu_samples) >= 3:
        require(not all(x >= 90 for x in cpu_samples[-3:]), "sustained_cpu_saturation")
    if admission:
        require(len(cpu_samples) >= 60, "insufficient_cpu_baseline")
        require(
            sum(cpu_samples) / len(cpu_samples) < 35 and cpu_samples[-1] < 50,
            "insufficient_activation_cpu_headroom",
        )
        require(load1 is not None and load1 < 1, "insufficient_activation_load_headroom")


def quiet_window(last_resume_probe_end, now, interval=30):
    """Admission only: schedule after the existing probe, never change its interval."""
    age = now - datetime.fromisoformat(last_resume_probe_end.replace("Z", "+00:00")).timestamp()
    require(0 <= age <= 5 and interval - age >= 15, "wait_for_resume_probe_quiet_window")
    return interval - age


def backup_gate(receipt, now):
    """Reuse a valid verified backup; never start a backup from deployment code."""
    require(0 <= now - receipt["verified_at"] <= 7200, "backup_not_fresh")
    require(
        receipt.get("checksum") == "PASS"
        and receipt.get("restore") == "PASS"
        and receipt.get("encrypted") is True,
        "backup_not_verified",
    )


def cgroup_location(pid, retiring_pid=None, replacing=False):
    """Only a known retiring PID may disappear during deliberate replacement."""
    try:
        text = Path(f"/proc/{pid}/cgroup").read_text()
    except FileNotFoundError:
        require(replacing and pid == retiring_pid, "unexpected_container_pid_disappearance")
        return None
    entries = [line.split(":", 2)[2] for line in text.splitlines() if line.startswith("0::")]
    require(len(entries) == 1, "invalid_container_cgroup")
    return entries[0]
