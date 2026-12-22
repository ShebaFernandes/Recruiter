import copy
import importlib.util
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

MODULE = Path(__file__).resolve().parents[1] / "job_alert_replacement.py"
spec = importlib.util.spec_from_file_location("replacement", MODULE)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def row(name="/worker", image="old"):
    return {
        "Id": ("a" if image == "old" else "b") * 64,
        "Name": name,
        "Image": image,
        "RestartCount": 0,
        "Config": {
            "Image": image,
            "Hostname": ("a" if image == "old" else "b") * 12,
            "Env": ["B=two=parts", "A=", "C=3"],
            "Cmd": ["python", "manage.py", "worker"],
            "User": "nobody",
            "Healthcheck": {"Timeout": 10_000_000_000},
            "Labels": {
                "com.docker.compose.project": "local",
                "com.docker.compose.service": "worker",
                "custom": "keep",
            },
        },
        "HostConfig": {
            "Memory": 384 * 1024**2,
            "NanoCpus": 1_000_000_000,
            "ReadonlyRootfs": True,
            "Binds": ["x:/x:rw", "y:/y:ro"],
            "CapDrop": ["NET_ADMIN", "SYS_ADMIN"],
        },
        "Mounts": [
            {"Destination": "/x", "Source": "x", "RW": True},
            {"Destination": "/y", "Source": "y", "RW": False},
        ],
        "State": {
            "Running": True,
            "StartedAt": "same",
            "Health": {
                "Status": "healthy",
                "Log": [
                    {
                        "Start": "2026-12-15T00:00:00.123456789Z",
                        "End": "2026-12-15T00:00:01.123456789Z",
                        "ExitCode": 0,
                    },
                    {"Start": "2026-12-15T00:00:30Z", "End": "2026-12-15T00:00:31Z", "ExitCode": 0},
                ],
            },
        },
    }


def test_reordered_runtime_sets_and_generated_metadata_are_safe():
    a, b = row(), row(image="new")
    b["Config"]["Env"].reverse()
    b["Mounts"].reverse()
    b["HostConfig"]["Binds"].reverse()
    b["HostConfig"]["CapDrop"].reverse()
    b["Config"]["Labels"]["com.docker.compose.config-hash"] = "new-generated-hash"
    m.validate_replacement(a, b, "new")


@pytest.mark.parametrize(
    "change",
    [
        lambda x: x["Config"]["Env"].append("EXTRA=1"),
        lambda x: x["Config"]["Env"].pop(),
        lambda x: x["Config"]["Env"].__setitem__(0, "B=changed"),
        lambda x: x["Config"]["Env"].append("B=duplicate"),
        lambda x: x["Config"].__setitem__("Cmd", ["different"]),
        lambda x: x["Config"].__setitem__("User", "root"),
        lambda x: x["Config"]["Healthcheck"].__setitem__("Timeout", 20_000_000_000),
        lambda x: x["Config"]["Labels"].__setitem__("custom", "changed"),
        lambda x: x["Config"].__setitem__("Hostname", "unapproved-host"),
        lambda x: x["HostConfig"].__setitem__("Memory", 512 * 1024**2),
        lambda x: x["HostConfig"].__setitem__("NanoCpus", 2_000_000_000),
        lambda x: x["HostConfig"].__setitem__("ReadonlyRootfs", False),
        lambda x: x["Mounts"][0].__setitem__("RW", False),
        lambda x: x["Mounts"].append(x["Mounts"][0]),
        lambda x: x["State"].__setitem__("Running", False),
        lambda x: x.__setitem__("Image", "wrong"),
    ],
)
def test_real_runtime_drift_fails_closed(change):
    a, b = row(), row(image="new")
    change(b)
    with pytest.raises(m.GateError):
        m.validate_replacement(a, b, "new")


def test_other_container_order_is_not_identity_drift():
    a, b, w = row("/db"), row("/observer"), row()
    m.validate_others([a, b, w], [w, b, a], "/worker")
    b = copy.deepcopy(b)
    b["State"]["StartedAt"] = "changed"
    with pytest.raises(m.GateError):
        m.validate_others([a, row("/observer"), w], [w, b, a], "/worker")


@pytest.mark.parametrize(
    "change",
    [
        lambda x: x["State"]["Health"]["Log"][0].__setitem__("ExitCode", -1),
        lambda x: x["State"]["Health"]["Log"][0].__setitem__("End", "2026-12-15T00:00:10Z"),
        lambda x: x.__setitem__("RestartCount", 1),
        lambda x: x["State"].__setitem__("Running", False),
        lambda x: x["State"]["Health"].__setitem__("Status", "unhealthy"),
    ],
)
def test_real_health_failures_remain_failures(change):
    r = row()
    change(r)
    with pytest.raises(m.GateError):
        m.completed_probes(r)


def test_in_progress_and_nanosecond_timestamps():
    r = row()
    r["State"]["Health"]["Log"].append({"Start": "now", "End": "", "ExitCode": -1})
    assert list(m.completed_probes(r).values()) == [1, 1]


def test_custom_hostname_must_remain_identical():
    a, b = row(), row(image="new")
    a["Config"]["Hostname"] = b["Config"]["Hostname"] = "custom"
    m.validate_replacement(a, b, "new")
    b["Config"]["Hostname"] = "different"
    with pytest.raises(m.GateError):
        m.validate_replacement(a, b, "new")


class FakeAdapter:
    def __init__(self, path):
        self.path = path
        path.write_text("old")
        self.target = "/worker"
        self.rollback_mode = False
        self.after_failure = False
        self.drift = False
        self.up_failure = False
        self.up_calls = 0
        self.current = row()

    def admission_gate(self, image):
        m.require(image == "new", "invalid_target")

    def signup_gate(self):
        pass  # Synthetic readiness; production adapters must inspect the staged release.

    def proposed(self, image):
        return image.encode()

    def snapshot(self):
        return [copy.deepcopy(self.current), row("/db")]

    def up(self):
        self.up_calls += 1
        self.current = row(image=self.path.read_text())
        if self.up_failure and not self.rollback_mode:
            raise RuntimeError("synthetic_compose_failure")

    def after_up(self):
        if self.drift:
            self.path.write_text("independent-operator-change")
        if self.after_failure or self.drift:
            raise RuntimeError("synthetic_post_replacement_failure")

    def safety_gate(self):
        pass


def test_complete_success_and_explicit_rollback(tmp_path):
    a = FakeAdapter(tmp_path / "compose")
    original = a.path.stat()
    result = m.replace(a, "new", count=2)
    assert result["image"] == "new"
    m.restore(a, result["before_bytes"], result["proposed"], result["baseline"], result["target"])
    assert a.current["Image"] == "old" and a.path.read_bytes() == b"old"
    assert a.path.stat().st_mode == original.st_mode
    assert a.path.stat().st_uid == original.st_uid
    assert not list(tmp_path.glob(".job-alert-pending-*"))


@pytest.mark.parametrize("where", ["after", "compose"])
def test_rollback_on_failures_after_real_configuration_write(tmp_path, where):
    a = FakeAdapter(tmp_path / "compose")
    a.after_failure = where == "after"
    a.up_failure = where == "compose"
    with pytest.raises(m.GateError, match="rollback_verified"):
        m.replace(a, "new", count=2)
    assert a.current["Image"] == "old" and a.path.read_bytes() == b"old"


def test_do_not_overwrite_independent_configuration_drift(tmp_path):
    a = FakeAdapter(tmp_path / "compose")
    a.drift = True
    with pytest.raises(m.RollbackError):
        m.replace(a, "new", count=2)
    assert a.path.read_text() == "independent-operator-change"


def test_failure_after_atomic_rename_still_rolls_back(tmp_path):
    a = FakeAdapter(tmp_path / "compose")
    real = m.atomic_write

    def fail_after_rename(path, data):
        real(path, data)
        if data == b"new":
            raise OSError("synthetic_fsync_after_rename_failure")

    with patch.object(m, "atomic_write", fail_after_rename):
        with pytest.raises(m.GateError, match="rollback_verified"):
            m.replace(a, "new", count=2)
    assert a.path.read_bytes() == b"old"


def test_write_failure_preserves_original_bytes(tmp_path):
    path = tmp_path / "compose"
    path.write_text("original")
    with patch.object(m.os, "replace", side_effect=OSError("synthetic")):
        with pytest.raises(OSError):
            m.atomic_write(path, b"new")
    assert path.read_text() == "original"
    assert not list(tmp_path.glob(".job-alert-pending-*"))


def test_python_optimisation_cannot_disable_guard():
    code = f"import runpy;m=runpy.run_path({str(MODULE)!r});m['require'](False,'must_fail')"
    result = subprocess.run([sys.executable, "-O", "-c", code], capture_output=True)
    assert result.returncode != 0 and b"must_fail" in result.stderr


@pytest.mark.parametrize(
    "free,available",
    [
        (5 * 1024**3, 2 * 1024**3),
        (6 * 1024**3, 1280 * 1024**2),
        (5 * 1024**3 + 64 * 1024**2, 2 * 1024**3),
    ],
)
def test_resource_boundaries_cannot_be_weakened(free, available):
    with pytest.raises(m.GateError):
        m.resource_gate(free, available, [20] * 60, admission=True, load1=0.5)


def test_cpu_admission_and_sustained_saturation():
    m.resource_gate(6 * 1024**3, 2 * 1024**3, [20] * 60, admission=True, load1=0.5)
    for samples in [[20] * 59, [40] * 60, [20] * 59 + [60]]:
        with pytest.raises(m.GateError):
            m.resource_gate(6 * 1024**3, 2 * 1024**3, samples, admission=True, load1=0.5)
    with pytest.raises(m.GateError):
        m.resource_gate(6 * 1024**3, 2 * 1024**3, [95, 99, 100])


def test_quiet_window_does_not_change_existing_probe_interval():
    import datetime

    t = datetime.datetime.fromisoformat("2026-12-15T00:00:00+00:00").timestamp()
    assert m.quiet_window("2026-12-15T00:00:00Z", t + 3) == 27
    with pytest.raises(m.GateError):
        m.quiet_window("2026-12-15T00:00:00Z", t + 6)


@pytest.mark.parametrize(
    "changed",
    [
        {"verified_at": -1},
        {"verified_at": 10001},
        {"encrypted": False},
        {"checksum": "FAIL"},
        {"restore": "FAIL"},
    ],
)
def test_backup_gate_fails_before_activation(changed):
    receipt = {"verified_at": 9990, "encrypted": True, "checksum": "PASS", "restore": "PASS"}
    receipt.update(changed)
    with pytest.raises(m.GateError):
        m.backup_gate(receipt, 10000)


def test_valid_backup_is_reused_without_starting_any_service():
    m.backup_gate(
        {"verified_at": 9990, "encrypted": True, "checksum": "PASS", "restore": "PASS"}, 10000
    )


def test_only_planned_retiring_pid_race_is_tolerated():
    with patch.object(m.Path, "read_text", side_effect=FileNotFoundError):
        assert m.cgroup_location(123, retiring_pid=123, replacing=True) is None
        for pid, replacing in [(124, True), (123, False)]:
            with pytest.raises(m.GateError):
                m.cgroup_location(pid, retiring_pid=123, replacing=replacing)


def test_duplicate_container_inventory_fails_closed():
    a = row("/db")
    with pytest.raises(m.GateError):
        m.validate_others([a, a, row()], [a, row()], "/worker")


@pytest.mark.parametrize("mode", [0o600, 0o640])
def test_configuration_permissions_preserved(tmp_path, mode):
    path = tmp_path / "compose"
    path.write_text("original")
    path.chmod(mode)
    m.atomic_write(path, b"changed")
    assert path.stat().st_mode & 0o777 == mode


def test_configuration_symlink_is_not_replaced(tmp_path):
    target = tmp_path / "operator-config"
    target.write_text("untouched")
    link = tmp_path / "compose"
    link.symlink_to(target)
    with pytest.raises(m.GateError):
        m.atomic_write(link, b"new")
    assert link.is_symlink() and target.read_text() == "untouched"


def test_admission_failure_does_not_invoke_compose(tmp_path):
    a = FakeAdapter(tmp_path / "compose")
    with pytest.raises(m.GateError):
        m.replace(a, "unapproved-image")
    assert a.up_calls == 0 and a.path.read_text() == "old"


def test_missing_signup_gate_keeps_worker_and_compose_unchanged(tmp_path):
    a = FakeAdapter(tmp_path / "compose")
    a.signup_gate = None
    with pytest.raises(m.GateError, match="signup_gate_missing"):
        m.replace(a, "new")
    assert a.up_calls == 0 and a.path.read_text() == "old"


def test_malformed_environment_is_rejected():
    with pytest.raises(m.GateError):
        m.environment(["NAME_WITHOUT_EQUALS"])


def test_failed_rollback_is_never_reported_as_success(tmp_path):
    a = FakeAdapter(tmp_path / "compose")
    a.after_failure = True
    original_up = a.up

    def unhealthy_restore():
        original_up()
        if a.rollback_mode:
            a.current["State"]["Health"]["Status"] = "unhealthy"

    a.up = unhealthy_restore
    with pytest.raises(m.RollbackError):
        m.replace(a, "new", count=2)
    assert a.up_calls == 2


def test_sticky_deploy_stop_does_not_create_rollback_loop(tmp_path):
    a = FakeAdapter(tmp_path / "compose")
    a.safety_gate = lambda: m.require(a.rollback_mode, "prior_safety_stop")
    with pytest.raises(m.GateError, match="rollback_verified"):
        m.replace(a, "new", count=2)
    assert a.up_calls == 2 and a.current["Image"] == "old"


def test_real_resource_failure_during_rollback_still_fails(tmp_path):
    a = FakeAdapter(tmp_path / "compose")
    a.safety_gate = lambda: m.require(False, "resource_floor_still_breached")
    with pytest.raises(m.RollbackError):
        m.replace(a, "new", count=2)
    assert a.up_calls == 2


def test_interrupt_after_replacement_restores_original(tmp_path):
    a = FakeAdapter(tmp_path / "compose")

    def interrupt():
        raise KeyboardInterrupt()

    a.after_up = interrupt
    with pytest.raises(m.GateError, match="rollback_verified"):
        m.replace(a, "new", count=2)
    assert a.current["Image"] == "old" and a.path.read_bytes() == b"old"


def test_activation_requires_measured_load_headroom():
    with pytest.raises(m.GateError):
        m.resource_gate(6 * 1024**3, 2 * 1024**3, [20] * 60, admission=True, load1=1)
    with pytest.raises(m.GateError):
        m.resource_gate(6 * 1024**3, 2 * 1024**3, [20] * 60, admission=True)
