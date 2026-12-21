"""Preview, explicitly confirm, then import new candidates only; never send mail or run AI."""

import hashlib
import re
from decimal import Decimal, InvalidOperation

from django import forms
from django.contrib import admin
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.storage import default_storage
from django.core.validators import validate_email
from django.db import IntegrityError, connection, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path
from django.utils import timezone
from django.utils.html import format_html, format_html_join
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .account_recovery import recovery_quarantined
from .candidate_import_google import GoogleReader, ImportProblem, connection_email, drive_reference
from .enquiry_uploads import scan_enquiry_upload
from .models import CandidateImportBatch, CandidateImportRow, CandidateProfile, Resume, UserRole
from .staff_sections import can_import_candidates
from .storage_cleanup import store_private_upload

FIELDS = {
    "name": "Full name",
    "email": "Email",
    "phone": "Phone",
    "company": "Current company",
    "role": "Role / designation",
    "experience": "Years of experience",
    "current_ctc": "Current CTC (LPA)",
    "expected_ctc": "Expected CTC (LPA)",
    "skills": "Skills / tech stack",
    "notice": "Notice period / availability",
    "linkedin": "LinkedIn",
    "resume": "Drive resume link",
    "answer": "Meaningful work answer",
    "timestamp": "Original submission time",
    "location": "Current location",
    "education": "Education",
    "github": "GitHub",
    "summary": "Professional summary",
}
ALIASES = {
    "name": ["your name", "full name", "name"],
    "email": ["email", "email address"],
    "phone": ["contact details", "phone", "phone number", "mobile number"],
    "company": ["current company"],
    "role": ["your are a...", "you are a...", "role"],
    "experience": ["years of experience", "total experience"],
    "current_ctc": ["current ctc"],
    "expected_ctc": ["expected ctc"],
    "skills": ["primary tech stack in your most recent role?", "skills", "tech stack"],
    "notice": ["notice period/ availability", "notice period", "availability"],
    "linkedin": ["share your linkedin profile", "linkedin", "linkedin profile"],
    "resume": ["resume link", "resume", "cv link"],
    "answer": [
        "tell us about the product or feature you built that created the greatest impact.",
        "what is the most meaningful thing you've built?",
    ],
    "timestamp": ["timestamp", "submitted at"],
    "location": ["current location", "location", "current city"],
    "education": ["education", "qualifications"],
    "github": ["github", "github profile"],
    "summary": ["professional summary", "summary"],
}


def authorized(user):
    return can_import_candidates(user)


def require_importer(user):
    if not authorized(user) or recovery_quarantined():
        raise PermissionDenied


def normalize(value):
    return " ".join(value.strip().casefold().split())


def inferred_mapping(headers):
    return {
        key: str(next((i for i, h in enumerate(headers) if normalize(h) in aliases), ""))
        for key, aliases in ALIASES.items()
    }


class LinkForm(forms.Form):
    sheet_url = forms.URLField(
        label="Google Sheet link",
        max_length=1000,
        assume_scheme="https",
        widget=forms.URLInput(attrs={"placeholder": "https://docs.google.com/spreadsheets/d/…"}),
    )


class MappingForm(forms.Form):
    def __init__(self, headers, *args, **kwargs):
        super().__init__(*args, **kwargs)
        choices = [("", "Do not map")] + [
            (str(i), f"{i + 1}. {h or '(blank header)'}") for i, h in enumerate(headers)
        ]
        for key, label in FIELDS.items():
            self.fields[key] = forms.ChoiceField(
                label=label, choices=choices, required=key in {"name", "email"}
            )

    def clean(self):
        data = super().clean()
        indexes = [value for value in data.values() if value != ""]
        if len(indexes) != len(set(indexes)):
            raise forms.ValidationError("Map each source column to only one candidate field.")
        return data


def value(row, field, *, link=False):
    index = row.batch.mapping.get(field, "")
    if index == "":
        return ""
    position = int(index)
    if link and str(position) in row.links:
        return row.links[str(position)].strip()
    return row.values[position].strip() if position < len(row.values) else ""


def duplicate(email):
    return (
        User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)).exists()
        or CandidateProfile.objects.filter(email__iexact=email).exists()
    )


def row_problem(row, seen=None, existing=None):
    name, email = value(row, "name"), value(row, "email").casefold()
    if not name or len(name) > 180:
        return "invalid", "Full name is required and must be at most 180 characters."
    try:
        validate_email(email)
        if len(email) > 150:  # The platform's login username limit.
            raise ValidationError("Email too long")
    except ValidationError:
        return "invalid", "A valid email of at most 150 characters is required."
    is_duplicate = email in existing if existing is not None else duplicate(email)
    if is_duplicate:
        return "duplicate", "Existing account/profile — will be skipped, never overwritten."
    if seen is not None:
        if email in seen:
            return "duplicate", "Repeated email in this batch — only the first row can import."
        seen.add(email)
    for field, limit in [("phone", 40), ("company", 180), ("role", 240)]:
        if len(value(row, field)) > limit:
            return (
                "invalid",
                f"{FIELDS[field]} is too long. Correct it in the sheet and preview again.",
            )
    if row.batch.source == "files":
        if not row.uploaded_file or not row.file_sha256:
            return "invalid", "Upload a resume file before importing this candidate."
        return "ready", "Resume scanned. Check the details and email before confirming."
    resume_url = value(row, "resume", link=True)
    if not resume_url:
        return "invalid", "A Drive resume link is required; no incomplete profile will be created."
    try:
        drive_reference(resume_url)
    except ImportProblem as error:
        return "invalid", str(error)
    return "ready", "Ready for resume access and security checks during import."


def create_snapshot(user, url, reader):
    from .candidate_import_google import sheet_reference

    spreadsheet_id, gid = sheet_reference(url)
    title, snapshot = reader.snapshot(spreadsheet_id, gid)
    headers = list(snapshot[0][0])
    while headers and not headers[-1].strip():
        headers.pop()
    if any(any(values[len(headers) :]) for values, _ in snapshot[1:]):
        raise ImportProblem("Every populated column needs a header in the first row.")
    if (
        not headers
        or any(not h.strip() for h in headers)
        or len(headers) != len(set(normalize(h) for h in headers))
    ):
        raise ImportProblem("Give every source column a unique, nonblank header before importing.")
    with transaction.atomic():
        batch = CandidateImportBatch.objects.create(
            actor=user,
            spreadsheet_id=spreadsheet_id,
            sheet_id=gid,
            sheet_title=title,
            headers=headers,
            mapping=inferred_mapping(headers),
        )
        CandidateImportRow.objects.bulk_create(
            [
                CandidateImportRow(
                    batch=batch,
                    row_number=i,
                    values=(values + [""] * len(headers))[: len(headers)],
                    links=links,
                )
                for i, (values, links) in enumerate(snapshot[1:], 2)
                if any(values)
            ]
        )
    return batch


def decimal_value(raw, maximum):
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:LPA|lakhs?)?\s*", raw, re.I)
    if not match:
        return None
    try:
        number = Decimal(match[1])
        return number if number <= maximum and number.as_tuple().exponent >= -2 else None
    except InvalidOperation:
        return None


def profile_fields(row):
    """Map unambiguous values only. Every original cell remains in the import receipt."""
    result = {
        "full_name": value(row, "name"),
        "email": value(row, "email").casefold(),
        "phone": value(row, "phone"),
        "current_company": value(row, "company"),
        "headline": value(row, "role"),
        "meaningful_work": value(row, "answer"),
        "visibility": "",
        "profile_status": "submitted",
        "location": value(row, "location")[:120],
        "summary": value(row, "summary"),
        "education": [
            part.strip() for part in value(row, "education").splitlines() if part.strip()
        ],
    }
    for source, field in [
        ("current_ctc", "current_salary_lpa"),
        ("expected_ctc", "expected_salary_lpa"),
    ]:
        result[field] = decimal_value(value(row, source), Decimal("99999.99"))
    experience = decimal_value(value(row, "experience"), Decimal("99.9"))
    if experience is not None and experience.as_tuple().exponent >= -1:
        result.update(
            total_experience=experience,
            experience_provenance="resume_import"
            if row.batch.source == "files"
            else "sheet_import",
        )
    skills = value(row, "skills")
    result["skills"] = [part.strip() for part in re.split(r"[,;·\n]", skills) if part.strip()]
    linkedin = value(row, "linkedin", link=True)
    from urllib.parse import urlsplit

    parsed = urlsplit(linkedin)
    if (
        parsed.scheme == "https"
        and parsed.netloc in {"linkedin.com", "www.linkedin.com"}
        and len(linkedin) <= 200
    ):
        result["linkedin_url"] = linkedin
    github = value(row, "github", link=True)
    parsed_github = urlsplit(github)
    if (
        parsed_github.scheme == "https"
        and parsed_github.netloc in {"github.com", "www.github.com"}
        and len(github) <= 200
    ):
        result["github_url"] = github
    notice = value(row, "notice")
    if normalize(notice) in {"immediate", "immediately", "immediate joiner"}:
        result["notice_period_days"] = 0
    elif re.fullmatch(r"\d{1,3}\s*days?", notice, re.I):
        result["notice_period_days"] = int(re.search(r"\d+", notice)[0])
    return result


def import_one(user, batch_id, reader_factory=GoogleReader):
    """Claim, download/scan, then atomically persist; storage cleanup journal stays durable."""
    from datetime import timedelta

    require_importer(user)
    with transaction.atomic():
        batch = CandidateImportBatch.objects.select_for_update().get(pk=batch_id, actor=user)
        if not batch.confirmed_at:
            raise ImportProblem("Preview and confirm this import first.")
        # A crashed request can be resumed after its bounded network/scan work has expired.
        batch.rows.filter(
            state="processing", started_at__lt=timezone.now() - timedelta(minutes=10)
        ).update(
            state="pending",
            started_at=None,
        )
        if batch.rows.filter(state="processing").exists():
            raise ImportProblem("Another request is importing a candidate. Wait and refresh.")
        row = batch.rows.filter(state="pending").order_by("row_number").first()
        if row is None:
            return None
        row.batch = batch
        row.state, row.started_at = "processing", timezone.now()
        row.save(update_fields=["state", "started_at"])
    stored = None
    keep_file = False
    try:
        state, detail = row_problem(row)
        row.email = value(row, "email").casefold()
        if state != "ready":
            row.state, row.detail = "skipped", detail
        else:
            try:
                if batch.source == "files":
                    from .candidate_import_uploads import staged_resume

                    uploaded = staged_resume(row)
                else:
                    uploaded = reader_factory().resume(value(row, "resume", link=True))
                scan_enquiry_upload(uploaded)
                # Apply the same resume-only screening to direct uploads and Drive files.
                from .candidate_import_uploads import local_details

                local_details(uploaded)
            except Exception as error:
                row.state = "failed"
                row.detail = (
                    str(error)
                    if isinstance(error, ImportProblem)
                    else "Resume security scan failed. Check the file or scanner, then retry."
                )
            else:
                # Outside the account transaction: the durable cleanup receipt survives a crash.
                stored = store_private_upload(uploaded, "candidate-imports", uploaded.name)
                with transaction.atomic():
                    User.objects.select_for_update().get(pk=user.pk)
                    require_importer(user)
                    locked = CandidateImportRow.objects.select_for_update().get(pk=row.pk)
                    if locked.state != "processing" or locked.started_at != row.started_at:
                        raise ImportProblem(
                            "This import was resumed elsewhere. Refresh the results."
                        )
                    # Serialize the final duplicate check across batches/administrators.
                    if connection.vendor == "postgresql":
                        with connection.cursor() as cursor:
                            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [0x454E54494D50])
                    if duplicate(row.email):
                        row.state = "skipped"
                        row.detail = "Email now exists — existing profile kept."
                    else:
                        try:
                            with transaction.atomic():
                                # No password, verification, website consent or welcome email.
                                account = User.objects.create_user(
                                    username=row.email,
                                    email=row.email,
                                    password=None,
                                )
                                UserRole.objects.create(user=account, role=UserRole.Role.CANDIDATE)
                                profile = CandidateProfile.objects.create(
                                    user=account,
                                    **profile_fields(row),
                                )
                                uploaded.seek(0)
                                digest = hashlib.sha256(uploaded.read()).hexdigest()
                                Resume.objects.create(
                                    candidate=profile,
                                    file=stored,
                                    original_name=uploaded.name,
                                    file_sha256=digest,
                                    scan_status="clean",
                                    processing_status="completed",
                                    extracted_data={
                                        "_source": "bulk_resume_import"
                                        if batch.source == "files"
                                        else "sheet_import",
                                        "_not_ai_processed": True,
                                    },
                                )
                        except IntegrityError:
                            if not duplicate(row.email):
                                raise
                            row.state = "skipped"
                            row.detail = "Email registered concurrently — existing account kept."
                        else:
                            row.candidate = profile
                            row.state, row.detail = (
                                "imported",
                                "Imported with scanned resume; no email sent.",
                            )
                    if row.state == "imported" and row.uploaded_file:
                        from .storage_cleanup import schedule_cleanup

                        preview_key = row.uploaded_file.name
                        row.uploaded_file = ""

                        def finish_preview():
                            try:
                                schedule_cleanup(preview_key)
                            except Exception:
                                # The staging cleanup receipt already survives independently.
                                pass

                        transaction.on_commit(finish_preview)
                    row.completed_at = timezone.now()
                    row.save(
                        update_fields=[
                            "email",
                            "state",
                            "detail",
                            "candidate",
                            "completed_at",
                            "uploaded_file",
                        ]
                    )
                keep_file = row.state == "imported"
                return row
        with transaction.atomic():
            locked = CandidateImportRow.objects.select_for_update().get(pk=row.pk)
            if locked.state != "processing" or locked.started_at != row.started_at:
                raise ImportProblem("This import was resumed elsewhere. Refresh the results.")
            row.completed_at = timezone.now()
            row.save(update_fields=["email", "state", "detail", "completed_at"])
        return row
    except Exception:
        CandidateImportRow.objects.filter(
            pk=row.pk, state="processing", started_at=row.started_at
        ).update(
            state="failed",
            detail="Import interrupted. Review and retry this row.",
            completed_at=timezone.now(),
        )
        raise
    finally:
        if stored and not keep_file:
            # The storage cleanup journal remains available if deletion itself fails.
            try:
                default_storage.delete(stored)
            except Exception:
                pass


def context(request, **kwargs):
    return {
        **admin.site.each_context(request),
        "title": "Import candidates",
        "connection_email": connection_email(),
        **kwargs,
    }


@never_cache
@require_http_methods(["GET", "POST"])
def start(request):
    require_importer(request.user)
    form = LinkForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            # Validate URLs before opening a Google connection.
            from .candidate_import_google import sheet_reference

            sheet_reference(form.cleaned_data["sheet_url"])
            batch = create_snapshot(request.user, form.cleaned_data["sheet_url"], GoogleReader())
            return redirect("admin:enter_candidate_import_batch", batch_id=batch.pk)
        except ImportProblem as error:
            form.add_error(None, str(error))
    batches = CandidateImportBatch.objects.filter(actor=request.user).order_by("-created_at")[:20]
    return TemplateResponse(
        request, "admin/enter/candidate_import.html", context(request, form=form, batches=batches)
    )


@never_cache
@require_http_methods(["GET", "POST"])
def batch_view(request, batch_id):
    require_importer(request.user)
    batch = get_object_or_404(CandidateImportBatch, pk=batch_id, actor=request.user)
    form = MappingForm(batch.headers, request.POST or None, initial=batch.mapping)
    if request.method == "POST":
        if batch.confirmed_at:
            raise PermissionDenied
        if form.is_valid():
            with transaction.atomic():
                batch = CandidateImportBatch.objects.select_for_update().get(pk=batch.pk)
                if batch.confirmed_at:
                    raise PermissionDenied
                unchanged_mapping = all(
                    text == batch.mapping.get(key, "") for key, text in form.cleaned_data.items()
                )
                batch.mapping = form.cleaned_data
                if (
                    request.POST.get("intent") == "confirm"
                    and request.POST.get("reviewed") == "yes"
                    and unchanged_mapping
                ):
                    batch.confirmed_at = timezone.now()
                batch.save(update_fields=["mapping", "confirmed_at"])
            return redirect("admin:enter_candidate_import_batch", batch_id=batch.pk)
    from django.core.paginator import Paginator

    all_rows = list(batch.rows.order_by("row_number"))
    seen = set()
    counts = {"ready": 0, "invalid": 0, "duplicate": 0}
    emails = {value(row, "email").casefold() for row in all_rows}
    existing = set()
    # Bounded queries avoid two database lookups per preview row.
    for offset in range(0, len(emails), 500):
        chunk = sorted(emails)[offset : offset + 500]
        from django.db.models.functions import Lower

        existing.update(
            User.objects.annotate(normalized=Lower("email"))
            .filter(normalized__in=chunk)
            .values_list("normalized", flat=True)
        )
        existing.update(
            User.objects.annotate(normalized=Lower("username"))
            .filter(normalized__in=chunk)
            .values_list("normalized", flat=True)
        )
        existing.update(
            CandidateProfile.objects.annotate(normalized=Lower("email"))
            .filter(normalized__in=chunk)
            .values_list("normalized", flat=True)
        )
    for row in all_rows:
        row.batch = batch
        row.preview_name = value(row, "name")
        row.preview_email = value(row, "email")
        row.preview_state, row.preview_detail = row_problem(row, seen, existing)
        counts[row.preview_state] += 1
        row.original_answers = list(zip(batch.headers, row.values, strict=False))
    page = Paginator(all_rows, 50).get_page(request.GET.get("page"))
    return TemplateResponse(
        request,
        "admin/enter/candidate_import.html",
        context(
            request,
            batch=batch,
            form=form,
            page=page,
            counts=counts,
            pending=sum(r.state in {"pending", "processing"} for r in all_rows),
            imported=sum(r.state == "imported" for r in all_rows),
            failed=sum(r.state == "failed" for r in all_rows),
        ),
    )


@never_cache
@require_http_methods(["POST"])
@transaction.non_atomic_requests
def step(request, batch_id):
    require_importer(request.user)
    get_object_or_404(CandidateImportBatch, pk=batch_id, actor=request.user)
    try:
        row = import_one(request.user, batch_id)
    except ImportProblem as error:
        return JsonResponse({"error": str(error)}, status=400)
    return JsonResponse(
        {
            "done": row is None,
            "row": row.row_number if row else None,
            "state": row.state if row else "complete",
            "detail": row.detail if row else "Import complete.",
        }
    )


@never_cache
@require_http_methods(["POST"])
def retry(request, batch_id):
    require_importer(request.user)
    with transaction.atomic():
        batch = get_object_or_404(
            CandidateImportBatch.objects.select_for_update(), pk=batch_id, actor=request.user
        )
        if not batch.confirmed_at:
            raise PermissionDenied
        batch.rows.filter(state="failed").update(state="pending", detail="", completed_at=None)
    return redirect("admin:enter_candidate_import_batch", batch_id=batch.pk)


def install_candidate_import(site):
    from types import MethodType

    previous = site.get_urls
    from . import candidate_import_uploads as uploads

    def get_urls(self):
        return [
            path(
                "candidate-import/uploads/",
                self.admin_view(uploads.create),
                name="enter_candidate_import_upload_create",
            ),
            path(
                "candidate-import/<uuid:batch_id>/upload/",
                self.admin_view(uploads.upload),
                name="enter_candidate_import_upload",
            ),
            path(
                "candidate-import/<uuid:batch_id>/files/<int:row_id>/edit/",
                self.admin_view(uploads.edit),
                name="enter_candidate_import_upload_edit",
            ),
            path(
                "candidate-import/<uuid:batch_id>/files/<int:row_id>/resume/",
                self.admin_view(uploads.preview_file),
                name="enter_candidate_import_upload_resume",
            ),
            path("candidate-import/", self.admin_view(start), name="enter_candidate_import"),
            path(
                "candidate-import/<uuid:batch_id>/",
                self.admin_view(batch_view),
                name="enter_candidate_import_batch",
            ),
            path(
                "candidate-import/<uuid:batch_id>/step/",
                self.admin_view(step),
                name="enter_candidate_import_step",
            ),
            path(
                "candidate-import/<uuid:batch_id>/retry/",
                self.admin_view(retry),
                name="enter_candidate_import_retry",
            ),
        ] + previous()

    site.get_urls = MethodType(get_urls, site)


def original_submission(obj):
    row = obj.sheet_imports.select_related("batch").filter(state="imported").first()
    if not row:
        return "No import record."
    pairs = zip(row.batch.headers, row.values, strict=False)
    return format_html(
        "<p>Imported from {} · source row {}. Original answers below; "
        "this is not a website application or consent record.</p><dl>{}</dl>",
        row.batch.sheet_title,
        row.row_number,
        format_html_join("", "<dt>{}</dt><dd>{}</dd>", pairs),
    )
