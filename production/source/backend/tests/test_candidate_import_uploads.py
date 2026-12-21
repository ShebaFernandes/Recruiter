import io
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from talent import candidate_import as importer
from talent import candidate_import_uploads as uploads
from talent.candidate_import_google import ImportProblem
from talent.models import (
    CandidateImportBatch,
    CandidateProfile,
    CareerApplication,
    FileCleanupJob,
    OpportunityApplication,
    Resume,
)

from tests.test_candidate_import import owner as owner
from tests.test_candidate_import import plain_test_storage as plain_test_storage
from tests.test_staff_team import client_for
from tests.test_staff_team import team as team

pytestmark = pytest.mark.django_db


@pytest.fixture
def pdf():
    from reportlab.pdfgen import canvas

    stream = io.BytesIO()
    drawing = canvas.Canvas(stream)
    for i, line in enumerate(
        [
            "Sample Candidate",
            "bulk@example.com",
            "Phone: 9876543210",
            "Company: Sample Company",
            "Role: Backend Engineer",
            "Skills: Python, SQL",
            "5 years of experience",
        ]
    ):
        drawing.drawString(50, 800 - i * 25, line)
    drawing.save()
    return SimpleUploadedFile("sample.pdf", stream.getvalue(), "application/pdf")


@pytest.fixture
def docx():
    from docx import Document

    document = Document()
    document.add_paragraph("Document Candidate")
    document.add_paragraph("docx@example.com")
    document.add_paragraph("Skills: Python")
    stream = io.BytesIO()
    document.save(stream)
    return SimpleUploadedFile("sample.docx", stream.getvalue())


def create_batch(client):
    response = client.post(reverse("admin:enter_candidate_import_upload_create"))
    assert response.status_code == 200
    return CandidateImportBatch.objects.latest("created_at"), response.json()


def stage(owner, target, file):
    with patch.object(uploads, "scan_enquiry_upload"):
        return uploads.stage_file(owner, target.pk, file)


def test_bulk_pdf_preview_edit_confirm_import_no_mail_or_app_writes(client, owner, pdf):
    client.force_login(owner)
    target, urls = create_batch(client)
    assert target.source == "files"
    with (
        patch.object(uploads, "scan_enquiry_upload"),
        patch("django.core.mail.message.EmailMessage.send", side_effect=AssertionError("No email")),
    ):
        response = client.post(urls["upload_url"], {"resume": pdf})
    assert response.status_code == 200
    row = target.rows.get()
    assert importer.value(row, "email") == "bulk@example.com"
    assert importer.value(row, "name") == "Sample Candidate"
    assert User.objects.count() == 1 and not CandidateProfile.objects.exists()
    assert not Resume.objects.exists()
    assert default_storage.exists(row.uploaded_file.name)
    preview = client.get(urls["preview_url"])
    assert b"Edit details" in preview.content and b"bulk@example.com" in preview.content
    private = client.get(
        reverse("admin:enter_candidate_import_upload_resume", args=[target.pk, row.pk])
    )
    assert private.status_code == 200
    content = b"".join(private.streaming_content)
    assert content.startswith(b"%PDF-")
    changes = {key: importer.value(row, key) for key in importer.FIELDS}
    changes.update(name="Reviewed Candidate", email="reviewed@example.com")
    edit_url = reverse("admin:enter_candidate_import_upload_edit", args=[target.pk, row.pk])
    assert client.post(edit_url, changes).status_code == 302
    client.post(urls["preview_url"], {**target.mapping, "intent": "confirm", "reviewed": "yes"})
    with (
        patch.object(importer, "scan_enquiry_upload"),
        patch("django.core.mail.message.EmailMessage.send", side_effect=AssertionError("No email")),
    ):
        result = importer.import_one(owner, target.pk)
    assert result.state == "imported"
    assert result.candidate.full_name == "Reviewed Candidate"
    assert result.candidate.email == "reviewed@example.com"
    assert not result.candidate.email_verified_at
    assert not CareerApplication.objects.exists() and not OpportunityApplication.objects.exists()
    row.refresh_from_db()
    assert not row.uploaded_file
    resume = Resume.objects.get()
    with default_storage.open(resume.file.name, "rb") as handle:
        assert handle.read() == content
    assert resume.scan_status == "clean"


def test_docx_parsing_and_duplicate_email_are_reviewed_before_import(client, owner, docx):
    client.force_login(owner)
    target, urls = create_batch(client)
    row = stage(owner, target, docx)
    assert importer.value(row, "email") == "docx@example.com"
    assert importer.value(row, "name") == "Document Candidate"
    existing = User.objects.create_user("DOCX@example.com", "DOCX@example.com")
    profile = CandidateProfile.objects.create(user=existing, full_name="Do not change")
    target.confirmed_at = timezone.now()
    target.save()
    assert importer.import_one(owner, target.pk).state == "skipped"
    profile.refresh_from_db()
    assert profile.full_name == "Do not change"
    assert CandidateProfile.objects.count() == 1


def test_repeated_upload_same_content_is_idempotent(client, owner, pdf):
    client.force_login(owner)
    target, urls = create_batch(client)
    first = stage(owner, target, pdf)
    pdf.seek(0)
    second = stage(owner, target, pdf)
    assert first.pk == second.pk
    assert target.rows.count() == 1


@pytest.mark.parametrize(
    "name,content", [("bad.txt", b"hello"), ("bad.pdf", b"<html>"), ("bad.docx", b"PKnot-a-docx")]
)
def test_invalid_or_corrupt_upload_does_not_create_candidate_or_staged_row(
    client, owner, name, content
):
    client.force_login(owner)
    target, urls = create_batch(client)
    with pytest.raises(ImportProblem):
        stage(owner, target, SimpleUploadedFile(name, content))
    assert not target.rows.exists() and not CandidateProfile.objects.exists()


def test_scanner_failure_is_fail_closed(client, owner, pdf):
    client.force_login(owner)
    target, urls = create_batch(client)
    with patch.object(uploads, "scan_enquiry_upload", side_effect=ValueError("infected")):
        response = client.post(urls["upload_url"], {"resume": pdf})
    assert response.status_code == 400
    assert not target.rows.exists() and not CandidateProfile.objects.exists()


def test_member_candidates_upload_routes_and_foreign_batch_isolation(team, pdf, settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    owner, manager, other, member = team
    member.refresh_from_db()
    client = client_for(member)
    target, urls = create_batch(client)
    assert urls["upload_url"].startswith("/workspace/candidate-import/")
    assert urls["preview_url"].startswith("/workspace/candidate-import/")
    with patch.object(uploads, "scan_enquiry_upload"):
        assert client.post(urls["upload_url"], {"resume": pdf}).status_code == 200
    row = target.rows.get()
    foreign = client_for(owner)
    assert (
        foreign.get(
            reverse("admin:enter_candidate_import_upload_resume", args=[target.pk, row.pk])
        ).status_code
        == 404
    )
    assert (
        foreign.post(
            reverse("admin:enter_candidate_import_upload", args=[target.pk]), {"resume": pdf}
        ).status_code
        == 404
    )


def test_upload_size_count_and_total_limits(client, owner, pdf):
    client.force_login(owner)
    target, urls = create_batch(client)
    with patch.object(uploads, "MAX_FILES", 0), pytest.raises(ImportProblem, match="25 resumes"):
        stage(owner, target, pdf)
    assert not target.rows.exists()
    pdf.seek(0)
    with patch.object(uploads, "MAX_TOTAL", 1), pytest.raises(ImportProblem):
        stage(owner, target, pdf)
    assert not target.rows.exists()
    huge = SimpleUploadedFile("large.pdf", b"%PDF-" + b"x" * (5 * 1024 * 1024))
    with pytest.raises(ImportProblem, match="5 MB"):
        uploads.validate_upload(huge)


def test_expiry_and_cleanup_preserve_imported_originals(client, owner, pdf):
    from datetime import timedelta

    from talent.storage_cleanup import drain_cleanup

    client.force_login(owner)
    target, urls = create_batch(client)
    row = stage(owner, target, pdf)
    name = row.uploaded_file.name
    FileCleanupJob.objects.filter(name=name).update(available_at=timezone.now())
    drain_cleanup()
    assert default_storage.exists(name)
    assert FileCleanupJob.objects.filter(name=name).exists()
    CandidateImportBatch.objects.filter(pk=target.pk).update(
        created_at=timezone.now() - timedelta(days=8)
    )
    FileCleanupJob.objects.filter(name=name).update(available_at=timezone.now())
    drain_cleanup()
    row.refresh_from_db()
    assert not row.uploaded_file and row.state == "failed"
    assert not default_storage.exists(name)


def test_upload_requires_csrf_and_permission(client, owner):
    from django.test import Client

    client.force_login(owner)
    target, urls = create_batch(client)
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(owner)
    assert strict.post(reverse("admin:enter_candidate_import_upload_create")).status_code == 403
    assert strict.post(urls["upload_url"]).status_code == 403
    member = User.objects.create_user("unassigned", is_staff=True)
    client.force_login(member)
    assert client.post(reverse("admin:enter_candidate_import_upload_create")).status_code == 403


def test_missing_detected_email_can_be_corrected_in_preview(client, owner, pdf):
    client.force_login(owner)
    target, urls = create_batch(client)
    with patch.object(uploads, "local_details", return_value={}):
        row = stage(owner, target, pdf)
    assert importer.row_problem(row)[0] == "invalid"
    edit = reverse("admin:enter_candidate_import_upload_edit", args=[target.pk, row.pk])
    assert (
        client.post(edit, {"name": "Reviewed Person", "email": "reviewed@example.com"}).status_code
        == 302
    )
    row.refresh_from_db()
    assert importer.row_problem(row)[0] == "ready"


def test_tampered_preview_file_cannot_be_imported(client, owner, pdf):
    client.force_login(owner)
    target, urls = create_batch(client)
    row = stage(owner, target, pdf)
    row.file_sha256 = "0" * 64
    row.save(update_fields=["file_sha256"])
    target.confirmed_at = timezone.now()
    target.save()
    result = importer.import_one(owner, target.pk)
    assert result.state == "failed"
    assert not CandidateProfile.objects.exists()


def test_confirmed_upload_details_cannot_be_changed(client, owner, pdf):
    client.force_login(owner)
    target, urls = create_batch(client)
    row = stage(owner, target, pdf)
    original = list(row.values)
    target.confirmed_at = timezone.now()
    target.save()
    response = client.post(
        reverse("admin:enter_candidate_import_upload_edit", args=[target.pk, row.pk]),
        {"name": "Changed", "email": "changed@example.com"},
    )
    assert response.status_code == 302
    row.refresh_from_db()
    assert row.values == original


def test_preview_deletion_schedules_private_file_cleanup(client, owner, pdf):
    client.force_login(owner)
    target, urls = create_batch(client)
    row = stage(owner, target, pdf)
    name = row.uploaded_file.name
    target.delete()
    assert FileCleanupJob.objects.filter(name=name, available_at__lte=timezone.now()).exists()


def test_cleanup_expiry_never_deletes_a_committed_resume(client, owner, pdf):
    from datetime import timedelta

    from talent.storage_cleanup import drain_cleanup

    client.force_login(owner)
    target, urls = create_batch(client)
    stage(owner, target, pdf)
    target.confirmed_at = timezone.now()
    target.save()
    with patch.object(importer, "scan_enquiry_upload"):
        result = importer.import_one(owner, target.pk)
    resume = result.candidate.resumes.get()
    CandidateImportBatch.objects.filter(pk=target.pk).update(
        created_at=timezone.now() - timedelta(days=8)
    )
    FileCleanupJob.objects.filter(name=resume.file.name).update(available_at=timezone.now())
    drain_cleanup()
    assert default_storage.exists(resume.file.name)


@pytest.mark.parametrize("extension", ["pdf", "docx"])
def test_non_resume_document_is_rejected_before_storage(client, owner, extension):
    from docx import Document
    from reportlab.pdfgen import canvas

    stream = io.BytesIO()
    if extension == "pdf":
        drawing = canvas.Canvas(stream)
        drawing.drawString(50, 800, "Invoice for Alice Example")
        drawing.drawString(50, 775, "billing@example.com")
        drawing.drawString(50, 750, "Payment due: 10000 INR")
        drawing.save()
    else:
        document = Document()
        document.add_paragraph("An ordinary letter")
        document.add_paragraph("contact@example.com")
        document.add_paragraph("Please find our meeting notes attached.")
        document.save(stream)
    client.force_login(owner)
    target, urls = create_batch(client)
    with (
        pytest.raises(ImportProblem, match="could not be verified as a resume"),
        patch.object(uploads, "store_private_upload") as store,
    ):
        stage(owner, target, SimpleUploadedFile("document." + extension, stream.getvalue()))
    store.assert_not_called()
    assert not target.rows.exists() and not CandidateProfile.objects.exists()


def test_docx_with_embedded_binary_is_rejected(client, owner, docx):
    from zipfile import ZipFile

    stream = io.BytesIO(docx.read())
    with ZipFile(stream, "a") as archive:
        archive.writestr("word/embeddings/payload.bin", b"not a resume attachment")
    client.force_login(owner)
    target, urls = create_batch(client)
    with pytest.raises(ImportProblem):
        stage(owner, target, SimpleUploadedFile("disguised.docx", stream.getvalue()))
    assert not target.rows.exists()


def test_pdf_with_embedded_attachment_is_rejected(client, owner, pdf):
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    writer.append(PdfReader(pdf))
    writer.add_attachment("extra.txt", b"not part of the resume")
    stream = io.BytesIO()
    writer.write(stream)
    client.force_login(owner)
    target, urls = create_batch(client)
    with pytest.raises(ImportProblem):
        stage(owner, target, SimpleUploadedFile("attached.pdf", stream.getvalue()))
    assert not target.rows.exists()


def test_blank_pdf_is_not_accepted_as_a_resume(client, owner):
    from reportlab.pdfgen import canvas

    stream = io.BytesIO()
    drawing = canvas.Canvas(stream)
    drawing.showPage()
    drawing.save()
    client.force_login(owner)
    target, urls = create_batch(client)
    with pytest.raises(ImportProblem, match="could not be verified as a resume"):
        stage(owner, target, SimpleUploadedFile("empty.pdf", stream.getvalue()))
    assert not target.rows.exists()


def test_natural_job_history_maps_career_fields_without_colon_labels(client, owner):
    from reportlab.pdfgen import canvas

    content = io.BytesIO()
    document = canvas.Canvas(content)
    lines = [
        "Jordan Example",
        "Senior Backend Engineer",
        "jordan@example.com | linkedin.com/in/jordan-example | India",
        "PROFESSIONAL SUMMARY",
        "Backend engineer with 6 years building reliable distributed services.",
        "TECHNICAL SKILLS",
        "Python, Go, SQL, Kubernetes",
        "PROFESSIONAL EXPERIENCE",
        "Senior Software Engineer (Squad Lead) — Current Example Apr 2024 – Present",
        "Built reliable services and mentored engineers.",
        "Software Engineer — Previous Example Jan 2021 – Apr 2024",
        "Built Python APIs and data pipelines.",
        "EDUCATION",
        "Bachelor of Technology, Computer Science",
        "Example Institute of Technology | 2016 – 2020",
        "ACHIEVEMENTS",
        "Won a software engineering competition.",
    ]
    for i, line in enumerate(lines):
        document.drawString(40, 800 - i * 25, line)
    document.save()
    client.force_login(owner)
    target, urls = create_batch(client)
    row = stage(owner, target, SimpleUploadedFile("career.pdf", content.getvalue()))
    assert importer.value(row, "company") == "Current Example"
    assert importer.value(row, "role") == "Senior Software Engineer (Squad Lead)"
    assert importer.value(row, "experience") == "6"
    assert importer.value(row, "location") == "India"
    assert importer.value(row, "linkedin") == "https://linkedin.com/in/jordan-example"
    assert "Example Institute" in importer.value(row, "education")
    assert "competition" not in importer.value(row, "education")
    target.confirmed_at = timezone.now()
    target.save()
    with patch.object(importer, "scan_enquiry_upload"):
        imported = importer.import_one(owner, target.pk)
    profile = imported.candidate
    assert profile.current_company == "Current Example"
    assert profile.headline == "Senior Software Engineer (Squad Lead)"
    assert profile.location == "India"
    assert profile.total_experience == 6
    assert profile.education and profile.summary
    assert profile.current_salary_lpa is None and profile.expected_salary_lpa is None
    assert profile.notice_period_days is None


@pytest.mark.parametrize('extension', ['.pdf', '.docx'])
@pytest.mark.parametrize('boundary', [
    'Current CTC: 18 LPA',
    'Expected CTC (LPA): 24',
    'CTC 18 LPA',
    'Current salary: 1800000',
    'Expected salary - 24 LPA',
    'Annual compensation: 1800000',
    'Compensation and benefits',
    'Notice period: 30 days',
    'NOTICE PERIOD - 30 days',
    'Notice period/Availability: Immediate',
    'Availability: Immediately',
])
def test_education_stops_before_compensation_and_notice_details(extension, boundary):
    from talent.candidate_import_parse import detect

    lines = [
        'Avery Testwood', 'avery@example.test',
        'SKILLS', 'Python, Django, SQL',
        'EDUCATION', 'Bachelor of Technology in Computer Science',
        'Example Institute of Technology | 2016 - 2020',
        boundary, 'Unrelated trailing details must not become education.',
    ]
    content = io.BytesIO()
    if extension == '.pdf':
        from reportlab.pdfgen import canvas
        document = canvas.Canvas(content)
        for i, line in enumerate(lines):
            document.drawString(40, 800 - i * 22, line)
        document.save()
    else:
        from docx import Document
        document = Document()
        for line in lines:
            document.add_paragraph(line)
        document.save(content)
    data = detect(content.getvalue(), extension)
    assert 'Bachelor of Technology' in data['education']
    assert 'Example Institute' in data['education']
    assert boundary not in data['education']
    assert 'Unrelated trailing' not in data['education']


def test_salary_and_notice_after_education_remain_in_their_own_fields():
    from docx import Document
    from talent.candidate_import_parse import detect

    document = Document()
    for line in [
        'Avery Testwood', 'avery@example.test', 'SKILLS', 'Python, SQL',
        'EDUCATION', 'Bachelor of Technology in Computer Science',
        'Example Institute of Technology | 2016 - 2020',
        'Current CTC: 18 LPA', 'Expected CTC: 24 LPA', 'Notice period: 30 days',
    ]:
        document.add_paragraph(line)
    content = io.BytesIO()
    document.save(content)
    data = detect(content.getvalue(), '.docx')
    assert data['current_ctc'] == '18 LPA'
    assert data['expected_ctc'] == '24 LPA'
    assert data['notice'] == '30 days'
    assert 'CTC' not in data['education'] and '30 days' not in data['education']


def test_education_keeps_degree_and_institution_with_compensation_in_their_names():
    from docx import Document
    from talent.candidate_import_parse import detect

    document = Document()
    for line in [
        'Avery Testwood', 'avery@example.test', 'SKILLS', 'Python, SQL',
        'EDUCATION', 'Bachelor of Business Administration',
        'Salary Management Institute | 2016 - 2020',
        'Compensation structures thesis, awarded distinction.',
    ]:
        document.add_paragraph(line)
    content = io.BytesIO()
    document.save(content)
    education = detect(content.getvalue(), '.docx')['education']
    assert 'Salary Management Institute' in education
    assert 'Compensation structures thesis' in education


def test_corrected_education_persists_without_mixing_salary_or_notice(client, owner):
    from docx import Document

    document = Document()
    for line in [
        'Avery Testwood', 'avery.education@example.test', 'SKILLS', 'Python, SQL',
        'EDUCATION', 'Bachelor of Technology in Computer Science',
        'Example Institute of Technology | 2016 - 2020',
        'Current CTC: 18 LPA', 'Expected CTC: 24 LPA', 'Notice period: 30 days',
    ]:
        document.add_paragraph(line)
    content = io.BytesIO()
    document.save(content)
    client.force_login(owner)
    target, urls = create_batch(client)
    with patch('django.core.mail.message.EmailMessage.send', side_effect=AssertionError('No mail')):
        row = stage(owner, target, SimpleUploadedFile('education.docx', content.getvalue()))
        assert 'CTC' not in importer.value(row, 'education')
        target.confirmed_at = timezone.now()
        target.save()
        with patch.object(importer, 'scan_enquiry_upload'):
            result = importer.import_one(owner, target.pk)
    profile = CandidateProfile.objects.get(pk=result.candidate_id)
    assert result.state == 'imported'
    assert 'Example Institute' in ' '.join(profile.education)
    assert 'CTC' not in ' '.join(profile.education)
    assert 'Notice' not in ' '.join(profile.education)
    assert profile.current_salary_lpa == 18
    assert profile.expected_salary_lpa == 24
    assert profile.notice_period_days == 30
    assert not CareerApplication.objects.exists()
    assert not OpportunityApplication.objects.exists()
