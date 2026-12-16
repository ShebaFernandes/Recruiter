"""Paid smoke evaluation is restricted to shipped synthetic fixtures and a local DB."""

import json
import time
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Sum
from django.test import override_settings
from django.utils import timezone

from talent.models import CareerApplication, Resume, ResumeAIUsage, ResumeProcessingJob
from talent.resume_field_jobs import reserve_fields_attempt
from talent.resume_fields import VERSION, extract_fields, normalise
from talent.resume_processing import _record_ai_attempt
from talent.services import _parse_resume_text


class Command(BaseCommand):
    help = "Limited paid Gemini evaluation: synthetic fixtures only, local DB only, max 3 cases."

    def add_arguments(self, parser):
        parser.add_argument("--confirm-synthetic", action="store_true")
        parser.add_argument("--limit", type=int, default=3)
        parser.add_argument("--retry-unavailable", action="store_true")
        parser.add_argument("--output", required=True)

    def handle(self, *args, **options):
        database = settings.DATABASES["default"]
        if (
            settings.APP_ENV == "production"
            or str(database["NAME"]) != "enter_hybrid_eval"
            or database["HOST"] not in {"127.0.0.1", "localhost"}
        ):
            raise CommandError(
                "Paid evaluation requires the isolated local enter_hybrid_eval database."
            )
        if not options["confirm_synthetic"] or not 1 <= options["limit"] <= 3:
            raise CommandError("Confirm synthetic-only evaluation with a limit of 1–3.")
        if not settings.RESUME_AI_API_KEY:
            raise CommandError("The existing Gemini key is not available locally.")
        cases = json.loads(
            (settings.BASE_DIR / "tests/fixtures/hybrid/paid_probe_resumes.json").read_text()
        )[: options["limit"]]
        if not all(case.get("synthetic") is True for case in cases):
            raise CommandError("Only the shipped synthetic fixtures are supported.")
        report = {
            "dataset": "3 manually labelled synthetic probes; no real candidate resumes",
            "parser_version": VERSION,
            "model": "gemini-3.5-flash-lite",
            "cases": [],
        }
        # Local scope only; never changes .env, production flags or candidate consent.
        overrides = dict(
            RESUME_HYBRID_ENABLED=True,
            RESUME_HYBRID_AI_ENABLED=True,
            RESUME_AI_ENABLED=True,
            RESUME_AI_PROVIDER="gemini",
            RESUME_AI_MODEL=report["model"],
            RESUME_AI_ALLOW_PAID=True,
            RESUME_AI_GEMINI_FREE_TIER_APPROVED=False,
            RESUME_AI_MAX_ATTEMPTS=2,
            RESUME_AI_TIMEOUT_SECONDS=20,
            RESUME_AI_MAX_INPUT_TOKENS=10000,
            RESUME_AI_MAX_OUTPUT_TOKENS=2000,
            RESUME_AI_DAILY_BUDGET_INR=Decimal("50"),
            RESUME_AI_MONTHLY_BUDGET_INR=Decimal("1000"),
            RESUME_AI_DAILY_BUDGET_USD=Decimal("50") / 150,
            RESUME_AI_MONTHLY_BUDGET_USD=Decimal("1000") / 150,
            RESUME_AI_INPUT_USD_PER_MILLION=Decimal("0.30"),
            RESUME_AI_OUTPUT_USD_PER_MILLION=Decimal("2.50"),
            RESUME_HYBRID_REQUESTS_PER_MINUTE=6,
            RESUME_HYBRID_MAX_CONCURRENT_AI=1,
        )
        with override_settings(**overrides):
            for case in cases:
                with transaction.atomic():
                    owner, _ = CareerApplication.objects.get_or_create(
                        email=f"hybrid-{VERSION}-{case['id']}@example.invalid",
                        position="LOCAL SYNTHETIC EVALUATION",
                        defaults={"name": "Synthetic Evaluation"},
                    )
                    resume, _ = Resume.objects.get_or_create(
                        career_application=owner,
                        version=1,
                        defaults={
                            "file": "synthetic-only/" + case["id"] + ".txt",
                            "original_name": case["id"] + ".txt",
                            "scan_status": "clean",
                        },
                    )
                    job, _ = ResumeProcessingJob.objects.get_or_create(resume=resume)
                    if options["retry_unavailable"]:
                        prior = ResumeAIUsage.objects.filter(processing_job_key=job.idempotency_key)
                        if (
                            prior.exists()
                            and not prior.exclude(
                                failure_category="unavailable",
                                failure_stage="provider_request",
                                http_status__isnull=True,
                                input_tokens=0,
                                output_tokens=0,
                            ).exists()
                        ):
                            import uuid

                            history = resume.extracted_data.setdefault(
                                "_synthetic_retry_history", []
                            )
                            history.append(
                                {
                                    "previous_job_key": str(job.idempotency_key),
                                    "at": timezone.now().isoformat(),
                                }
                            )
                            resume.save(update_fields=["extracted_data"])
                            job.idempotency_key = uuid.uuid4()
                            job.save(update_fields=["idempotency_key"])
                    job.state = "processing"
                    job.attempts = 1
                    job.locked_at = timezone.now()
                    job.save(update_fields=["state", "attempts", "locked_at"])
                rules = _parse_resume_text(
                    case["text"], case["id"] + ".txt", [], case.get("layout", {}), []
                )
                started = time.monotonic()
                fields = extract_fields(
                    rules,
                    ai_allowed=True,
                    reserve=lambda tokens, current_job=job: reserve_fields_attempt(
                        current_job, tokens
                    ),
                    record=_record_ai_attempt,
                    cached=resume.extracted_data.get("_hybrid_fields"),
                    resume_version=resume.version,
                )
                resume.extracted_data = {"_hybrid_fields": fields, "raw_text": case["text"]}
                resume.processing_status = "completed"
                resume.save(update_fields=["extracted_data", "processing_status"])
                job.state = "completed"
                job.locked_at = None
                job.completed_at = timezone.now()
                job.save(update_fields=["state", "locked_at", "completed_at"])
                usage = ResumeAIUsage.objects.filter(processing_job_key=job.idempotency_key)
                amounts = usage.aggregate(
                    input_tokens=Sum("input_tokens"),
                    billable_output_tokens=Sum("output_tokens"),
                    token_cost_usd=Sum("actual_cost_usd"),
                    reserved_usd=Sum("estimated_cost_usd"),
                )
                actual = {
                    "headline": fields["designation"]["value"],
                    "skills": [x["value"] for x in fields["skills"]],
                    "education": [x["degree"] for x in fields["education"]],
                }
                expected = case["expected"]
                predicted = {normalise(x) for x in actual["skills"]}
                gold = {normalise(x) for x in expected["skills"]}
                result = {
                    "id": case["id"],
                    "expected": expected,
                    "actual": actual,
                    "designation_correct": normalise(actual["headline"])
                    == normalise(expected["headline"]),
                    "education_correct": all(
                        any(normalise(x) in normalise(y) for y in actual["education"])
                        for x in expected["education"]
                    ),
                    "skill_tp": len(predicted & gold),
                    "skill_fp": len(predicted - gold),
                    "skill_fn": len(gold - predicted),
                    "requests": usage.count(),
                    "fallback_reason": fields["ai_reason"],
                    "requested_fields": fields["requested_ai_fields"],
                    "seconds": round(time.monotonic() - started, 3),
                    "usage": {
                        key: str(value) if isinstance(value, Decimal) else value
                        for key, value in amounts.items()
                    },
                    "cache_hit": fields.get("cache_hit", False),
                }
                report["cases"].append(result)
                self.stdout.write(
                    json.dumps(
                        {
                            key: result[key]
                            for key in ["id", "requests", "fallback_reason", "seconds"]
                        }
                    )
                )
        report["price_note"] = (
            "Token-rate estimate at $0.30 input / $2.50 output per million; not an "
            "invoice. INR upper-bound uses 150 INR/USD."
        )
        Path(options["output"]).write_text(json.dumps(report, indent=2) + "\n")
