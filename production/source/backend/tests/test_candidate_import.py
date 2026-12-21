import copy
import io
from functools import lru_cache
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from talent import candidate_import as importer
from talent.candidate_import_google import (
    GoogleReader,
    ImportProblem,
    drive_reference,
    sheet_reference,
)
from talent.models import (
    CandidateImportBatch,
    CandidateImportRow,
    CandidateProfile,
    CareerApplication,
    OpportunityApplication,
    Resume,
    ResumeProcessingJob,
)

pytestmark = pytest.mark.django_db
URL = "https://docs.google.com/spreadsheets/d/1234567890abcdefgh/edit?gid=524011698"
RESUME = "https://drive.google.com/file/d/abcdefgh1234567890/view"
HEADERS = [
    "Timestamp",
    "Your Name",
    "Your are a...",
    "Email",
    "Contact Details",
    "Current Company ",
    "Years of Experience",
    "Current CTC",
    "Expected CTC",
    "Event availability",
    "Primary tech stack in your most recent role?",
    "Notice Period/ Availability",
    "Share your linkedin profile",
    "Resume link",
    "Tell us about the product or feature you built that created the greatest impact.",
]
VALUES = [
    "7/3/2025 10:30:00",
    "Sample Candidate",
    "Engineer",
    "new@example.com",
    "+919999999999",
    "Example",
    "7.5",
    "30 LPA",
    "40",
    "Maybe — full original answer",
    "Python, SQL",
    "30 days",
    "https://www.linkedin.com/in/example",
    "Resume.pdf",
    "I built <script>safe</script>",
]


@pytest.fixture(autouse=True)
def plain_test_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def owner():
    return User.objects.create_superuser("owner", "owner@example.com", "local-test-password")


@lru_cache(maxsize=1)
def synthetic_resume_bytes():
    from reportlab.pdfgen import canvas

    stream = io.BytesIO()
    document = canvas.Canvas(stream)
    for i, line in enumerate(["Sample Candidate", "new@example.com", "Skills: Python, SQL"]):
        document.drawString(50, 800 - i * 25, line)
    document.save()
    return stream.getvalue()


class Reader:
    def snapshot(self, spreadsheet_id, gid):
        return "Hiring Drive", [(HEADERS, {}), (VALUES, {"13": RESUME})]

    def resume(self, url):
        return SimpleUploadedFile("candidate.pdf", synthetic_resume_bytes(), "application/pdf")


def batch(owner, values=None):
    result = importer.create_snapshot(owner, URL, Reader())
    if values:
        result.rows.update(values=values)
    result.confirmed_at = timezone.now()
    result.save()
    return result


def run(owner, target):
    with (
        patch.object(importer, "scan_enquiry_upload"),
        patch.object(importer, "store_private_upload", return_value="private/import/test.pdf"),
        patch("django.core.mail.message.EmailMessage.send", side_effect=AssertionError("No mail")),
    ):
        return importer.import_one(owner, target.pk, Reader)


def test_preview_has_no_account_profile_resume_application_or_mail_writes(owner):
    with patch("django.core.mail.message.EmailMessage.send", side_effect=AssertionError("No mail")):
        target = importer.create_snapshot(owner, URL, Reader())
    assert User.objects.count() == 1
    assert CandidateProfile.objects.count() == Resume.objects.count() == 0
    assert OpportunityApplication.objects.count() == CareerApplication.objects.count() == 0
    assert target.mapping["email"] == "3"
    assert target.rows.get().values == VALUES
    assert target.rows.get().links == {"13": RESUME}


def test_import_preserves_originals_no_ai_verification_consent_application_or_mail(owner):
    target = batch(owner)
    row = run(owner, target)
    assert row.state == "imported"
    profile = row.candidate
    assert profile.full_name == "Sample Candidate"
    assert str(profile.current_salary_lpa) == "30"
    assert profile.total_experience == 7.5
    assert profile.notice_period_days == 30
    assert profile.skills == ["Python", "SQL"]
    assert not profile.email_verified_at and not profile.submission_consent_at
    assert not profile.submitted_at and profile.visibility == ""
    assert profile.user.has_usable_password() is False
    assert profile.user.is_staff is False
    resume = profile.resumes.get()
    assert resume.scan_status == "clean" and resume.processing_status == "completed"
    assert resume.ai_processing_consent_at is None
    assert not ResumeProcessingJob.objects.exists()
    assert row.values == VALUES
    assert OpportunityApplication.objects.count() == CareerApplication.objects.count() == 0
    assert run(owner, target) is None
    assert CandidateProfile.objects.count() == Resume.objects.count() == 1


def test_case_insensitive_duplicates_skip_without_touching_profile_or_resume(owner):
    existing_user = User.objects.create_user("EXISTING@EXAMPLE.COM", "EXISTING@EXAMPLE.COM")
    profile = CandidateProfile.objects.create(
        user=existing_user,
        email="NEW@EXAMPLE.COM",
        full_name="Keep this",
        meaningful_work="Keep answer",
    )
    before = copy.deepcopy(CandidateProfile.objects.values().get(pk=profile.pk))
    target = batch(owner)
    row = run(owner, target)
    assert row.state == "skipped"
    assert CandidateProfile.objects.values().get(pk=profile.pk) == before
    assert Resume.objects.count() == 0
    assert importer.duplicate("existing@example.com")


def test_same_email_in_batch_imports_only_first(owner):
    target = batch(owner)
    original = target.rows.get()
    CandidateImportRow.objects.create(
        batch=target, row_number=3, values=original.values, links=original.links
    )
    assert run(owner, target).state == "imported"
    assert run(owner, target).state == "skipped"
    assert CandidateProfile.objects.count() == 1


@pytest.mark.parametrize(
    "failure", [ImportProblem("Restricted file"), RuntimeError("scanner down")]
)
def test_failed_resume_never_creates_profile(owner, failure):
    target = batch(owner)
    with patch.object(Reader, "resume", side_effect=failure):
        row = run(owner, target)
    assert row.state == "failed"
    assert User.objects.count() == 1
    assert CandidateProfile.objects.count() == Resume.objects.count() == 0
    assert "scanner down" not in row.detail


def test_scan_failure_prevents_storage_and_profile(owner):
    target = batch(owner)
    with (
        patch.object(importer, "scan_enquiry_upload", side_effect=ValueError("infected")),
        patch.object(importer, "store_private_upload") as store,
    ):
        assert importer.import_one(owner, target.pk, Reader).state == "failed"
    store.assert_not_called()
    assert not CandidateProfile.objects.exists()


def test_requires_confirmation_owner_and_privileged_active_account(owner):
    target = importer.create_snapshot(owner, URL, Reader())
    with pytest.raises(ImportProblem, match="confirm"):
        run(owner, target)
    member = User.objects.create_user("member", is_staff=True)
    from django.core.exceptions import PermissionDenied

    with pytest.raises(PermissionDenied):
        run(member, target)
    other = User.objects.create_superuser("other", "other@example.com", "test")
    with pytest.raises(CandidateImportBatch.DoesNotExist):
        run(other, target)
    owner.is_active = False
    with pytest.raises(PermissionDenied):
        run(owner, target)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/sheet",
        "https://docs.google.com.evil.test/spreadsheets/d/1234567890",
        "https://docs.google.com@evil.test/spreadsheets/d/1234567890",
    ],
)
def test_sheet_urls_cannot_choose_request_destination(url):
    with pytest.raises(ImportProblem):
        sheet_reference(url)


def test_sheet_gid_and_drive_ids():
    assert sheet_reference(URL)[1] == 524011698
    assert sheet_reference(URL.split("?")[0] + "#gid=24")[1] == 24
    assert drive_reference(RESUME) == "abcdefgh1234567890"
    assert (
        drive_reference("https://drive.google.com/open?id=abcdefgh1234567890")
        == "abcdefgh1234567890"
    )
    with pytest.raises(ImportProblem):
        drive_reference("https://drive.google.com/drive/folders/abcdefgh1234567890")


def test_google_download_checks_mime_capability_size_signature_and_no_redirects(settings):
    reader = GoogleReader.__new__(GoogleReader)
    meta = {
        "name": "resume.pdf",
        "mimeType": "application/pdf",
        "size": 10,
        "capabilities": {"canDownload": True},
    }
    with patch.object(reader, "get", side_effect=[meta, b"%PDF-test"]):
        assert reader.resume(RESUME).name == "resume.pdf"
    for change in [
        {"mimeType": "text/html"},
        {"size": settings.RESUME_MAX_BYTES + 1},
        {"capabilities": {"canDownload": False}},
        {"trashed": True},
    ]:
        with (
            patch.object(reader, "get", return_value={**meta, **change}),
            pytest.raises(ImportProblem),
        ):
            reader.resume(RESUME)
    with (
        patch.object(reader, "get", side_effect=[meta, b"<html>login"]),
        pytest.raises(ImportProblem),
    ):
        reader.resume(RESUME)


def test_snapshot_preserves_rich_resume_link_and_rejects_truncation():
    reader = GoogleReader.__new__(GoogleReader)
    metadata = {"sheets": [{"properties": {"sheetId": 12, "title": "Hiring ' Drive"}}]}
    data = {
        "sheets": [
            {
                "data": [
                    {
                        "rowData": [
                            {"values": [{"formattedValue": "Resume link"}]},
                            {"values": [{"formattedValue": "My CV", "hyperlink": RESUME}]},
                        ]
                    }
                ]
            }
        ]
    }
    with patch.object(reader, "get", side_effect=[metadata, data]) as get:
        title, rows = reader.snapshot("1234567890", 12)
    assert title == "Hiring ' Drive"
    assert rows[1] == (["My CV"], {"0": RESUME})
    assert get.call_args.kwargs["params"]["ranges"].startswith("'Hiring '' Drive'!")


def test_raw_answer_is_escaped_and_mapping_does_not_guess_ranges(owner):
    target = batch(owner)
    row = run(owner, target)
    html = str(importer.original_submission(row.candidate))
    assert "&lt;script&gt;" in html and "<script>" not in html
    assert "Maybe — full original answer" in html
    assert importer.decimal_value("30–40 LPA", 99999) is None
    assert importer.decimal_value("30,00,000", 99999) is None


def test_admin_preview_confirm_step_and_retry_are_csrf_guarded(client, owner):
    client.force_login(owner)
    with patch.object(importer, "GoogleReader", Reader):
        response = client.post(reverse("admin:enter_candidate_import"), {"sheet_url": URL})
    assert response.status_code == 302
    target = CandidateImportBatch.objects.get()
    url = reverse("admin:enter_candidate_import_batch", args=[target.pk])
    response = client.get(url)
    assert response.status_code == 200
    assert b"Review your import" in response.content and b"View answers" in response.content
    assert b"&lt;script&gt;safe&lt;/script&gt;" in response.content
    response = client.post(url, {**target.mapping, "intent": "confirm", "reviewed": "yes"})
    assert response.status_code == 302
    target.refresh_from_db()
    assert target.confirmed_at
    with patch.object(importer, "GoogleReader", Reader):
        # import_one has a bound default factory, so patch its provider method for this HTTP test.
        with (
            patch.object(GoogleReader, "__init__", return_value=None),
            patch.object(GoogleReader, "resume", Reader().resume),
            patch.object(importer, "scan_enquiry_upload"),
            patch.object(importer, "store_private_upload", return_value="private/test.pdf"),
        ):
            response = client.post(reverse("admin:enter_candidate_import_step", args=[target.pk]))
    assert response.status_code == 200 and response.json()["state"] == "imported"
    from django.test import Client

    strict = Client(enforce_csrf_checks=True)
    strict.force_login(owner)
    assert strict.post(url, target.mapping).status_code == 403
    assert (
        strict.post(reverse("admin:enter_candidate_import_step", args=[target.pk])).status_code
        == 403
    )
    assert (
        strict.post(reverse("admin:enter_candidate_import_retry", args=[target.pk])).status_code
        == 403
    )


def test_permission_and_recovery_blocks(client, owner):
    assert client.get(reverse("admin:enter_candidate_import")).status_code == 302
    client.force_login(owner)
    with patch.object(importer, "recovery_quarantined", return_value=True):
        assert client.get(reverse("admin:enter_candidate_import")).status_code == 403


def test_changed_mapping_cannot_skip_preview_confirmation(client, owner):
    client.force_login(owner)
    target = importer.create_snapshot(owner, URL, Reader())
    url = reverse("admin:enter_candidate_import_batch", args=[target.pk])
    mapping = {**target.mapping, "phone": ""}
    client.post(url, {**mapping, "intent": "confirm", "reviewed": "yes"})
    target.refresh_from_db()
    assert target.mapping == mapping and not target.confirmed_at


def test_failed_rows_retry_without_touching_imported_rows(client, owner):
    client.force_login(owner)
    target = batch(owner)
    target.rows.update(state="failed")
    client.post(reverse("admin:enter_candidate_import_retry", args=[target.pk]))
    assert target.rows.get().state == "pending"
    row = run(owner, target)
    client.post(reverse("admin:enter_candidate_import_retry", args=[target.pk]))
    row.refresh_from_db()
    assert row.state == "imported"


def test_interrupted_row_lease_can_resume_and_active_lease_cannot(owner):
    from datetime import timedelta

    target = batch(owner)
    target.rows.update(state="processing", started_at=timezone.now())
    with pytest.raises(ImportProblem, match="Another request"):
        run(owner, target)
    target.rows.update(started_at=timezone.now() - timedelta(minutes=11))
    assert run(owner, target).state == "imported"


def test_storage_is_cleaned_and_account_rolled_back_on_database_failure(owner):
    target = batch(owner)
    with (
        patch.object(importer, "scan_enquiry_upload"),
        patch.object(importer, "store_private_upload", return_value="private/failed.pdf"),
        patch.object(Resume.objects, "create", side_effect=RuntimeError("database interrupted")),
        patch.object(importer.default_storage, "delete") as delete,
    ):
        with pytest.raises(RuntimeError):
            importer.import_one(owner, target.pk, Reader)
    delete.assert_called_once_with("private/failed.pdf")
    assert not CandidateProfile.objects.exists()
    assert User.objects.count() == 1
    assert target.rows.get().state == "failed"


def test_fresh_duplicate_after_preview_is_skipped(owner):
    target = batch(owner)
    User.objects.create_user("new@example.com", email="new@example.com")
    assert run(owner, target).state == "skipped"
    assert not CandidateProfile.objects.exists()


def test_empty_mapping_does_not_import_and_foreign_batch_is_not_readable(client, owner):
    target = batch(owner)
    target.mapping = {key: "" for key in target.mapping}
    target.save()
    assert run(owner, target).state == "skipped"
    other = User.objects.create_superuser("foreign", "foreign@example.com", "test")
    client.force_login(other)
    assert (
        client.get(reverse("admin:enter_candidate_import_batch", args=[target.pk])).status_code
        == 404
    )


def test_google_http_limits_and_redirects_do_not_leak_error_body():
    import httpx

    reader = GoogleReader.__new__(GoogleReader)
    reader.credentials = type("Credentials", (), {"token": "synthetic-token"})()
    request = httpx.Request("GET", "https://www.googleapis.com/drive/v3/files/synthetic")
    for response in [
        httpx.Response(302, headers={"Location": "http://127.0.0.1/private"}, request=request),
        httpx.Response(403, content=b"private upstream error", request=request),
    ]:
        with patch("httpx.stream") as stream:
            stream.return_value.__enter__.return_value = response
            with pytest.raises(ImportProblem) as error:
                reader.get(str(request.url))
            assert "private upstream" not in str(error.value)
            assert stream.call_args.kwargs["follow_redirects"] is False
    response = httpx.Response(200, content=b"x" * 11, request=request)
    with patch("httpx.stream") as stream:
        stream.return_value.__enter__.return_value = response
        with pytest.raises(ImportProblem, match="large"):
            reader.get(str(request.url), limit=10)


@pytest.mark.django_db(transaction=True)
def test_concurrent_batches_import_same_email_once(owner):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from django.db import close_old_connections, connection

    if connection.vendor != "postgresql":
        pytest.skip("PostgreSQL advisory-lock contract")
    first, second = batch(owner), batch(owner)
    barrier = threading.Barrier(2)

    class ConcurrentReader(Reader):
        def resume(self, url):
            barrier.wait(timeout=10)
            return super().resume(url)

    def execute(pk):
        close_old_connections()
        try:
            return importer.import_one(owner, pk, ConcurrentReader).state
        finally:
            close_old_connections()

    with (
        patch.object(importer, "scan_enquiry_upload"),
        patch.object(
            importer,
            "store_private_upload",
            side_effect=lambda *a: f"private/{threading.get_ident()}.pdf",
        ),
        patch.object(importer.default_storage, "delete"),
        ThreadPoolExecutor(max_workers=2) as executor,
    ):
        futures = [executor.submit(execute, target.pk) for target in (first, second)]
        assert sorted(f.result(timeout=20) for f in futures) == ["imported", "skipped"]
    assert CandidateProfile.objects.count() == Resume.objects.count() == 1


def test_existing_applications_and_candidate_deletion_contract(owner):
    from datetime import timedelta

    from talent.management.commands.enforce_ancillary_retention import candidates

    old_user = User.objects.create_user("existing", email="existing@example.com")
    old_profile = CandidateProfile.objects.create(user=old_user, full_name="Keep original")
    CareerApplication.objects.create(
        name="Keep career",
        email="career@example.com",
        motivation="Original answer",
        resume="private/original.pdf",
    )
    OpportunityApplication.objects.create(
        candidate=old_profile, opportunity_id="original-job", note="Original application"
    )
    before = {
        model.__name__: list(model.objects.values())
        for model in [CareerApplication, OpportunityApplication, CandidateProfile]
    }
    target = batch(owner)
    row = run(owner, target)
    for model in [CareerApplication, OpportunityApplication]:
        assert list(model.objects.values()) == before[model.__name__]
    assert CandidateProfile.objects.values().get(pk=old_profile.pk) == before["CandidateProfile"][0]
    # An imported profile is not a pending, unverified website signup.
    User.objects.filter(pk=row.candidate.user_id).update(
        date_joined=timezone.now() - timedelta(days=31)
    )
    assert row.candidate.user_id not in candidates(timezone.now())[0]
    row.candidate.delete()
    assert not CandidateImportRow.objects.filter(pk=row.pk).exists()


def test_imported_resume_uses_existing_private_admin_download(client, owner):
    target = batch(owner)
    with patch.object(importer, "scan_enquiry_upload"):
        row = importer.import_one(owner, target.pk, Reader)
    client.force_login(owner)
    resume = row.candidate.resumes.get()
    response = client.get(reverse("admin:talent_resume_private", args=[resume.pk]))
    assert response.status_code == 200
    assert b"".join(response.streaming_content) == synthetic_resume_bytes()
    anonymous = type(client)()
    assert (
        anonymous.get(reverse("admin:talent_resume_private", args=[resume.pk])).status_code == 302
    )


def test_old_batch_mapping_remains_confirmable_after_optional_fields_added(client, owner):
    client.force_login(owner)
    target = importer.create_snapshot(owner, URL, Reader())
    for key in ("location", "education", "github", "summary"):
        target.mapping.pop(key, None)
    target.save()
    response = client.post(
        reverse("admin:enter_candidate_import_batch", args=[target.pk]),
        {**target.mapping, "intent": "confirm", "reviewed": "yes"},
    )
    assert response.status_code == 302
    target.refresh_from_db()
    assert target.confirmed_at
