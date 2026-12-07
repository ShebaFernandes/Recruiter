"""Explicit local-only Gemini trial using fixed fictional text, never real resumes."""

import hashlib

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.test import override_settings
from django.utils import timezone

from talent.engineering_ai import VERSION, enqueue_ai, process_next_ai_job
from talent.models import CandidateProfile, EngineeringExtractionJob, Resume, ResumeAIUsage

TEXT = (
    "Project: Fictional Checkout\n"
    "When a payment partner stopped responding, I kept checkout accepting orders "
    "by recording pending payments and reconciling them after recovery. "
    "This prevented customers from losing their carts."
)


class Command(BaseCommand):
    help = "Run one fictional local Gemini free-tier trial within existing budget limits."

    def handle(self, *args, **options):
        if not settings.DEBUG or settings.APP_ENV != "local":
            raise CommandError("Restricted to local DEBUG mode.")
        if settings.RESUME_AI_PROVIDER != "gemini":
            raise CommandError(
                "This synthetic free-tier trial requires the existing Gemini provider."
            )
        if EngineeringExtractionJob.objects.filter(
            extractor_version=VERSION, state__in=["queued", "retry", "processing"]
        ).exists():
            raise CommandError("Finish other AI jobs before running the fictional trial.")
        call_command("seed_engineering_catalog")
        user = User.objects.create(
            username="synthetic-ai-trial-" + timezone.now().strftime("%Y%m%d%H%M%S")
        )
        candidate = CandidateProfile.objects.create(
            user=user, full_name="Fictional AI trial", visibility="not_looking"
        )
        # Synthetic fixture permission is never presented as a real person's consent.
        version = "local-fictional-data-only-v1"
        digest = hashlib.sha256(
            b"Fixed fictional text for a local provider integration test."
        ).hexdigest()
        with override_settings(
            ENGINEERING_AI_ENABLED=True,
            ENGINEERING_EXTRACTION_ENABLED=True,
            RESUME_AI_ENABLED=True,
            RESUME_AI_EXTERNAL_PROCESSING_APPROVED=True,
            RESUME_AI_GEMINI_FREE_TIER_APPROVED=True,
            RESUME_AI_ALLOW_PAID=False,
            RESUME_AI_ROLLOUT_MODE="consenting",
            LEGAL_RESUME_AI_VERSION=version,
            LEGAL_RESUME_AI_SHA256=digest,
            RESUME_AI_MAX_OUTPUT_TOKENS=min(settings.RESUME_AI_MAX_OUTPUT_TOKENS, 2048),
        ):
            resume = Resume.objects.create(
                candidate=candidate,
                file="fictional-ai-trial.docx",
                original_name="fictional-ai-trial.docx",
                processing_status="completed",
                scan_status="clean",
                extracted_data={"raw_text": TEXT},
                ai_processing_consent_at=timezone.now(),
                ai_processing_consent_version=version,
                ai_processing_consent_sha256=digest,
            )
            job = enqueue_ai(resume)
            process_next_ai_job()
            job.refresh_from_db()
            usage = ResumeAIUsage.objects.filter(resume=resume).order_by("-id").first()
            self.stdout.write(
                f"Fictional AI trial: state={job.state}; findings={job.findings_count}; "
                f"code={job.error_code or 'none'}"
            )
            if usage:
                self.stdout.write(
                    f"Provider outcome={usage.outcome}; HTTP={usage.http_status}; "
                    f"failure={usage.failure_category or 'none'}"
                )
            success = job.state == "completed" and job.findings_count > 0
        # Deletion removes all fictional content; detached billing counters remain.
        user.delete()
        if not success:
            raise CommandError(
                "Fictional AI trial did not produce findings. No real resume was sent."
            )
