"""Offline contract for separately approved application stages; no activation entry point.

Cache-only worker policy remains unchanged. Application source changes require an
exact reviewed image and source revision, not a broad metadata exemption.
"""

import copy

import job_alert_replacement as controller

REVISION_LABEL = "org.opencontainers.image.revision"
AI_FLAGS = (
    "RESUME_AI_ENABLED",
    "RESUME_HYBRID_AI_ENABLED",
    "RESUME_AI_ALLOW_PAID",
    "RESUME_AI_EXTERNAL_PROCESSING_APPROVED",
)


def validate_application_replacement(before, after, *, image, revision, approved_env=None):
    controller.require(bool(revision), "missing_reviewed_source_revision")
    expected = copy.deepcopy(before)
    actual_revision = after["Config"].get("Labels", {}).get(REVISION_LABEL)
    controller.require(actual_revision == revision, "unreviewed_source_revision")
    expected["Config"].setdefault("Labels", {})[REVISION_LABEL] = revision
    environment = controller.environment(expected["Config"].get("Env"))
    changes = approved_env or {}
    validate_flag_changes(changes, environment)
    environment.update(changes)
    expected["Config"]["Env"] = [key + "=" + value for key, value in environment.items()]
    controller.validate_replacement(expected, after, image)


def validate_flag_changes(changes, environment):
    controller.require(
        set(changes)
        <= {"RESUME_HYBRID_ENABLED", "RESUME_LAYOUT_MODE", "RESUME_LOCAL_OCR_ENABLED", *AI_FLAGS},
        "unapproved_environment_change",
    )
    for key in AI_FLAGS:
        controller.require(
            changes.get(key, environment.get(key, "false")).lower() == "false",
            "external_processing_forbidden",
        )
    if "RESUME_HYBRID_ENABLED" in changes:
        controller.require(
            changes["RESUME_HYBRID_ENABLED"] in ("true", "false"), "invalid_rules_only_flag"
        )
    if "RESUME_LAYOUT_MODE" in changes:
        controller.require(
            changes["RESUME_LAYOUT_MODE"] in ("disabled", "shadow", "enabled"),
            "invalid_layout_mode",
        )
    if "RESUME_LOCAL_OCR_ENABLED" in changes:
        controller.require(
            changes["RESUME_LOCAL_OCR_ENABLED"] in ("true", "false"), "invalid_ocr_flag"
        )


def legacy_worker_rollback_allowed(*, pending_career_jobs, active_career_jobs):
    """Keep the compatible worker while any new-owner work remains; never delete jobs."""
    controller.require(
        pending_career_jobs >= 0 and active_career_jobs >= 0, "invalid_queue_inventory"
    )
    return pending_career_jobs == active_career_jobs == 0


def application_proposal(before_bytes, service, image, approved_env):
    """Prepare only an explicitly reviewed image and flag delta; never writes or deploys."""
    import json

    document = json.loads(controller.image_only_proposal(before_bytes, service, image))
    target = document["services"][service]
    current = target.get("environment", {})
    if isinstance(current, list):
        values = controller.environment(current)
        validate_flag_changes(approved_env, values)
        values.update(approved_env)
        target["environment"] = [key + "=" + value for key, value in values.items()]
    else:
        controller.require(isinstance(current, dict), "invalid_compose_environment")
        validate_flag_changes(approved_env, current)
        target["environment"] = {**current, **approved_env}
    # The runtime contract independently rejects every non-allowlisted flag change.
    return json.dumps(document, indent=2).encode()
