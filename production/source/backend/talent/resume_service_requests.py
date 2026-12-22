"""Truthful Option 1 evidence. No candidate consent is inferred or backfilled."""

import hashlib
from datetime import timedelta

from django.conf import settings
from django.db import DatabaseError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework.exceptions import ValidationError

from .models import Resume, ResumeServiceRequest
from .resume_rights import external_ai_denied


def service_configuration():
    try:
        starts = parse_datetime(settings.RESUME_SERVICE_STARTS_AT or "")
        service_date = parse_date(settings.LEGAL_RESUME_SERVICE_EFFECTIVE_DATE or "")
        privacy_date = parse_date(settings.LEGAL_PRIVACY_EFFECTIVE_DATE or "")
    except ValueError:
        return None
    if not (
        settings.LEGAL_RESUME_SERVICE_APPROVED
        and settings.LEGAL_CONTENT_APPROVED
        and not settings.LEGAL_WORKFLOW_PREVIEW
        and starts
        and timezone.is_aware(starts)
        and service_date
        and privacy_date
        and service_date <= timezone.localdate()
        and privacy_date <= timezone.localdate()
        # A later approved Privacy Policy must not disable the already approved
        # requested-service path. New requests still bind the active policy hash.
        and starts.date() >= service_date
        and starts <= timezone.now()
        and settings.LEGAL_RESUME_SERVICE_VERSION
        and not settings.LEGAL_RESUME_SERVICE_VERSION.lower().startswith(("draft", "unpublished"))
        and len(settings.LEGAL_RESUME_SERVICE_SHA256) == 64
        and all(c in "0123456789abcdef" for c in settings.LEGAL_RESUME_SERVICE_SHA256)
        and settings.LEGAL_RESUME_SERVICE_DECISION_REFERENCE
        and not settings.LEGAL_RESUME_SERVICE_DECISION_REFERENCE.strip()
        .lower()
        .startswith(("unconfirmed", "pending", "unknown"))
        and len(settings.LEGAL_RESUME_SERVICE_PRIVACY_SHA256) == 64
        and settings.LEGAL_RESUME_SERVICE_PRIVACY_SHA256 == settings.LEGAL_PRIVACY_SHA256
    ):
        return None
    return starts


def _fresh(resume, starts):
    # Only uploads made after this rollout's explicit start; no retrospective opt-in.
    if not starts or resume.uploaded_at < starts:
        return False
    relation = (
        resume.candidate.resumes
        if resume.candidate_id
        else (resume.career_application.resume_versions)
    )
    return relation.order_by("-version", "-pk").values_list("pk", flat=True).first() == resume.pk


def service_request_allowed(resume):
    try:
        if not _fresh(resume, service_configuration()) or external_ai_denied(resume):
            return False
        identity = (
            {"flow": "candidate", "action": "profile_submit", "actor_id": resume.candidate.user_id}
            if resume.candidate_id
            else {"flow": "career_application", "action": "career_submit", "actor__isnull": True}
        )
        evidence = (
            ResumeServiceRequest.objects.filter(
                **identity,
                resume=resume,
                resume_version=resume.version,
                file_sha256=resume.file_sha256,
                notice_version=settings.LEGAL_RESUME_SERVICE_VERSION,
                notice_sha256=settings.LEGAL_RESUME_SERVICE_SHA256,
                decision_reference=settings.LEGAL_RESUME_SERVICE_DECISION_REFERENCE,
                basis="requested_service_processing",
                privacy_version=settings.LEGAL_PRIVACY_VERSION,
                privacy_sha256=settings.LEGAL_RESUME_SERVICE_PRIVACY_SHA256,
            )
            .exclude(file_sha256="")
            .first()
        )
        return bool(
            evidence
            and hashlib.sha256(evidence.notice_text.encode()).hexdigest()
            == settings.LEGAL_RESUME_SERVICE_SHA256
        )
    except (DatabaseError, Resume.DoesNotExist):
        return False


def record_service_request(resume, *, action, submitted_version, actor=None):
    """Called only by existing successful submission actions, with the shown notice version.

    Missing/stale notice or unavailable evidence storage keeps rules-only submission working.
    No history is opted in and no arbitrary owner/actor API is exposed.
    """
    from . import legal

    if not settings.LEGAL_RESUME_SERVICE_APPROVED:
        return None
    try:
        with transaction.atomic():
            current = (
                Resume.objects.select_for_update(of=("self",))
                .select_related("candidate", "career_application")
                .get(pk=resume.pk)
            )
            if not _fresh(current, service_configuration()) or external_ai_denied(current):
                return None
            if current.candidate_id:
                if (
                    action != "profile_submit"
                    or actor is None
                    or not actor.is_active
                    or not actor.is_authenticated
                    or actor.pk != current.candidate.user_id
                ):
                    return None
                flow = "candidate"
            else:
                if action != "career_submit" or actor is not None:
                    return None
                flow = "career_application"
            docs = legal.documents()
            doc = docs.get("resume_processing")
            privacy = docs.get("privacy")
            if (
                not privacy
                or privacy["unpublished"]
                or privacy["version"] != settings.LEGAL_PRIVACY_VERSION
                or privacy["sha256"] != settings.LEGAL_RESUME_SERVICE_PRIVACY_SHA256
            ):
                return None
            if not doc or doc["unpublished"] or submitted_version != doc["version"]:
                return None
            if (
                doc["version"] != settings.LEGAL_RESUME_SERVICE_VERSION
                or doc["sha256"] != settings.LEGAL_RESUME_SERVICE_SHA256
            ):
                return None
            # Digest was computed by the trusted upload path, not supplied by the browser.
            # Do not fetch the private object again on the submission request.
            digest = current.file_sha256
            if len(digest) != 64 or not all(c in "0123456789abcdef" for c in digest):
                return None
            request, _ = ResumeServiceRequest.objects.get_or_create(
                resume=current,
                defaults={
                    "actor": actor,
                    "flow": flow,
                    "action": action,
                    "resume_version": current.version,
                    "file_sha256": digest,
                    "notice_version": doc["version"],
                    "notice_sha256": doc["sha256"],
                    "notice_text": doc["text"],
                    "privacy_version": privacy["version"],
                    "privacy_sha256": privacy["sha256"],
                    "decision_reference": settings.LEGAL_RESUME_SERVICE_DECISION_REFERENCE,
                },
            )
            resume.file_sha256 = digest
            return request
    except (DatabaseError, OSError, ValueError, ValidationError):
        return None


def queue_current_service_followup(resume):
    """Only a finite explicitly scoped NEW canary; never a broad historical retry."""
    if (
        settings.RESUME_AI_ROLLOUT_MODE != "canary"
        or not 1 <= len(settings.RESUME_AI_CANARY_RESUME_IDS) <= 3
        or resume.pk not in settings.RESUME_AI_CANARY_RESUME_IDS
        or not service_request_allowed(resume)
    ):
        return "not_eligible"
    if resume.uploaded_at < timezone.now() - timedelta(hours=1):
        return "not_fresh_canary"
    from .resume_field_jobs import enqueue_reprocess

    owner = resume.candidate if resume.candidate_id else resume.career_application
    try:
        with transaction.atomic():
            request = ResumeServiceRequest.objects.select_for_update().get(resume=resume)
            if request.followup_queued_at:
                return "already_queued"
            current = Resume.objects.get(pk=resume.pk)
            if (current.extracted_data or {}).get("_hybrid_fields", {}).get("ai_reason") in {
                "validated",
                "partial_validation",
            }:
                return "already_extracted"
            outcome = enqueue_reprocess(owner, expected_version=resume.version, retry_failed=True)
            if outcome == "queued":
                request.followup_queued_at = timezone.now()
                request.save(update_fields=["followup_queued_at"])
            return outcome
    except Exception:
        # A follow-up dispatch must never turn a committed submission into a failure.
        return "rules_only_dispatch_unavailable"
