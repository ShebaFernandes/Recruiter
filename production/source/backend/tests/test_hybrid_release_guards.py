"""Release checks using independent PostgreSQL connections, never provider calls."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.db import close_old_connections
from django.test import override_settings
from django.utils import timezone
from talent.models import CandidateProfile, Resume, ResumeAIUsage, ResumeProcessingJob
from talent.resume_field_jobs import reserve_fields_attempt
from talent.resume_processing import _record_ai_attempt


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("binding_limit", ["daily", "monthly", "concurrency"])
@override_settings(
    RESUME_HYBRID_ENABLED=True,
    RESUME_AI_BUDGET_ENFORCED=True,
    RESUME_AI_ALLOW_PAID=True,
    RESUME_AI_MAX_ATTEMPTS=2,
    RESUME_AI_INPUT_USD_PER_MILLION=Decimal("1"),
    RESUME_AI_OUTPUT_USD_PER_MILLION=Decimal("1"),
    RESUME_AI_MAX_OUTPUT_TOKENS=1000,
    RESUME_AI_DAILY_BUDGET_INR=Decimal("50"),
    RESUME_HYBRID_REQUESTS_PER_MINUTE=6,
)
def test_parallel_reservations_cannot_overspend_or_exceed_concurrency(binding_limit):
    profile = CandidateProfile.objects.create(user=User.objects.create_user("parallel-synthetic"))
    jobs = []
    for version in [1, 2]:
        resume = Resume.objects.create(candidate=profile, file="synthetic.pdf", version=version)
        jobs.append(
            ResumeProcessingJob.objects.create(
                resume=resume, state="processing", locked_at=timezone.now(), attempts=1
            )
        )
    barrier = Barrier(2)

    def reserve(job):
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            return reserve_fields_attempt(job, 1000)
        finally:
            close_old_connections()

    overrides = {
        "RESUME_AI_DAILY_BUDGET_USD": Decimal(".0025")
        if binding_limit == "daily"
        else Decimal("1"),
        "RESUME_AI_MONTHLY_BUDGET_USD": Decimal(".0025")
        if binding_limit == "monthly"
        else Decimal("1"),
        "RESUME_HYBRID_MAX_CONCURRENT_AI": 1 if binding_limit == "concurrency" else 4,
    }
    with override_settings(**overrides), ThreadPoolExecutor(max_workers=2) as pool:
        reservations = list(pool.map(reserve, jobs))
    assert sum(bool(value) for value in reservations) == 1
    usage = ResumeAIUsage.objects.get()
    assert usage.estimated_cost_usd == Decimal(".002")
    assert usage.actual_cost_usd is None


@pytest.mark.django_db
def test_unknown_provider_charge_retains_reservation_and_accounting_is_idempotent():
    usage = ResumeAIUsage.objects.create(
        provider="gemini",
        model="synthetic",
        attempt=1,
        outcome="reserved",
        reserved_input_tokens=1000,
        estimated_cost_usd=Decimal(".01"),
    )
    _record_ai_attempt(usage.pk, None, "timeout", 100)
    usage.refresh_from_db()
    assert usage.actual_cost_usd is None and usage.estimated_cost_usd == Decimal(".01")
    _record_ai_attempt(usage.pk, SimpleNamespace(input_tokens=1, output_tokens=1), "", 1)
    usage.refresh_from_db()
    assert usage.outcome == "failed" and usage.actual_cost_usd is None


@pytest.mark.django_db
@override_settings(APP_ENV="production")
def test_production_bulk_reprocessing_stays_blocked_without_future_release_approval():
    from django.core.management import call_command
    from django.core.management.base import CommandError

    with patch("talent.resume_field_jobs.enqueue_reprocess") as enqueue:
        with pytest.raises(CommandError, match="Production reprocessing is not enabled"):
            call_command("reprocess_resume_fields", mode="full-review", apply=True)
        enqueue.assert_not_called()


@pytest.mark.django_db
@override_settings(
    APP_ENV="production",
    RESUME_HYBRID_AI_CONSENT_VERSION="",
    RESUME_HYBRID_ENABLED=True,
    RESUME_AI_ALLOW_PAID=True,
)
def test_summary_only_consent_cannot_authorise_production_field_fallback():
    from talent.resume_field_jobs import extract_version

    profile = CandidateProfile.objects.create(
        user=User.objects.create_user("old-consent-synthetic")
    )
    resume = Resume.objects.create(
        candidate=profile,
        file="synthetic.pdf",
        ai_processing_consent_version="enter-resume-ai-consent-v1.1",
    )
    job = ResumeProcessingJob.objects.create(resume=resume)
    with (
        patch("talent.resume_processing.resume_ai_processing_approved", return_value=True),
        patch("talent.resume_processing._resume_ai_allowed", return_value=True),
        patch("talent.resume_field_jobs.extract_fields", return_value={}) as extract,
        patch("talent.resume_field_jobs.project_fields", return_value={}),
    ):
        extract_version(resume, {"raw_text": "synthetic"}, job)
    assert extract.call_args.kwargs["ai_allowed"] is False


@pytest.mark.django_db
@override_settings(RESUME_HYBRID_ENABLED=True)
def test_bulk_reprocess_admission_pauses_and_new_uploads_precede_historical_jobs():
    from talent.resume_field_jobs import enqueue_reprocess
    from talent.resume_processing import _claim_job

    profile = CandidateProfile.objects.create(user=User.objects.create_user("queue-synthetic"))
    historical = Resume.objects.create(
        candidate=profile,
        file="historical.pdf",
        version=1,
        extracted_data={"_hybrid_reprocess": True},
    )
    historical_job = ResumeProcessingJob.objects.create(resume=historical)
    fresh = Resume.objects.create(candidate=profile, file="fresh.pdf", version=2)
    fresh_job = ResumeProcessingJob.objects.create(resume=fresh)
    assert enqueue_reprocess(profile, admit_if_idle=True) == "worker_backlog"
    claimed, outcome = _claim_job(historical_job.pk)
    assert claimed is None and outcome == "delayed"
    historical_job.refresh_from_db()
    assert historical_job.attempts == 0
    assert _claim_job(fresh_job.pk)[0] is not None
