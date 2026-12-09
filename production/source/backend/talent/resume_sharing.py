"""Explicit bearer grants for individually authorised resume sharing."""
import hashlib
import re
import secrets

from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_GET

from .models import DeletionRequest, Resume, ResumeShareGrant


def available(resume):
    from .account_recovery import recovery_quarantined
    from .candidate_experience import resume_identity_issue

    if (not resume.candidate.user.is_active or resume.scan_status != "clean"
            or resume.processing_status != "completed" or recovery_quarantined()
            or resume_identity_issue(resume, resume.candidate)
            or DeletionRequest.objects.filter(
                subject_user_id=resume.candidate.user_id,
                subject_joined_at=resume.candidate.user.date_joined,
            ).exists()):
        raise Http404("Resume unavailable")


def issue_grant(user, resume, source):
    if not user.is_active or not user.is_staff or not (
        user.has_perm("talent.view_resume") and user.has_perm("talent.download_candidate_resume")
    ):
        raise PermissionDenied
    available(resume)
    token = secrets.token_urlsafe(32)
    grant = ResumeShareGrant.objects.create(
        resume_id=resume.pk, token_hash=hashlib.sha256(token.encode()).hexdigest(),
        file_name=resume.file.name, file_sha256=resume.file_sha256,
        source=source, issued_by_id=user.pk,
    )
    return grant, token


@require_GET
def shared_resume(request, token):
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise Http404
    grant = get_object_or_404(
        ResumeShareGrant, token_hash=hashlib.sha256(token.encode()).hexdigest(), revoked_at=None,
    )
    resume = get_object_or_404(Resume.objects.select_related("candidate__user"), pk=grant.resume_id)
    available(resume)
    if resume.file.name != grant.file_name or resume.file_sha256 != grant.file_sha256:
        raise Http404("Resume changed")
    download = request.GET.get("download") == "1"
    field, filename = resume.file, resume.original_name
    if not download and not filename.lower().endswith(".pdf"):
        if not grant.pdf_preview:
            raise Http404("PDF preview unavailable")
        field, filename = grant.pdf_preview, filename.rsplit(".", 1)[0] + ".pdf"
    try:
        handle = field.open("rb")
    except FileNotFoundError:
        raise Http404("Resume unavailable") from None
    except Exception:
        response = HttpResponse("Resume temporarily unavailable.", status=503)
        response["Cache-Control"] = "private, no-store"
        return response
    if not download:
        if handle.read(5) != b"%PDF-":
            handle.close()
            raise Http404("PDF preview unavailable")
        handle.seek(0)
    response = FileResponse(
        handle, as_attachment=download, filename=filename,
        content_type=None if download else "application/pdf",
    )
    response["Cache-Control"] = "private, no-store"
    response["Referrer-Policy"] = "no-referrer"
    response["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    response["X-Content-Type-Options"] = "nosniff"
    ResumeShareGrant.objects.filter(pk=grant.pk).update(last_accessed_at=timezone.now())
    return response
