"""Owner-specific persistence around the shared engine and existing durable jobs."""

import hashlib
import json
from copy import deepcopy
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import DatabaseError, transaction
from django.utils import timezone

from .models import (
    CandidateProfile,
    CareerApplication,
    RateLimitBucket,
    Resume,
    ResumeAIUsage,
    ResumeExtractionRun,
    ResumeProcessingJob,
)
from .resume_fields import FIELDS, VERSION, extract_fields, project_fields


def queue_career_resume(application, *, consent_document=None, file_sha256=""):
    """An independently owned version; no email lookup and no synchronous parsing."""
    with transaction.atomic():
        owner = CareerApplication.objects.select_for_update().get(pk=application.pk)
        existing = owner.resume_versions.order_by("-version", "-pk").first()
        if existing and existing.file.name == owner.resume.name:
            return existing
        resume = Resume.objects.create(
            career_application=owner,
            file=owner.resume.name,
            original_name=owner.original_filename or Path(owner.resume.name).name,
            file_sha256=file_sha256,
            version=(existing.version + 1 if existing else 1),
            ai_processing_consent_at=timezone.now() if consent_document else None,
            ai_processing_consent_version=consent_document["version"] if consent_document else "",
            ai_processing_consent_sha256=consent_document["sha256"] if consent_document else "",
        )
        job = ResumeProcessingJob.objects.create(
            resume=resume, max_attempts=settings.RESUME_JOB_MAX_ATTEMPTS
        )

        # Durable job remains dispatchable even if SQS is temporarily unavailable.
        def enqueue():
            from .resume_processing import enqueue_resume_job

            try:
                enqueue_resume_job(job.pk)
            except Exception:
                pass  # No document/provider exception text in logs or the public response.

        transaction.on_commit(enqueue)
        return resume


def reserve_fields_attempt(job, tokens):
    """Use the existing global billing ledger; reserve throughput under the same lock."""
    from .resume_processing import _owns_attempt, _reserve_ai_attempt

    with transaction.atomic():
        lock, _ = RateLimitBucket.objects.get_or_create(
            key="resume-ai-budget", defaults={"window_started_at": timezone.now(), "count": 0}
        )
        RateLimitBucket.objects.select_for_update().get(pk=lock.pk)
        if not _owns_attempt(ResumeProcessingJob.objects.get(pk=job.pk), job):
            return False
        cutoff = timezone.now() - timedelta(minutes=1)
        usage = ResumeAIUsage.objects.filter(created_at__gte=cutoff)
        if usage.count() >= settings.RESUME_HYBRID_REQUESTS_PER_MINUTE:
            return False
        inflight = ResumeAIUsage.objects.filter(
            outcome="reserved",
            created_at__gte=timezone.now()
            - timedelta(seconds=settings.RESUME_PROCESSING_TIMEOUT_SECONDS),
        )
        if inflight.count() >= settings.RESUME_HYBRID_MAX_CONCURRENT_AI:
            return False
        return _reserve_ai_attempt(job, tokens)


def extract_version(resume, rules, job, *, previous=None):
    from .resume_processing import (
        _record_ai_attempt,
        _resume_ai_allowed,
        resume_ai_processing_approved,
    )
    from .resume_service_requests import service_request_allowed
    from .resume_text_safety import database_safe_extraction

    previous = (resume.extracted_data or {}) if previous is None else previous
    allowed = (
        resume_ai_processing_approved()
        and settings.RESUME_AI_ALLOW_PAID
        and _resume_ai_allowed(resume)
        and not previous.get("_rules_only_retry")
        and (
            settings.APP_ENV != "production"
            or service_request_allowed(resume)
            or (bool(settings.RESUME_HYBRID_AI_CONSENT_VERSION)
                and resume.ai_processing_consent_version
                == settings.RESUME_HYBRID_AI_CONSENT_VERSION)
        )
    )
    protected = set()
    if getattr(resume, "candidate_id", None):
        for edited in resume.candidate.resumes.values_list(
            "extracted_data___candidate_edited_fields", flat=True
        ):
            protected.update(edited or [])
    elif getattr(resume, "career_application_id", None):
        protected.update(resume.career_application.extraction_protected_fields or [])
    cached = previous.get("_hybrid_fields")
    if (
        previous.get("_hybrid_retry_unresolved")
        and cached
        and cached.get("ai_reason") != "validated"
    ):
        cached = None
    rules = database_safe_extraction(rules)

    def permission_current():
        from .resume_rights import external_ai_denied

        try:
            current = Resume.objects.get(pk=resume.pk)
            if external_ai_denied(current):
                return False
            return not allowed or _resume_ai_allowed(current)
        except (Resume.DoesNotExist, DatabaseError):
            return False

    fields = extract_fields(
        rules,
        ai_allowed=allowed,
        reserve=lambda tokens: reserve_fields_attempt(job, tokens),
        record=_record_ai_attempt,
        cached=cached,
        resume_version=resume.version,
        ai_excluded_fields=protected,
        still_allowed=permission_current,
    )
    return database_safe_extraction(project_fields(rules, fields))


def protect_career_fields(application, changed):
    fields = set(changed) & set(FIELDS)
    if fields:
        application.extraction_protected_fields = sorted(
            set(application.extraction_protected_fields or []) | fields
        )
        application.save(update_fields=["extraction_protected_fields"])


def apply_fields(resume, extracted, *, mode="missing"):
    """Called with owner/resume locks. Nonblank legacy values are review-only by default."""
    fields = extracted["_hybrid_fields"]
    owner = resume.candidate if resume.candidate_id else resume.career_application
    latest = (
        (owner.resumes if resume.candidate_id else owner.resume_versions)
        .order_by("-version", "-pk")
        .first()
    )
    before = {key: deepcopy(getattr(owner, key)) for key in FIELDS}
    proposals = {key: deepcopy(extracted.get(key)) for key in FIELDS}
    company = fields["designation"].get("company", "")
    if (
        company
        and getattr(owner, "current_company", "")
        and owner.current_company.strip().casefold() != company.strip().casefold()
    ):
        fields["assessments"]["headline"] = {
            **fields["assessments"]["headline"],
            "status": "review",
            "reasons": ["employer_conflicts_with_saved_answer"],
            "evidence_validated": False,
        }
    result_hash = hashlib.sha256(
        json.dumps([proposals, fields["assessments"]], sort_keys=True).encode()
    ).hexdigest()
    run, created = ResumeExtractionRun.objects.get_or_create(
        resume=resume,
        parser_version=VERSION,
        document_sha256=fields["document_sha256"],
        result_sha256=result_hash,
        mode=mode,
        defaults={
            "before_values": before,
            "proposed_values": proposals,
            "assessments": fields["assessments"],
        },
    )
    if (
        not created
        or latest.pk != resume.pk
        or (resume.career_application_id and owner.resume.name != resume.file.name)
    ):
        return run
    protected = set(getattr(owner, "extraction_protected_fields", []) or [])
    if resume.candidate_id:
        for data in owner.resumes.values_list("extracted_data", flat=True).iterator(chunk_size=10):
            protected.update(data.get("_candidate_edited_fields") or [])
    applied = {}
    for key in FIELDS:
        quality = fields["assessments"][key]
        if (
            mode == "missing"
            and key not in protected
            and not before[key]
            and proposals[key]
            and (quality["status"] == "accepted" or (key == "skills" and fields["skills"]))
        ):
            setattr(owner, key, proposals[key])
            applied[key] = proposals[key]
    if applied:
        owner.save(update_fields=list(applied))
    run.applied_values = applied
    run.save(update_fields=["applied_values"])
    return run


def rollback_run(run):
    """Restore only this run's writes if nobody has subsequently changed those fields."""
    with transaction.atomic():
        run = (
            ResumeExtractionRun.objects.select_for_update().select_related("resume").get(pk=run.pk)
        )
        resume = run.resume
        model = CandidateProfile if resume.candidate_id else CareerApplication
        owner = model.objects.select_for_update().get(
            pk=resume.candidate_id or resume.career_application_id
        )
        latest = (
            (owner.resumes if resume.candidate_id else owner.resume_versions)
            .order_by("-version", "-pk")
            .first()
        )
        if (
            run.rolled_back_at
            or latest.pk != resume.pk
            or (resume.career_application_id and owner.resume.name != resume.file.name)
        ):
            return []
        protected = set(getattr(owner, "extraction_protected_fields", []) or [])
        if resume.candidate_id:
            for data in owner.resumes.values_list("extracted_data", flat=True):
                protected.update(data.get("_candidate_edited_fields") or [])
        restored = []
        for key, value in run.applied_values.items():
            if key not in protected and getattr(owner, key) == value:
                setattr(owner, key, run.before_values[key])
                restored.append(key)
        if restored:
            owner.save(update_fields=restored)
        run.rolled_back_at = timezone.now()
        run.save(update_fields=["rolled_back_at"])
        return restored


def process_career_job(job, resume):
    """Same scanner, parser, field engine, bounded child and queue as Candidate jobs."""
    from .resume_processing import (
        ResumeInfectedError,
        _owns_attempt,
        _retry_or_fail,
        _set_job_phase,
        get_resume_scanner,
    )
    from .services import parse_resume

    try:
        if resume.scan_status != "clean":
            with resume.file.open("rb") as source:
                get_resume_scanner().scan(source)
            Resume.objects.filter(pk=resume.pk).update(scan_status="clean")
            resume.scan_status = "clean"
        if not _set_job_phase(job, "extracting"):
            return "superseded"
        with resume.file.open("rb") as source:
            rules = parse_resume(source, resume.original_name)
            source.seek(0)
            hasher = hashlib.sha256()
            while chunk := source.read(65536):
                hasher.update(chunk)
            digest = hasher.hexdigest()
        if not rules.get("raw_text", "").strip():
            raise ValueError("No readable text")
        resume.file_sha256 = digest
        extracted = extract_version(resume, rules, job)
        extracted.pop("_evidence_views", None)
        extracted.pop("_layout_regions", None)
        with transaction.atomic():
            locked = ResumeProcessingJob.objects.select_for_update().get(pk=job.pk)
            if not _owns_attempt(locked, job):
                return "superseded"
            owner = CareerApplication.objects.select_for_update().get(
                pk=resume.career_application_id
            )
            current = Resume.objects.select_for_update().get(pk=resume.pk)
            current.career_application = owner
            apply_fields(
                current, extracted, mode=current.extracted_data.get("_hybrid_mode", "missing")
            )
            extracted["_ai_requests"] = current.extracted_data.get("_ai_requests", 0)
            current.extracted_data = extracted
            current.file_sha256 = digest
            current.processing_status = "completed"
            current.processing_error = ""
            current.scan_status = "clean"
            current.save(
                update_fields=[
                    "extracted_data",
                    "file_sha256",
                    "processing_status",
                    "processing_error",
                    "scan_status",
                    "processing_updated_at",
                ]
            )
            locked.state = "completed"
            locked.completed_at = timezone.now()
            locked.locked_at = None
            locked.phase = "validating"
            locked.save(update_fields=["state", "completed_at", "locked_at", "phase", "updated_at"])
        return "completed"
    except ResumeInfectedError:
        with transaction.atomic():
            failed = ResumeProcessingJob.objects.select_for_update().get(pk=job.pk)
            if not _owns_attempt(failed, job):
                return "superseded"
            failed.state = "failed"
            failed.attempts = failed.max_attempts
            failed.locked_at = None
            failed.last_error = "The file did not pass its security scan."
            failed.save(
                update_fields=["state", "attempts", "locked_at", "last_error", "updated_at"]
            )
            Resume.objects.filter(pk=resume.pk).update(
                scan_status="infected",
                processing_status="failed",
                processing_error=failed.last_error,
                processing_updated_at=timezone.now(),
            )
        return "infected"
    except Exception:
        return _retry_or_fail(
            job.pk, "Resume field extraction could not finish safely.", claimed=job
        )


def enqueue_reprocess(
    owner, *, mode="missing", expected_version=None, retry_failed=False, admit_if_idle=False
):
    """Idempotent explicit retry; never reset a live lease or grant AI consent."""
    import uuid

    from .resume_processing import enqueue_resume_job

    if mode not in {"missing", "review"}:
        raise ValueError("Invalid mode")
    with transaction.atomic():
        if admit_if_idle:
            admission, _ = RateLimitBucket.objects.get_or_create(
                key="resume-reprocess-admission",
                defaults={"window_started_at": timezone.now(), "count": 0},
            )
            RateLimitBucket.objects.select_for_update().get(pk=admission.pk)
            if ResumeProcessingJob.objects.filter(state__in=["queued", "processing"]).exists():
                return "worker_backlog"
        owner = type(owner).objects.select_for_update().get(pk=owner.pk)
        relation = owner.resumes if isinstance(owner, CandidateProfile) else owner.resume_versions
        resume = relation.order_by("-version", "-pk").first()
        if not resume and isinstance(owner, CareerApplication):
            if expected_version not in (None, 1):
                return "version_changed"
            resume = queue_career_resume(owner)
            data = {**resume.extracted_data, "_hybrid_mode": mode, "_hybrid_reprocess": True}
            Resume.objects.filter(pk=resume.pk).update(extracted_data=data)
            return "queued"
        if not resume:
            return "no_resume"
        if expected_version is not None and expected_version != resume.version:
            return "version_changed"
        resume = Resume.objects.select_for_update().get(pk=resume.pk)
        if resume.scan_status == "infected":
            return "security_blocked"
        if (
            resume.field_runs.filter(parser_version=VERSION, mode=mode).exists()
            and not retry_failed
        ):
            return "already_reviewed"
        job, created = ResumeProcessingJob.objects.select_for_update().get_or_create(resume=resume)
        if not created and job.state in {"queued", "processing"}:
            return "busy"
        job.state = "queued"
        job.attempts = 0
        job.locked_at = None
        job.completed_at = None
        job.enqueued_at = None
        job.available_at = timezone.now()
        job.idempotency_key = uuid.uuid4()
        job.last_error = ""
        job.save()
        resume.extracted_data = {
            **resume.extracted_data,
            "_hybrid_mode": mode,
            "_hybrid_retry_unresolved": retry_failed,
            "_hybrid_reprocess": True,
        }
        resume.processing_status = "queued"
        resume.save(update_fields=["extracted_data", "processing_status", "processing_updated_at"])

        def enqueue():
            try:
                enqueue_resume_job(job.pk)
            except Exception:
                pass

        transaction.on_commit(enqueue)
        return "queued"


def approve_run(run, requested_fields):
    """Authorised review can correct non-manual values, using optimistic conflict checks."""
    with transaction.atomic():
        run = (
            ResumeExtractionRun.objects.select_for_update().select_related("resume").get(pk=run.pk)
        )
        resume = run.resume
        owner_model = CandidateProfile if resume.candidate_id else CareerApplication
        owner = owner_model.objects.select_for_update().get(
            pk=resume.candidate_id or resume.career_application_id
        )
        latest = (
            (owner.resumes if resume.candidate_id else owner.resume_versions)
            .order_by("-version", "-pk")
            .first()
        )
        if run.rolled_back_at or latest.pk != resume.pk:
            return []
        protected = set(getattr(owner, "extraction_protected_fields", []) or [])
        if resume.candidate_id:
            for data in owner.resumes.values_list("extracted_data", flat=True):
                protected.update(data.get("_candidate_edited_fields") or [])
        changed = []
        for field in set(requested_fields) & set(FIELDS):
            if (
                field in protected
                or run.assessments[field]["status"] not in {"accepted", "not_applicable"}
                or getattr(owner, field) != run.before_values[field]
            ):
                continue
            value = run.proposed_values[field]
            # Clearing a wrong designation is allowed only after explicit human review.
            if value or field == "headline":
                setattr(owner, field, value)
                run.applied_values[field] = value
                changed.append(field)
        if changed:
            owner.save(update_fields=changed)
            run.save(update_fields=["applied_values"])
        return changed
