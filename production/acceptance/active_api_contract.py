"""Explicit active/standby role selection; legacy baselines remain supported."""

import re

LEGACY_API = "enter-mumbai-test-backend-candidate-release-1"


def api_target(baseline):
    role = baseline.get("active_api")
    if not role:
        return LEGACY_API
    name = role["name"]
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{1,127}", name):
        raise ValueError("Unsafe active API target")
    matches = [row for row in baseline["containers"] if row["name"].lstrip("/") == name]
    if len(matches) != 1 or matches[0]["image_id"] != role["image_id"]:
        raise ValueError("Active API does not match the reviewed container pin")
    standby = baseline.get("standby_api")
    if not standby or standby["name"] == name:
        raise ValueError("A distinct pinned standby API is required")
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,62}", role["gateway_upstream"]):
        raise ValueError("Unsafe active API upstream")
    return name


def frontend_target(baseline):
    role = baseline.get("active_frontend")
    if role is None:
        return "enter-mumbai-test-frontend-candidate-release-1"
    name = role["name"]
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{1,127}", name):
        raise ValueError("Unsafe active frontend target")
    matches = [row for row in baseline["containers"] if row["name"].lstrip("/") == name]
    if len(matches) != 1 or matches[0]["image_id"] != role["image_id"]:
        raise ValueError("Active frontend does not match reviewed pin")
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,62}", role["gateway_upstream"]):
        raise ValueError("Unsafe active frontend upstream")
    return name
