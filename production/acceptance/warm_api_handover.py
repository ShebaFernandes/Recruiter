"""Warm API handover contracts. No production defaults, CLI or implicit activation.

The serving API is never stopped. Caddy keeps admin off and reloads its original
file with SIGUSR1. A caller must supply admission, monitoring and reload proofs.
"""

import copy
import fcntl
import hashlib
import json
import os
import re
import stat
import time
from pathlib import Path

import application_release_contract as application
import auth_signup_gate
import job_alert_replacement as controller

require = controller.require
AI_FLAGS = application.AI_FLAGS


def gateway_proposal(before, old_alias, new_alias, expected_routes=8):
    for value in (old_alias, new_alias):
        require(bool(re.fullmatch(r"[a-z][a-z0-9-]{1,62}", value)), "unsafe_upstream_alias")
    require(old_alias != new_alias, "unchanged_upstream")
    old = f"reverse_proxy {old_alias}:8000"
    new = f"reverse_proxy {new_alias}:8000"
    lines = before.decode().splitlines(keepends=True)
    found = [line for line in lines if line.strip() == old]
    require(len(found) == expected_routes, "unexpected_gateway_routes")
    require("admin off" in before.decode(), "gateway_admin_policy_changed")
    proposed = "".join(line.replace(old, new) if line.strip() == old else line for line in lines)
    require(proposed.replace(new, old).encode() == before, "unrelated_gateway_change")
    return proposed.encode()


def warm_compose_proposal(before, source_service, warm_service, warm_name, image):
    document = json.loads(before)
    require(source_service in document["services"], "serving_api_missing")
    require(warm_service not in document["services"], "warm_service_already_exists")
    require(source_service != warm_service, "serving_service_cannot_be_replaced")
    source = document["services"][source_service]
    require(not source.get("ports"), "published_api_ports_require_separate_review")
    require(not source.get("network_mode"), "shared_network_namespace_forbidden")
    require(not source.get("volumes_from"), "volumes_from_require_separate_review")
    require(source["image"] == image, "unreviewed_api_image")
    warm = copy.deepcopy(source)
    warm["container_name"] = warm_name
    warm["pull_policy"] = "never"
    environment = warm.get("environment", {})
    as_list = isinstance(environment, list)
    values = controller.environment(environment) if as_list else dict(environment)
    require(all(values.get(k, "false") == "false" for k in AI_FLAGS), "ai_not_disabled")
    values.update({"RESUME_HYBRID_ENABLED": "true", **{k: "false" for k in AI_FLAGS}})
    warm["environment"] = [k + "=" + v for k, v in values.items()] if as_list else values
    networks = warm.get("networks", {"default": None})
    if isinstance(networks, list):
        networks = dict.fromkeys(networks)
    require(bool(networks), "api_network_missing")
    for key, value in networks.items():
        entry = dict(value or {})
        require(
            not any(entry.get(k) for k in ("ipv4_address", "ipv6_address", "mac_address")),
            "static_api_address_cannot_be_cloned",
        )
        # Compose supplies the new service's DNS name itself. Copying the old
        # alias would split live traffic before acceptance; repeating the new
        # service name would produce ambiguous duplicate engine aliases.
        entry.pop("aliases", None)
        networks[key] = entry
    warm["networks"] = networks
    document["services"][warm_service] = warm
    require(document["services"][source_service] == source, "serving_api_config_changed")
    return json.dumps(document, indent=2).encode()


def validate_warm_clone(before, after, *, image, service, name):
    """Allow only new Compose identity/DNS aliases and the reviewed rules flag."""
    expected = copy.deepcopy(before)
    expected["Config"]["Labels"]["com.docker.compose.service"] = service
    environment = controller.environment(expected["Config"].get("Env"))
    require(all(environment.get(k, "false") == "false" for k in AI_FLAGS), "ai_not_disabled")
    environment.update({"RESUME_HYBRID_ENABLED": "true", **{k: "false" for k in AI_FLAGS}})
    expected["Config"]["Env"] = [k + "=" + v for k, v in environment.items()]
    require(after["Name"].lstrip("/") == name.lstrip("/"), "unexpected_warm_name")
    expected["Name"] = after["Name"]
    for endpoint in expected["NetworkSettings"]["Networks"].values():
        endpoint["Aliases"] = sorted({name.lstrip("/"), service})
        if "DNSNames" in endpoint:
            endpoint["DNSNames"] = sorted({name.lstrip("/"), service})
    controller.validate_replacement(expected, after, image)


class GatewayFile:
    """Journal and retain the inode of a single-file read-only Docker bind mount."""

    def __init__(self, path, before, proposed, journal, readiness_gate=None):
        self.path = Path(path)
        self.before, self.proposed = before, proposed
        self.info = self.path.lstat()
        require(stat.S_ISREG(self.info.st_mode) and self.info.st_nlink == 1, "unsafe_gateway_file")
        require(self.path.read_bytes() == before, "gateway_file_drift")
        self.journal = Path(journal)
        self.readiness_gate = readiness_gate
        self.journal.mkdir(mode=0o700, exist_ok=False)
        for name, data in (("before.private", before), ("proposed.private", proposed)):
            fd = os.open(self.journal / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        self.record("prepared")

    def record(self, phase):
        data = {
            "phase": phase,
            "time": time.time(),
            "inode": self.info.st_ino,
            "before_sha256": hashlib.sha256(self.before).hexdigest(),
            "proposed_sha256": hashlib.sha256(self.proposed).hexdigest(),
        }
        path = self.journal / "state.json"
        if not path.exists():
            path.touch(mode=0o600)
        controller.atomic_write(path, json.dumps(data).encode())

    def write(self, expected, data):
        fd = os.open(self.path, os.O_RDWR | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            current = os.fstat(fd)
            require(current.st_nlink == 1, "gateway_has_unreviewed_hard_links")
            require(
                (current.st_ino, current.st_dev, current.st_uid, current.st_gid, current.st_mode)
                == (
                    self.info.st_ino,
                    self.info.st_dev,
                    self.info.st_uid,
                    self.info.st_gid,
                    self.info.st_mode,
                ),
                "gateway_inode_or_permissions_changed",
            )
            require(os.pread(fd, current.st_size, 0) == expected, "independent_gateway_edit")
            self.record("writing")
            offset = 0
            while offset < len(data):
                written = os.pwrite(fd, data[offset:], offset)
                require(written > 0, "gateway_write_failed")
                offset += written
            os.ftruncate(fd, len(data))
            os.fsync(fd)
            require(os.pread(fd, len(data) + 1, 0) == data, "gateway_readback_failed")
        finally:
            os.close(fd)

    def apply(self):
        require(callable(self.readiness_gate), "signup_gate_missing")
        self.readiness_gate()
        self.write(self.before, self.proposed)
        self.record("file_written_not_reloaded")

    def restore(self):
        current = self.path.lstat()
        require(
            (current.st_ino, current.st_dev, current.st_mode, current.st_uid, current.st_gid)
            == (
                self.info.st_ino,
                self.info.st_dev,
                self.info.st_mode,
                self.info.st_uid,
                self.info.st_gid,
            ),
            "gateway_inode_or_permissions_changed",
        )
        require(
            self.path.read_bytes() in (self.before, self.proposed),
            "independent_gateway_edit_not_overwritten",
        )
        if self.path.read_bytes() != self.before:
            self.write(self.proposed, self.before)
        self.record("original_file_restored")


def switch(adapter):
    """Use an already ready warm slot; never stop or replace the serving slot."""
    adapter.admission_gate()
    before = adapter.inventory()
    warm = adapter.start_warm()
    adapter.validate_warm(warm)
    adapter.observe_warm(warm, count=6, maximum_seconds=5)
    adapter.validate_originals(before)
    gateway = adapter.gateway_transaction()
    adapter.validate_gateway(gateway.proposed)
    adapter.safety_gate()
    try:
        gateway.readiness_gate = lambda: auth_signup_gate.require_container(warm)
        gateway.apply()
        adapter.verify_mounted_file(gateway.proposed)
        marker = adapter.reload_marker()
        adapter.signal_reload()
        adapter.verify_reload(gateway.proposed, marker)
        adapter.verify_public(warm)
        auth_signup_gate.require_public()
        adapter.validate_originals(before)
        gateway.record("handover_verified_old_api_retained")
        return {"warm": warm, "gateway": gateway, "originals": before}
    except BaseException as cause:
        try:
            gateway.restore()
            adapter.verify_mounted_file(gateway.before)
            marker = adapter.reload_marker()
            adapter.signal_reload()
            adapter.verify_reload(gateway.before, marker)
            adapter.verify_public(adapter.serving_name)
            adapter.validate_originals(before)
            gateway.record("rollback_verified")
        except BaseException as failure:
            raise controller.RollbackError("warm_gateway_rollback_unverified") from failure
        raise controller.GateError(
            "warm_handover_failed_rollback_verified:" + type(cause).__name__
        ) from cause


def rollback(adapter, result):
    """Graceful rollback while both APIs stay running and the previous slot is healthy."""
    adapter.verify_serving_health()
    gateway = result["gateway"]
    gateway.restore()
    adapter.verify_mounted_file(gateway.before)
    marker = adapter.reload_marker()
    adapter.signal_reload()
    adapter.verify_reload(gateway.before, marker)
    adapter.verify_public(adapter.serving_name)
    adapter.validate_originals(result["originals"])
    gateway.record("rollback_verified")
