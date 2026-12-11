import pytest
from django.contrib.auth.models import User
from django.test import Client
from talent.models import CandidateProfile, CareerApplication, HiringEnquiry
from talent.staff_team import assign_role

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff(settings):
    settings.STORAGES = {**settings.STORAGES, 'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}}
    owner = User.objects.create_superuser('email-owner', 'owner@example.test', 'TestPass!123')
    member = User.objects.create_user('email-member')
    membership = assign_role(owner, member, 'member', owner)
    membership.sections = ['candidates', 'careers', 'company', 'layoffs']
    membership.save(update_fields=['sections'])
    assign_role(owner, member, 'member', owner)
    return owner, member


def login(user):
    client = Client()
    client.force_login(user)
    return client


def test_copy_all_emails_respects_filters_pagination_and_draft_visibility(staff):
    for index, (name, email, status) in enumerate([
        ('Matching', 'shared@example.test', 'submitted'),
        ('Matching', 'shared@example.test', 'submitted'),
        ('Other', 'other@example.test', 'submitted'),
        ('Matching', 'draft@example.test', 'draft'),
    ]):
        CandidateProfile.objects.create(user=User.objects.create_user(f'person-{index}'),
                                       full_name=name, email=email, profile_status=status)
    response = login(staff[1]).get('/workspace/candidates/copy-emails/', {'q': 'Matching', 'p': 8})
    assert response.status_code == 200
    assert response.json()['emails'] == ['shared@example.test']
    assert 'private' in response['Cache-Control'] and 'no-store' in response['Cache-Control']
    assert set(login(staff[0]).get('/admin/talent/candidateprofile/copy-emails/',
                                 {'q': 'Matching'}).json()['emails']) == {
                                     'shared@example.test', 'draft@example.test'}


def test_copy_emails_keeps_section_access_and_get_only(staff):
    client = login(staff[1])
    assert client.post('/workspace/candidates/copy-emails/').status_code == 405
    membership = staff[1].staff_membership
    membership.sections = ['careers']
    membership.save(update_fields=['sections'])
    assign_role(staff[0], staff[1], 'member', staff[0])
    assert client.get('/workspace/candidates/copy-emails/').status_code == 403
    assert Client().get('/workspace/candidates/copy-emails/').status_code == 302


def test_enquiry_filters_removed_and_hidden_company_emails_stay_hidden(staff):
    HiringEnquiry.objects.create(kind='hire', company='Hidden', full_name='Hidden',
                                 work_email='private@example.test')
    client = login(staff[0])
    for model in ['hiringenquiry', 'employeetransitionenquiry']:
        path = f'/admin/talent/{model}/'
        response = client.get(path)
        assert response.status_code == 200
        assert not response.context['cl'].has_filters
        assert b'id="changelist-filter"' not in response.content
        assert b'email_copy.js' in response.content
        response = client.get(path + 'copy-emails/')
        assert response.status_code == 200
        assert response.json()['emails'] == []
    assert HiringEnquiry.objects.count() == 1


def test_career_copy_uses_saved_application_email(staff):
    CareerApplication.objects.create(name='Application', email='application@example.test')
    response = login(staff[1]).get('/workspace/career-applications/copy-emails/')
    assert response.status_code == 200
    assert response.json()['emails'] == ['application@example.test']
