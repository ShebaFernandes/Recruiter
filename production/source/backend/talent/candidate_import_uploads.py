"""Private bulk-resume staging and reviewed details; no candidate writes during preview."""

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

from django import forms
from django.conf import settings
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.db.models import Max, Sum
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .candidate_import import FIELDS, context, require_importer, value
from .candidate_import_google import ImportProblem
from .enquiry_uploads import scan_enquiry_upload
from .models import CandidateImportBatch, CandidateImportRow, FileCleanupJob
from .storage_cleanup import schedule_cleanup, store_private_upload

MAX_FILES = 25
MAX_TOTAL = 50 * 1024 * 1024


def local_details(uploaded):
    """Use an isolated, resource-limited subprocess, not an external processing provider."""
    uploaded.seek(0)
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "talent.candidate_import_parse",
                Path(uploaded.name).suffix.lower(),
            ],
            input=uploaded.read(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=True,
            cwd=Path(__file__).resolve().parents[1],
            env={"PATH": os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8"},
        )
        if len(result.stdout) > 32000:
            raise ValueError("Preview too large")
        data = json.loads(result.stdout)
        if data.get("_rejected") == "not_resume":
            raise ImportProblem(
                "This file could not be verified as a resume. "
                "Upload a text-based PDF/DOCX CV with career or skills information."
            )
        return {key: str(data.get(key, ""))[:2000] for key in FIELDS}
    except (subprocess.SubprocessError, ValueError) as error:
        raise ImportProblem(
            "Resume could not be read. Use an unencrypted PDF or valid DOCX."
        ) from error
    finally:
        uploaded.seek(0)


def validate_upload(uploaded):
    uploaded.name = re.sub(r"[\x00-\x1f\x7f]", "", Path(uploaded.name).name)
    extension = Path(uploaded.name).suffix.lower()
    if extension not in {".pdf", ".docx"}:
        raise ImportProblem("Choose a PDF or DOCX resume.")
    if not uploaded.size or uploaded.size > min(settings.RESUME_MAX_BYTES, 5 * 1024 * 1024):
        raise ImportProblem("Each resume must be nonempty and at most 5 MB.")
    signature = uploaded.read(5)
    uploaded.seek(0)
    if not signature.startswith(b"%PDF-" if extension == ".pdf" else b"PK"):
        raise ImportProblem("The file content does not match its PDF or DOCX extension.")


def stage_file(user, batch_id, uploaded):
    require_importer(user)
    validate_upload(uploaded)
    batch = CandidateImportBatch.objects.get(pk=batch_id, actor=user, source="files")
    if batch.confirmed_at:
        raise ImportProblem("This import is already confirmed. Start another upload preview.")
    if batch.created_at < timezone.now() - timedelta(days=7):
        raise ImportProblem("This preview expired. Start another upload preview.")
    digest = hashlib.sha256(uploaded.read()).hexdigest()
    uploaded.seek(0)
    previous = batch.rows.filter(file_sha256=digest).first()
    if previous:
        return previous
    try:
        scan_enquiry_upload(uploaded)
    except Exception as error:
        raise ImportProblem(
            "Resume security scan failed or is unavailable. This file was not added."
        ) from error
    details = local_details(uploaded)
    details["resume"] = Path(uploaded.name).name[:255]
    stored = store_private_upload(uploaded, "candidate-import-previews", uploaded.name)
    try:
        with transaction.atomic():
            batch = CandidateImportBatch.objects.select_for_update().get(pk=batch_id, actor=user)
            require_importer(user)
            if batch.confirmed_at or batch.created_at < timezone.now() - timedelta(days=7):
                raise ImportProblem("This preview is confirmed or expired. Start another preview.")
            previous = batch.rows.filter(file_sha256=digest).first()
            if previous:
                schedule_cleanup(stored)
                return previous
            size = batch.rows.aggregate(size=Sum("file_size"))["size"] or 0
            if batch.rows.count() >= MAX_FILES or size + uploaded.size > MAX_TOTAL:
                raise ImportProblem("Each batch supports up to 25 resumes and 50 MB total.")
            row_number = (batch.rows.aggregate(last=Max("row_number"))["last"] or 0) + 1
            row = CandidateImportRow.objects.create(
                batch=batch,
                row_number=row_number,
                values=[details.get(key, "") for key in FIELDS],
                uploaded_file=stored,
                original_name=details["resume"],
                file_sha256=digest,
                file_size=uploaded.size,
                upload_note=(
                    "Check the detected name/email against the resume before confirming."
                    if details.get("name") and details.get("email")
                    else "Name/email needs review. Use Edit details before confirming."
                ),
            )
            FileCleanupJob.objects.filter(name=stored).update(
                available_at=batch.created_at + timedelta(days=7),
            )
        return row
    except BaseException:
        schedule_cleanup(stored)
        raise


def staged_resume(row):
    if not row.uploaded_file:
        raise ImportProblem("The preview resume is unavailable. Upload it again.")
    if row.batch.created_at < timezone.now() - timedelta(days=7):
        raise ImportProblem("The upload preview expired. Upload the resume again.")
    try:
        with default_storage.open(row.uploaded_file.name, "rb") as handle:
            content = handle.read(settings.RESUME_MAX_BYTES + 1)
    except Exception as error:
        raise ImportProblem("The private preview file is unavailable. Upload it again.") from error
    if (
        len(content) > settings.RESUME_MAX_BYTES
        or hashlib.sha256(content).hexdigest() != row.file_sha256
    ):
        raise ImportProblem("The preview file could not be verified. Upload it again.")
    return SimpleUploadedFile(row.original_name, content)


class ResumeDetailsForm(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for key, label in FIELDS.items():
            if key not in {"resume", "timestamp"}:
                self.fields[key] = forms.CharField(
                    label=label,
                    required=key in {"name", "email"},
                    max_length=2000,
                    widget=forms.Textarea(attrs={"rows": 3})
                    if key in {"skills", "answer", "education", "summary"}
                    else forms.TextInput(),
                )
        self.fields["name"] = forms.CharField(max_length=180, label="Full name")
        self.fields["email"] = forms.EmailField(max_length=150, label="Email")


@never_cache
@require_http_methods(["POST"])
def create(request):
    require_importer(request.user)
    batch = CandidateImportBatch.objects.create(
        actor=request.user,
        source="files",
        spreadsheet_id="uploads",
        sheet_id=0,
        sheet_title="Uploaded resumes",
        headers=["Resume filename" if key == "resume" else label for key, label in FIELDS.items()],
        mapping={key: str(i) for i, key in enumerate(FIELDS)},
    )
    urls = {
        "upload_url": reverse("admin:enter_candidate_import_upload", args=[batch.pk]),
        "preview_url": reverse("admin:enter_candidate_import_batch", args=[batch.pk]),
    }
    if getattr(request, "is_workspace", False):
        from .workspace_middleware import workspace_url

        urls = {key: workspace_url(url) for key, url in urls.items()}
    return JsonResponse(urls)


@never_cache
@require_http_methods(["POST"])
@transaction.non_atomic_requests
def upload(request, batch_id):
    require_importer(request.user)
    get_object_or_404(CandidateImportBatch, pk=batch_id, actor=request.user, source="files")
    uploaded = request.FILES.get("resume")
    if uploaded is None or len(request.FILES.getlist("resume")) != 1:
        return JsonResponse({"error": "Upload one resume per request."}, status=400)
    try:
        row = stage_file(request.user, batch_id, uploaded)
    except ImportProblem as error:
        return JsonResponse({"error": str(error)}, status=400)
    return JsonResponse({"row": row.row_number, "name": row.original_name})


@never_cache
@require_http_methods(["GET", "POST"])
def edit(request, batch_id, row_id):
    require_importer(request.user)
    row = get_object_or_404(
        CandidateImportRow.objects.select_related("batch"),
        pk=row_id,
        batch_id=batch_id,
        batch__actor=request.user,
        batch__source="files",
    )
    if row.batch.confirmed_at:
        return redirect("admin:enter_candidate_import_batch", batch_id=batch_id)
    form = ResumeDetailsForm(request.POST or None, initial={key: value(row, key) for key in FIELDS})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            batch = CandidateImportBatch.objects.select_for_update().get(pk=batch_id)
            require_importer(request.user)
            if batch.confirmed_at:
                return redirect("admin:enter_candidate_import_batch", batch_id=batch_id)
            for key, text in form.cleaned_data.items():
                row.values[int(batch.mapping[key])] = text
            row.save(update_fields=["values"])
        return redirect("admin:enter_candidate_import_batch", batch_id=batch_id)
    return TemplateResponse(
        request,
        "admin/enter/candidate_import_details.html",
        context(request, batch=row.batch, row=row, form=form),
    )


@never_cache
@require_http_methods(["GET"])
def preview_file(request, batch_id, row_id):
    require_importer(request.user)
    row = get_object_or_404(
        CandidateImportRow.objects.select_related("batch"),
        pk=row_id,
        batch_id=batch_id,
        batch__actor=request.user,
        batch__source="files",
    )
    try:
        uploaded = staged_resume(row)
    except ImportProblem as error:
        raise Http404(str(error)) from None
    response = FileResponse(
        uploaded,
        as_attachment=not row.original_name.lower().endswith(".pdf"),
        filename=row.original_name,
    )
    response["Content-Type"] = (
        "application/pdf"
        if row.original_name.lower().endswith(".pdf")
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Referrer-Policy"] = "no-referrer"
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response
