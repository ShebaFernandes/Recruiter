"""Pure baseline preparation/verification; never resets live pins to pass drift."""

import copy
import hashlib
import json

from active_api_contract import api_target
from job_alert_replacement import require


def role_pin(row, hashes):
    return {
        "name": row["Name"].lstrip("/"),
        "image_id": row["Image"],
        "hashes": hashes,
        "resources": {
            k: row["HostConfig"].get(k)
            for k in [
                "Memory",
                "MemorySwap",
                "NanoCpus",
                "PidsLimit",
                "ReadonlyRootfs",
                "Init",
                "CapDrop",
                "SecurityOpt",
                "RestartPolicy",
                "Tmpfs",
                "PortBindings",
                "NetworkMode",
                "Ulimits",
            ]
        },
        "healthcheck": row["Config"]["Healthcheck"],
    }


def proposal(before, *, serving, warm, gateway_upstream, compose_bytes, gateway_bytes, monitoring):
    require(serving["Image"] == warm["Image"], "unreviewed_baseline_image_change")
    require(serving["Name"] != warm["Name"], "baseline_roles_not_distinct")
    require(monitoring["mode"] == "public-urls-and-retained-api", "unsupported_monitor_contract")
    result = copy.deepcopy(before)
    matches = [
        row
        for row in result["containers"]
        if row["name"].lstrip("/") == serving["Name"].lstrip("/")
    ]
    require(
        len(matches) == 1 and matches[0]["image_id"] == serving["Image"],
        "serving_baseline_pin_mismatch",
    )
    matches[0].update(name=warm["Name"], image_id=warm["Image"], image_reference=warm["Image"])
    result["compose_sha256"] = hashlib.sha256(compose_bytes).hexdigest()
    result["gateway_sha256"] = hashlib.sha256(gateway_bytes).hexdigest()
    result["active_api"] = role_pin(warm, before["backend_hashes"])
    result["active_api"]["gateway_upstream"] = gateway_upstream
    result["standby_api"] = role_pin(serving, before["backend_hashes"])
    result["api_monitoring"] = monitoring
    require(api_target(result) == warm["Name"].lstrip("/"), "active_baseline_target_mismatch")
    require(result["backend_hashes"] == before["backend_hashes"], "source_baseline_reset")
    return result


def active_checks(expected, observed):
    """Same checks run by check_live and the local complete-sequence rehearsal."""
    if not expected.get("active_api"):
        return {}
    role, standby = expected["active_api"], expected["standby_api"]
    policy = expected["api_monitoring"]
    return {
        "active_api_gateway_routes": observed["gateway_backend_routes"]
        == [role["gateway_upstream"]] * 8,
        "active_api_resources_and_health": observed["active_api_policy"]
        == {k: role[k] for k in ["image_id", "resources", "healthcheck"]},
        "actual_monitoring_configuration": observed["monitoring_hashes"]
        == {
            "ops_environment_sha256": policy["ops_environment_sha256"],
            "monitor_source_sha256": policy["monitor_source_sha256"],
            "backup_source_sha256": policy["backup_source_sha256"],
        },
        "standby_api_preserved_and_healthy": observed["standby_api"]
        == {
            **{k: standby[k] for k in ["image_id", "hashes", "resources", "healthcheck"]},
            "healthy": True,
        },
    }


def exportable(value):
    return json.loads(json.dumps(value))
