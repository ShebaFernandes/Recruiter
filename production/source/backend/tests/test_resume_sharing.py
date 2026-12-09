import pytest
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone

from talent.models import CandidateProfile, Resume
from talent.resume_sharing import issue_grant

pytestmark = pytest.mark.django_db


@pytest.fixture
def shared(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    user = User.objects.create_user('synthetic-candidate', is_active=True)
    candidate = CandidateProfile.objects.create(user=user, full_name='Synthetic Candidate')
    resume = Resume.objects.create(candidate=candidate, original_name='resume.pdf',
        file=SimpleUploadedFile('resume.pdf', b'%PDF-1.4 synthetic'),
        scan_status='clean', processing_status='completed')
    staff = User.objects.create_superuser('synthetic-admin', 'admin@example.test', 'test-only')
    grant, token = issue_grant(staff, resume, 'test-sheet')
    return resume, grant, token


def test_anonymous_view_download_and_invalid_token(shared):
    resume, grant, token = shared
    client = Client()
    url = f'/api/v1/shared-resumes/{token}/'
    response = client.get(url)
    assert response.status_code == 200
    assert response['Content-Type'] == 'application/pdf'
    assert response['Content-Disposition'].startswith('inline;')
    assert b''.join(response.streaming_content) == b'%PDF-1.4 synthetic'
    assert response['Cache-Control'] == 'private, no-store'
    assert response['Referrer-Policy'] == 'no-referrer'
    assert 'noindex' in response['X-Robots-Tag']
    response = client.get(url+'?download=1')
    assert response['Content-Disposition'].startswith('attachment;')
    assert b''.join(response.streaming_content) == b'%PDF-1.4 synthetic'
    grant.refresh_from_db()
    assert grant.last_accessed_at
    assert client.get('/api/v1/shared-resumes/'+'x'*43+'/').status_code == 404
    assert client.get('/api/v1/shared-resumes/123/').status_code == 404
    assert client.post(url).status_code == 405


@pytest.mark.parametrize('change', ['revoked', 'infected', 'inactive', 'changed', 'deleted'])
def test_grant_stops_serving_when_access_is_no_longer_valid(shared, change):
    resume, grant, token = shared
    if change == 'revoked':
        grant.revoked_at = timezone.now(); grant.save()
    elif change == 'infected':
        resume.scan_status = 'infected'; resume.save()
    elif change == 'inactive':
        resume.candidate.user.is_active = False; resume.candidate.user.save()
    elif change == 'changed':
        resume.file_sha256 = 'new-file'; resume.save()
    else:
        resume.delete()
    assert Client().get(f'/api/v1/shared-resumes/{token}/').status_code == 404


def test_non_staff_cannot_issue_and_docx_preview_is_pdf(shared):
    resume, grant, token = shared
    with pytest.raises(PermissionDenied):
        issue_grant(resume.candidate.user, resume, 'test-sheet')
    resume.original_name = 'resume.docx'; resume.save()
    url = f'/api/v1/shared-resumes/{token}/'
    assert Client().get(url).status_code == 404
    grant.pdf_preview.save('preview.pdf', SimpleUploadedFile('preview.pdf', b'%PDF-1.4 converted'))
    response = Client().get(url)
    assert response['Content-Type'] == 'application/pdf'
    assert b''.join(response.streaming_content) == b'%PDF-1.4 converted'
