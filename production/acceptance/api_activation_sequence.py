"""Remaining release sequence; unchanged warm handover, all proposals validated first.

No network, production defaults, implicit activation or infrastructure creation.
The caller supplies audited host dependencies and the existing admission gates.
"""

import hashlib
import json

import job_alert_replacement as checks
import warm_api_handover as handover

MONITOR_OLD_CALL = 'compose + ["backend", "python", "manage.py", "shell", "-c", code]'


def monitor_proposal(source, *, expected_sha256, retained_service):
    checks.require(hashlib.sha256(source).hexdigest() == expected_sha256, "monitor_source_drift")
    checks.require(retained_service == "backend-candidate-release", "unreviewed_probe_service")
    text = source.decode()
    new = MONITOR_OLD_CALL.replace('"backend"', json.dumps(retained_service), 1)
    if text.count(MONITOR_OLD_CALL) == 0 and text.count(new) == 1:
        return source  # Already the explicitly pinned, reviewed proposal.
    checks.require(
        text.count(MONITOR_OLD_CALL) == 1 and text.count(new) == 0, "unexpected_monitor_probe_shape"
    )
    proposed = text.replace(MONITOR_OLD_CALL, new, 1).encode()
    checks.require(
        proposed.replace(new.encode(), MONITOR_OLD_CALL.encode()) == source,
        "unrelated_monitor_change",
    )
    return proposed


def monitoring_contract(
    *,
    environment_keys,
    public_urls,
    original_ops_sha256,
    monitor_source,
    monitor_sha256,
    backup_source,
    backup_sha256,
    retained_name,
    probe_service,
):
    """Validate the actual URL monitor and retained backup/SQL-probe API. No env edit."""
    checks.require(
        "ENTER_BACKEND_CONTAINER" not in environment_keys,
        "unexpected_monitor_target_setting_requires_review",
    )
    checks.require(
        {
            "ENTER_FRONTEND_URL",
            "ENTER_HTTPS_URL",
            "ENTER_REPO_DIR",
            "ENTER_OPS_DIR",
            "ENTER_MONITOR_STATE_FILE",
            "ENTER_BACKUP_STATE_FILE",
        }
        <= set(environment_keys),
        "missing_actual_monitor_setting",
    )
    checks.require(
        public_urls
        == {
            "ENTER_FRONTEND_URL": "https://enter.careers/",
            "ENTER_HTTPS_URL": "https://enter.careers/api/v1/health/ready/",
        },
        "unexpected_monitored_urls",
    )
    checks.require(
        hashlib.sha256(monitor_source).hexdigest() == monitor_sha256, "monitor_source_drift"
    )
    checks.require(
        hashlib.sha256(backup_source).hexdigest() == backup_sha256, "backup_source_drift"
    )
    checks.require(
        retained_name == "enter-mumbai-test-backend-candidate-release-1", "unreviewed_backup_api"
    )
    checks.require(
        json.dumps(retained_name) in backup_source.decode(), "backup_api_reference_not_verified"
    )
    new_call = MONITOR_OLD_CALL.replace('"backend"', json.dumps(probe_service), 1)
    checks.require(new_call in monitor_source.decode(), "sql_probe_service_not_verified")
    return {
        "mode": "public-urls-and-retained-api",
        "ops_environment_sha256": original_ops_sha256,
        "monitor_source_sha256": monitor_sha256,
        "backup_source_sha256": backup_sha256,
        "retained_api": retained_name,
        "probe_service": probe_service,
        "public_urls": public_urls,
        "environment_changes": {},
    }


def monitoring_admission(receipts, *, now, target_running, service_succeeded):
    checks.require(target_running, "monitor_job_probe_target_not_running")
    for kind, maximum in [("hourly", 7200), ("daily", 93600), ("recovery", 35 * 86400)]:
        row = receipts[kind]
        checks.require(
            row.get("exists") and 0 <= now - row["verified_at"] <= maximum,
            "monitor_backup_" + kind + "_not_fresh",
        )
    checks.require(service_succeeded, "monitor_service_failed")


def complete(adapter):
    """No operation-specific surprise is deferred until after switching traffic.

    Preflight executes every readonly verifier against the serving slot in probe mode,
    checks scripts/interfaces/fixtures/output paths, prepares and validates the exact
    monitoring + baseline proposals, and rejects known monitoring failures.
    """
    plan = adapter.preflight_remaining()
    checks.require(
        set(plan["validated_steps"])
        == {"traffic", "monitoring", "upload", "admin", "test_records", "baseline", "rollback"},
        "incomplete_post_switch_validation",
    )
    result = None
    try:
        result = handover.switch(adapter)
        adapter.post_switch_monitoring(plan)
        uploaded = adapter.verify_fresh_uploads(plan)
        adapter.verify_admin_and_test_records(plan, uploaded)
        proposed = adapter.prepare_and_verify_baseline(plan, uploaded)
        adapter.final_acceptance(plan, uploaded, proposed)
        adapter.record_sequence_success(plan, uploaded, proposed)
        return result, uploaded, proposed
    except BaseException as cause:
        if result is not None:
            try:
                handover.rollback(adapter, result)
                adapter.verify_post_switch_rollback(plan)
            except BaseException as recovery:
                error = checks.RollbackError("post_switch_rollback_or_monitoring_unverified")
                error.primary_failure = type(cause).__name__
                error.recovery_failure = type(recovery).__name__
                raise error from recovery
        raise
