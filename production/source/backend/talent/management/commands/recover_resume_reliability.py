"""Explicit, once-per-release recovery of saved files after reviewed parser fixes."""

import json

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from talent.account_recovery import recovery_quarantined
from talent.candidate_experience import resume_identity_issue
from talent.models import Resume, ResumeProcessingJob

RELEASE = "reliability-20261210-v1"


def blocked(resume):
    if resume.processing_status != "failed" or resume.processing_job.state != "failed":
        return "not_failed"
    if resume.scan_status == "infected":
        return "security_rejected"
    if resume.scan_status != "clean":
        return "scan_state_inconsistent"
    if not resume.candidate.user.is_active:
        return "inactive_account"
    if Resume.objects.filter(candidate=resume.candidate, version__gt=resume.version).exists():
        return "superseded"
    if resume_identity_issue(resume, resume.candidate):
        return "identity_review"
    if RELEASE in resume.extracted_data.get("_reliability_recoveries", []):
        return "release_retry_used"
    return None


class Command(BaseCommand):
    help = "Plan saved-resume recovery; --apply requires explicit approved resume IDs."

    def add_arguments(self, parser):
        parser.add_argument("--resume-id", action="append", type=int, required=True)
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        if recovery_quarantined():
            raise CommandError("Recovery quarantine blocks resume retries.")
        ids = set(options["resume_id"])
        if len(ids) > 20:
            raise CommandError("Review a maximum of 20 files per batch.")
        for rid in sorted(ids):
            with transaction.atomic():
                # Lock the same lease row used by normal retry/processing paths.
                job = ResumeProcessingJob.objects.select_for_update().get(resume_id=rid)
                resume = Resume.objects.select_related("candidate__user").get(pk=rid)
                resume.processing_job = job
                reason = blocked(resume)
                if not reason and not resume.file.storage.exists(resume.file.name):
                    reason = "source_unavailable"
                if reason or not options["apply"]:
                    self.stdout.write(
                        json.dumps(
                            {"resume_id": rid, "status": reason or "eligible", "applied": False}
                        )
                    )
                    continue
                data = dict(resume.extracted_data)
                data["_reliability_recoveries"] = [
                    *data.get("_reliability_recoveries", []),
                    RELEASE,
                ]
                data["_rules_only_retry"] = True
                resume.extracted_data = data
                resume.processing_status = "queued"
                resume.scan_status = "quarantined"
                resume.processing_error = ""
                resume.save(
                    update_fields=[
                        "extracted_data",
                        "processing_status",
                        "scan_status",
                        "processing_error",
                        "processing_updated_at",
                    ]
                )
                job.state = "queued"
                job.phase = ""
                job.attempts = 0
                job.available_at = timezone.now()
                job.locked_at = job.enqueued_at = job.completed_at = None
                job.last_error = ""
                job.save()
                from talent.views import _enqueue_resume_safely

                transaction.on_commit(lambda job_id=job.pk: _enqueue_resume_safely(job_id))
                self.stdout.write(
                    json.dumps({"resume_id": rid, "status": "queued", "applied": True})
                )
