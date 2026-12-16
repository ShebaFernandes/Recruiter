import json

import pytest
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission, User
from tests.workspace_client import WorkspaceClient as Client
from django.urls import reverse
from talent.models import CandidateProfile, CareerApplication, Resume

pytestmark = pytest.mark.django_db


def client_and_profile(*, can_change=True):
    staff = User.objects.create_user('spreadsheet-staff', is_staff=True)
    names = ['view_candidateprofile', 'view_careerapplication', 'change_careerapplication']
    if can_change:
        names.append('change_candidateprofile')
    staff.user_permissions.add(*Permission.objects.filter(codename__in=names))
    profile = CandidateProfile.objects.create(profile_status="submitted", user=User.objects.create_user('candidate'),
        full_name='Original Name', email='person@example.test', current_company='Original Company',
        career_preferences={'preferred_locations': ['Mumbai'], 'motivators': ['Keep private']})
    client = Client()
    client.force_login(staff)
    return client, profile


def url(profile):
    return reverse('admin:talent_candidateprofile_sheet_cell', args=[profile.pk])


def edit(client, path, column, value, version=None):
    if version is None:
        response = client.get(path, {'column': column})
        assert response.status_code == 200
        version = response.json()['version']
    return client.post(path, json.dumps({'column': column, 'value': value, 'version': version}),
                       content_type='application/json')


def test_edit_profile_fields_validate_persist_and_audit():
    client, p = client_and_profile()
    assert edit(client, url(p), 'company_display', 'Reviewed Company').status_code == 200
    assert edit(client, url(p), 'experience_display', '4.5').status_code == 200
    assert edit(client, url(p), 'current_ctc_display', '0').status_code == 200
    assert edit(client, url(p), 'application_locations', 'Bengaluru\nPune').status_code == 400
    assert edit(client, url(p), 'application_locations', 'Bengaluru').status_code == 200
    p.refresh_from_db()
    assert p.current_company == 'Reviewed Company'
    assert str(p.total_experience) == '4.5' and p.experience_provenance == 'admin_review'
    assert p.current_salary_lpa == 0
    assert p.location == 'Bengaluru'
    assert p.career_preferences == {'preferred_locations': ['Mumbai'],
                                    'motivators': ['Keep private']}
    assert LogEntry.objects.filter(object_id=str(p.pk)).count() == 4
    history = ''.join(LogEntry.objects.values_list('change_message', flat=True))
    assert 'Reviewed Company' not in history


def test_cell_conflicts_do_not_overwrite_another_recruiter():
    client, p = client_and_profile()
    token = client.get(url(p), {'column': 'company_display'}).json()['version']
    assert edit(client, url(p), 'company_display', 'First reviewer', token).status_code == 200
    assert edit(client, url(p), 'company_display', 'Stale reviewer', token).status_code == 409
    p.refresh_from_db()
    assert p.current_company == 'First reviewer'


@pytest.mark.parametrize('column,value', [('current_ctc_display', '-1'),
    ('experience_display', '71'), ('notice_display', '-1'), ('resume_name', ''),
    ('screening_status', 'anything')])
def test_invalid_cells_do_not_save(column, value):
    client, p = client_and_profile()
    assert edit(client, url(p), column, value).status_code == 400
    p.refresh_from_db()
    assert p.full_name == 'Original Name' and p.current_company == 'Original Company'
    assert not LogEntry.objects.exists()


def test_contacts_escape_name_and_do_not_change_login():
    client, p = client_and_profile()
    response = edit(client, url(p), 'resume_name', '<script>alert(1)</script>')
    assert response.status_code == 200
    assert '<script>' not in response.json()['html'] and '&lt;script&gt;' in response.json()['html']
    response = edit(client, url(p), 'profile_links', {'email': 'new@example.test',
        'phone': '+91 98765 43210', 'linkedin_url': 'https://linkedin.com/in/example',
        'github_url': ''})
    assert response.status_code == 200
    p.refresh_from_db()
    assert p.email == 'new@example.test' and p.phone == '9876543210'
    assert p.user.username == 'candidate'
    invalid = edit(client, url(p), 'profile_links', {'email': 'new@example.test',
        'phone': 'bad', 'linkedin_url': 'javascript:alert(1)'})
    assert invalid.status_code == 400


def test_permissions_system_fields_and_csrf_are_enforced(settings):
    client, p = client_and_profile(can_change=False)
    assert client.get(url(p), {'column': 'company_display'}).status_code == 403
    assert client.post(url(p), '{}', content_type='application/json').status_code == 400
    assert client.get(url(p), {'column': 'profile_status'}).status_code == 400
    client.logout()
    assert client.get(url(p), {'column': 'company_display'}).status_code == 302
    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.force_login(User.objects.get(username='spreadsheet-staff'))
    assert csrf_client.post(url(p), '{}', content_type='application/json').status_code == 403


def test_manual_clear_is_not_refilled_from_resume():
    client, p = client_and_profile()
    resume = Resume.objects.create(candidate=p, file='never-read.pdf', original_name='resume.pdf',
        scan_status='clean', processing_status='completed', extracted_data={})
    assert edit(client, url(p), 'company_display', '').status_code == 200
    p.refresh_from_db()
    resume.refresh_from_db()
    assert p.current_company == ''
    assert 'current_company' in resume.extracted_data['_candidate_edited_fields']
    assert resume.file.name == 'never-read.pdf'


def test_career_edits_use_own_fields_without_candidate_edit_permission():
    client, p = client_and_profile()
    career = CareerApplication.objects.create(
        name='Application Name', email=p.email, position='Job')
    path = reverse('admin:talent_careerapplication_sheet_cell', args=[career.pk])
    assert edit(client, path, 'current_ctc_lpa', '12.5').status_code == 200
    assert edit(client, path, 'company_display', 'Updated shared profile').status_code == 200
    p.refresh_from_db()
    career.refresh_from_db()
    assert p.current_company != 'Updated shared profile'
    assert career.current_company == 'Updated shared profile' and career.current_ctc == '12.5'
    staff = User.objects.get(username='spreadsheet-staff')
    staff.user_permissions.remove(Permission.objects.get(codename='change_candidateprofile'))
    assert client.get(path, {'column': 'company_display'}).status_code == 200
    assert client.get(path, {'column': 'designation_display'}).status_code == 200
    assert edit(client, path, 'designation_display', 'Independent Title').status_code == 200
    career.refresh_from_db()
    p.refresh_from_db()
    assert career.headline == 'Independent Title' and p.headline != 'Independent Title'
    assert client.get(path, {'column': 'current_ctc_lpa'}).status_code == 200
