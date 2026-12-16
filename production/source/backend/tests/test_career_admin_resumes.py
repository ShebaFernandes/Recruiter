from io import BytesIO

import pytest
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from tests.workspace_client import WorkspaceClient as Client
from django.urls import reverse
from docx import Document
from talent.models import CareerApplication

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_client(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    c = Client()
    c.force_login(
        User.objects.create_superuser("resume-admin", "admin@example.test", "synthetic-pass")
    )
    return c


def application(filename="resume.pdf", content=b"%PDF-1.4 synthetic resume"):
    obj = CareerApplication.objects.create(
        name="Synthetic Applicant", email="person@example.test", original_filename=filename
    )
    obj.resume.save(filename, SimpleUploadedFile(filename, content))
    return obj


def test_pdf_detail_links_inline_download_and_audit(admin_client):
    obj = application()
    url = reverse("admin:talent_careerapplication_resume", args=[obj.pk])
    listing = admin_client.get(reverse("admin:talent_careerapplication_changelist"))
    assert listing.status_code == 200
    assert b"View resume" not in listing.content
    assert b"Download resume" not in listing.content
    response = admin_client.get(reverse("admin:talent_careerapplication_change", args=[obj.pk]))
    assert response.status_code == 200
    assert b"View resume" in response.content and b"Download resume" in response.content
    response = admin_client.get(url + "?preview=1")
    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Disposition"].startswith("inline;")
    assert "no-store" in response["Cache-Control"]
    assert b"".join(response.streaming_content) == b"%PDF-1.4 synthetic resume"
    response = admin_client.get(url)
    assert response["Content-Disposition"].startswith("attachment;")
    assert b"".join(response.streaming_content) == b"%PDF-1.4 synthetic resume"
    assert LogEntry.objects.filter(object_id=str(obj.pk)).count() == 2


def test_versioned_career_file_requires_clean_security_scan(admin_client):
    from talent.models import Resume

    obj = application()
    resume = Resume.objects.create(career_application=obj, file=obj.resume.name,
                                   original_name=obj.original_filename, scan_status="infected")
    path = reverse("admin:talent_careerapplication_resume", args=[obj.pk])
    assert admin_client.get(path).status_code == 403
    assert admin_client.get(path + "?preview=1").status_code == 403
    resume.scan_status = "clean"
    resume.save()
    assert admin_client.get(path).status_code == 200


def test_docx_escaped_private_preview_and_original_download(admin_client):
    doc = Document()
    doc.add_paragraph("Synthetic experience <script>alert(1)</script>")
    data = BytesIO()
    doc.save(data)
    obj = application("resume.docx", data.getvalue())
    url = reverse("admin:talent_careerapplication_resume", args=[obj.pk])
    response = admin_client.get(url + "?preview=1")
    assert response.status_code == 200
    assert b"&lt;script&gt;alert(1)&lt;/script&gt;" in response.content
    assert b"<script>alert(1)</script>" not in response.content
    assert "no-store" in response["Cache-Control"]
    response = admin_client.get(url)
    assert response["Content-Disposition"].startswith("attachment;")
    assert b"".join(response.streaming_content) == data.getvalue()


def test_unauthorized_preview_and_download_blocked(admin_client):
    obj = application()
    url = reverse("admin:talent_careerapplication_resume", args=[obj.pk])
    c = Client()
    c.force_login(User.objects.create_user("ordinary-staff", is_staff=True))
    for suffix in ["", "?preview=1"]:
        assert Client().get(url + suffix).status_code == 302
        assert c.get(url + suffix).status_code == 403
    assert not LogEntry.objects.filter(object_id=str(obj.pk)).exists()


def test_invalid_pdf_and_missing_file_fail_safely(admin_client):
    obj = application(content=b"<html>not PDF</html>")
    url = reverse("admin:talent_careerapplication_resume", args=[obj.pk])
    assert admin_client.get(url + "?preview=1").status_code == 404
    obj.resume.storage.delete(obj.resume.name)
    assert admin_client.get(url).status_code == 404
    assert (
        admin_client.get(reverse("admin:talent_careerapplication_resume", args=[99999])).status_code
        == 404
    )


def test_authorized_staff_and_view_only_permissions(admin_client):
    from django.contrib.auth.models import Permission

    obj = application()
    url = reverse("admin:talent_careerapplication_resume", args=[obj.pk])
    staff = User.objects.create_user("resume-reviewer", is_staff=True)
    staff.user_permissions.add(Permission.objects.get(codename="view_careerapplication"))
    client = Client()
    client.force_login(staff)
    listing = reverse("admin:talent_careerapplication_changelist")
    assert b"View resume" not in client.get(listing).content
    assert client.get(url).status_code == 403
    staff.user_permissions.add(Permission.objects.get(codename="download_career_resume"))
    assert b"View resume" not in client.get(listing).content
    detail = reverse("admin:talent_careerapplication_change", args=[obj.pk])
    assert b"View resume" in client.get(detail).content
    assert client.get(url + "?preview=1").status_code == 200
    assert client.get(url).status_code == 200


def test_malformed_docx_preview_fails_safely(admin_client):
    obj = application("resume.docx", b"not a document")
    url = reverse("admin:talent_careerapplication_resume", args=[obj.pk])
    assert admin_client.get(url + "?preview=1").status_code == 404
    assert admin_client.get(url).status_code == 200


def candidate_resume(filename="resume.pdf", content=b"%PDF-1.4 synthetic resume"):
    from talent.models import CandidateProfile, Resume

    profile = CandidateProfile.objects.create(profile_status="submitted", 
        user=User.objects.create_user("synthetic-candidate"), full_name="Synthetic Candidate"
    )
    resume = Resume.objects.create(
        candidate=profile, original_name=filename,
        processing_status="completed", scan_status="clean",
    )
    resume.file.save(filename, SimpleUploadedFile(filename, content))
    return profile, resume


def test_candidate_resume_actions_at_top_and_no_list_column(admin_client):
    profile, resume = candidate_resume()
    detail = reverse("admin:talent_candidateprofile_change", args=[profile.pk])
    response = admin_client.get(detail)
    assert response.status_code == 200
    assert response.content.index(b"View resume") < response.content.index(b"Identity and contact")
    assert b"Download resume" in response.content
    listing = admin_client.get(reverse("admin:talent_candidateprofile_changelist"))
    assert b"View resume" not in listing.content and b"Download resume" not in listing.content
    url = reverse("admin:talent_resume_private", args=[resume.pk])
    for suffix, disposition in [("?preview=1", "inline;"), ("", "attachment;")]:
        response = admin_client.get(url + suffix)
        assert response.status_code == 200
        assert response["Content-Disposition"].startswith(disposition)
        assert b"".join(response.streaming_content) == b"%PDF-1.4 synthetic resume"


def test_candidate_docx_preview_and_original_download(admin_client):
    doc = Document()
    doc.add_paragraph("Synthetic <script>unsafe()</script>")
    data = BytesIO()
    doc.save(data)
    _, resume = candidate_resume("resume.docx", data.getvalue())
    url = reverse("admin:talent_resume_private", args=[resume.pk])
    response = admin_client.get(url + "?preview=1")
    assert response.status_code == 200
    assert b"&lt;script&gt;unsafe()&lt;/script&gt;" in response.content
    assert "no-store" in response["Cache-Control"]
    response = admin_client.get(url)
    assert b"".join(response.streaming_content) == data.getvalue()


def test_candidate_metadata_only_staff_has_no_resume_actions(admin_client):
    from django.contrib.auth.models import Permission

    profile, resume = candidate_resume()
    staff = User.objects.create_user("candidate-metadata-reviewer", is_staff=True)
    staff.user_permissions.add(Permission.objects.get(codename="view_candidateprofile"))
    client = Client()
    client.force_login(staff)
    detail = reverse("admin:talent_candidateprofile_change", args=[profile.pk])
    response = client.get(detail)
    assert response.status_code == 200 and b"View resume" not in response.content
    assert client.get(reverse("admin:talent_resume_private", args=[resume.pk])).status_code == 403
    staff.user_permissions.add(
        Permission.objects.get(codename="view_resume"),
        Permission.objects.get(codename="download_candidate_resume"),
    )
    assert b"View resume" in client.get(detail).content


def test_candidate_unsafe_or_inactive_resume_stays_unavailable(admin_client):
    profile, resume = candidate_resume()
    detail = reverse("admin:talent_candidateprofile_change", args=[profile.pk])
    url = reverse("admin:talent_resume_private", args=[resume.pk])
    resume.scan_status = "infected"
    resume.save(update_fields=["scan_status"])
    assert b"View resume" not in admin_client.get(detail).content
    assert admin_client.get(url).status_code == 404
    resume.scan_status = "clean"
    resume.save(update_fields=["scan_status"])
    profile.user.is_active = False
    profile.user.save(update_fields=["is_active"])
    assert b"View resume" not in admin_client.get(detail).content
    assert admin_client.get(url + "?preview=1").status_code == 404


def test_latest_resume_visible_and_history_collapsed_with_working_links(admin_client):
    from talent.models import Resume

    profile, older = candidate_resume()
    latest = Resume.objects.create(
        candidate=profile, original_name='new <script>resume</script>.pdf', version=2,
        processing_status='completed', scan_status='clean',
    )
    latest.file.save('latest.pdf', SimpleUploadedFile('latest.pdf', b'%PDF-1.4 new synthetic'))
    detail = reverse('admin:talent_candidateprofile_change', args=[profile.pk])
    html = admin_client.get(detail).content.decode()
    latest_url = reverse('admin:talent_resume_private', args=[latest.pk])
    older_url = reverse('admin:talent_resume_private', args=[older.pk])
    history_start = html.index('<details class="enter-resume-history">')
    history_end = html.index('</details>', history_start)
    assert html.index(latest_url) < history_start < html.index(older_url) < history_end
    assert 'Older resumes' in html[history_start:history_end]
    assert 'new &lt;script&gt;resume&lt;/script&gt;.pdf' in html
    assert 'new <script>resume</script>.pdf' not in html
    assert ' open' not in html[history_start:html.index('>', history_start)]
    for url in (latest_url, older_url):
        assert admin_client.get(url).status_code == 200
        assert admin_client.get(url + '?preview=1').status_code == 200
    latest.scan_status = 'infected'
    latest.save(update_fields=['scan_status'])
    html = admin_client.get(detail).content.decode()
    assert latest_url not in html and older_url in html
    assert 'enter-resume-history' not in html.split('<body', 1)[-1]


def test_spreadsheet_name_opens_resume_only_panel_and_preserves_downloads(admin_client):
    profile, resume = candidate_resume()
    profile.current_company = 'Example Company'
    profile.headline = 'Senior Engineer'
    profile.meaningful_work = 'Private candidate answer'
    profile.save()
    listing = admin_client.get(reverse('admin:talent_candidateprofile_changelist'))
    panel_url = reverse('admin:talent_candidateprofile_resumes', args=[profile.pk])
    assert panel_url.encode() in listing.content
    assert b'Example Company' in listing.content
    assert b'Senior Engineer' in listing.content
    assert b'Private candidate answer' in listing.content
    for suffix in ['', '?panel=1']:
        response = admin_client.get(panel_url + suffix)
        assert response.status_code == 200
        assert b'View resume' in response.content and b'Download resume' in response.content
        assert b'Example Company' not in response.content
        assert b'Private candidate answer' not in response.content
        assert 'no-store' in response['Cache-Control']
    assert admin_client.post(panel_url).status_code == 405
    resume.scan_status = 'infected'
    resume.save(update_fields=['scan_status'])
    assert b'View resume' not in admin_client.get(panel_url + '?panel=1').content


def test_spreadsheet_resume_permissions_and_private_answers(admin_client):
    from django.contrib.auth.models import Permission

    profile, _ = candidate_resume()
    profile.meaningful_work = 'Secret answer not shared'
    profile.career_preferences = {'motivators': ['Private motivation']}
    profile.save()
    url = reverse('admin:talent_candidateprofile_resumes', args=[profile.pk])
    staff = User.objects.create_user('spreadsheet-viewer', is_staff=True)
    staff.user_permissions.add(Permission.objects.get(codename='view_candidateprofile'))
    client = Client()
    client.force_login(staff)
    listing = client.get(reverse('admin:talent_candidateprofile_changelist'))
    assert b'Secret answer not shared' not in listing.content
    assert b'Private motivation' not in listing.content
    assert client.get(url).status_code == 403
    assert Client().get(url).status_code == 302
    staff.user_permissions.add(Permission.objects.get(codename='view_resume'),
                               Permission.objects.get(codename='download_candidate_resume'))
    assert client.get(url).status_code == 200
    missing = reverse('admin:talent_candidateprofile_resumes', args=[999999])
    assert client.get(missing).status_code == 404


def test_profile_icons_keep_candidate_contacts_and_escape_values(admin_client):
    profile, _ = candidate_resume()
    profile.email = 'candidate@example.test'
    profile.phone = '+919876543210'
    profile.linkedin_url = 'https://www.linkedin.com/in/example'
    profile.github_url = 'javascript:alert(1)'
    profile.save()
    response = admin_client.get(reverse('admin:talent_candidateprofile_changelist'))
    assert b'mailto:candidate@example.test' in response.content
    assert b'tel:+919876543210' in response.content
    assert b'https://www.linkedin.com/in/example' in response.content
    assert b'javascript:alert(1)' not in response.content
    assert b'enter-profile-links' in response.content
    assert b'column-contact_email' not in response.content
