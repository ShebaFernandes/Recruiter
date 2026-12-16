"""Failure contracts retained by build-time-only health-probe precompilation."""

from datetime import timedelta
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError
from django.utils import timezone
from talent.models import WorkerHeartbeat

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("state", ["idle", "processing"])
def test_resume_probe_accepts_current_local_heartbeat(state):
    with patch(
        "talent.management.commands.check_resume_operations.socket.gethostname",
        return_value="synthetic-local-worker",
    ):
        WorkerHeartbeat.objects.create(worker_id="synthetic-local-worker:child", state=state)
        call_command("check_resume_operations", local_worker=True)


@pytest.mark.parametrize("case", ["missing", "stale", "stopped", "different_host"])
def test_resume_probe_rejects_unhealthy_worker(case, settings):
    if case != "missing":
        row = WorkerHeartbeat.objects.create(
            worker_id="another-host" if case == "different_host" else "synthetic-local-worker",
            state="stopped" if case == "stopped" else "idle",
        )
        if case == "stale":
            WorkerHeartbeat.objects.filter(pk=row.pk).update(
                seen_at=timezone.now()
                - timedelta(seconds=settings.RESUME_WORKER_HEALTH_SECONDS + 1)
            )
    with patch(
        "talent.management.commands.check_resume_operations.socket.gethostname",
        return_value="synthetic-local-worker",
    ):
        with pytest.raises(CommandError, match="heartbeat unavailable"):
            call_command("check_resume_operations", local_worker=True)


def test_resume_probe_database_failure_is_not_suppressed():
    with patch(
        "talent.management.commands.check_resume_operations.WorkerHeartbeat.objects.filter",
        side_effect=OperationalError("Synthetic unavailable database"),
    ):
        with pytest.raises(OperationalError):
            call_command("check_resume_operations", local_worker=True)


@pytest.mark.parametrize("value", ["missing", "invalid", "stale", "fresh"])
def test_alert_probe_preserves_heartbeat_expiry_and_missing_detection(value):
    with (
        patch(
            "talent.management.commands.check_candidate_job_alerts.check_job_alerts",
            return_value=[],
        ),
        patch(
            "talent.management.commands.check_candidate_job_alerts.time.time",
            return_value=1000,
        ),
        patch("talent.management.commands.check_candidate_job_alerts.Path.read_text") as read,
    ):
        if value == "missing":
            read.side_effect = FileNotFoundError()
        else:
            read.return_value = {"invalid": "invalid", "stale": "879", "fresh": "999"}[value]
        if value == "fresh":
            output = StringIO()
            call_command("check_candidate_job_alerts", worker=True, stdout=output)
            assert '"ready": true' in output.getvalue()
        else:
            with pytest.raises(CommandError, match="heartbeat"):
                call_command("check_candidate_job_alerts", worker=True)


def test_alert_probe_database_failure_is_not_suppressed():
    with patch(
        "talent.management.commands.check_candidate_job_alerts.check_job_alerts",
        side_effect=OperationalError("Synthetic unavailable database"),
    ):
        with pytest.raises(OperationalError):
            call_command("check_candidate_job_alerts", worker=True, real_delivery=True)


def test_resume_probe_keeps_existing_grace_after_process_exit(settings):
    """No new PID requirement: a fresh heartbeat lives until the existing expiry."""
    with patch(
        "talent.management.commands.check_resume_operations.socket.gethostname",
        return_value="synthetic-local-worker",
    ):
        row = WorkerHeartbeat.objects.create(worker_id="synthetic-local-worker", state="idle")
        call_command("check_resume_operations", local_worker=True)
        WorkerHeartbeat.objects.filter(pk=row.pk).update(
            seen_at=timezone.now() - timedelta(seconds=settings.RESUME_WORKER_HEALTH_SECONDS + 1)
        )
        with pytest.raises(CommandError):
            call_command("check_resume_operations", local_worker=True)


def test_alert_probe_keeps_exact_120_second_grace():
    with (
        patch(
            "talent.management.commands.check_candidate_job_alerts.check_job_alerts",
            return_value=[],
        ),
        patch(
            "talent.management.commands.check_candidate_job_alerts.time.time",
            return_value=1000,
        ),
        patch(
            "talent.management.commands.check_candidate_job_alerts.Path.read_text",
            return_value="880",
        ),
    ):
        call_command("check_candidate_job_alerts", worker=True, stdout=StringIO())
