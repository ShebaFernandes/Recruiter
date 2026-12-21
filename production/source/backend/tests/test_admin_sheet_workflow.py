from unittest.mock import patch

import pytest
from django.contrib.auth.models import Permission, User
from tests.workspace_client import WorkspaceClient as Client
from django.urls import reverse
from talent.candidate_admin_filters import CandidateFilterForm
from talent.models import CandidateProfile, CareerApplication

pytestmark = pytest.mark.django_db


def staff_client(settings, model, change=True):
    settings.STORAGES = {**settings.STORAGES, 'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}}
    user = User.objects.create_user('sheet-staff', is_staff=True)
    names = [f'view_{model}'] + ([f'change_{model}'] if change else [])
    user.user_permissions.add(*Permission.objects.filter(codename__in=names))
    client = Client()
    client.force_login(user)
    return client


@pytest.mark.parametrize('model', ['candidateprofile', 'careerapplication'])
def test_sheet_edits_persist_with_audit_and_resume_links(settings, model):
    client = staff_client(settings, model)
    if model == 'candidateprofile':
        obj = CandidateProfile.objects.create(profile_status="submitted", user=User.objects.create_user('person'),
                                             full_name='Sheet Person')
        values = {'recruiter_comments': 'Called today', 'change_reason': 'Phone screening',
                  'screening_status': 'shortlisted'}
    else:
        obj = CareerApplication.objects.create(name='Sheet Person', email='sheet@example.test')
        values = {'internal_note': 'Called today', 'change_reason': 'Phone screening',
                  'review_status': 'shortlisted'}
    url = reverse(f'admin:talent_{model}_changelist')
    response = client.get(url)
    assert response.status_code == 200
    assert response.context['cl'].list_per_page == (500 if model == 'candidateprofile' else 50)
    assert b'target="_blank"' in response.content
    data = {'form-TOTAL_FORMS': 1, 'form-INITIAL_FORMS': 1,
            'form-MAX_NUM_FORMS': 1000, 'form-0-id': obj.pk, '_save': 'Save'}
    data.update({f'form-0-{k}': v for k, v in values.items()})
    response = client.post(url, data)
    assert response.status_code == 302, response.context.get('cl').formset.errors
    obj.refresh_from_db()
    for field, value in values.items():
        assert getattr(obj, field) == value
    from django.contrib.admin.models import LogEntry
    assert LogEntry.objects.filter(object_id=str(obj.pk), user__username='sheet-staff').exists()


def test_view_only_staff_cannot_save_review(settings):
    client = staff_client(settings, 'candidateprofile', change=False)
    obj = CandidateProfile.objects.create(profile_status="submitted", user=User.objects.create_user('person'))
    url = reverse('admin:talent_candidateprofile_changelist')
    assert b'form-0-screening_status' not in client.get(url).content
    response = client.post(url, {'_save': 'Save', 'form-TOTAL_FORMS': 1,
        'form-INITIAL_FORMS': 1, 'form-0-id': obj.pk, 'form-0-screening_status': 'rejected'})
    assert response.status_code == 403
    obj.refresh_from_db()
    assert obj.screening_status == 'new'


def test_notice_is_exact_and_removed_choices_invalid():
    p = CandidateProfile.objects.create(profile_status="submitted", user=User.objects.create_user('person'),
                                       notice_period_days=15)
    qs = CandidateProfile.objects.all()
    assert list(CandidateFilterForm({'notice': '15'}).filter_queryset(qs)) == [p]
    assert not CandidateFilterForm({'notice': '30'}).filter_queryset(qs).exists()
    assert not CandidateFilterForm({'notice': '90plus'}).is_valid()


def test_repeat_careers_application_does_not_store_file_or_notify(client):
    from django.core.files.uploadedfile import SimpleUploadedFile
    from talent.models import EnquiryNotification
    CareerApplication.objects.create(email='person@example.test', position='Engineer')
    with patch('talent.career_views.validate_attachment', side_effect=lambda f, **kw: f), \
         patch('talent.career_views.store_private_upload') as store:
        response = client.post('/api/v1/careers/applications/', {
            'position': ' engineer ', 'name': 'Person', 'email': 'PERSON@example.test',
            'phone': '9876543210', 'linkedin': 'https://linkedin.com/in/person',
            'current_ctc': '10', 'expected_ctc': '20', 'motivation': 'Interested',
            'resume': SimpleUploadedFile('resume.pdf', b'%PDF-1.4 synthetic'),
        }, format='multipart')
    assert response.status_code == 400
    assert CareerApplication.objects.count() == 1
    assert not EnquiryNotification.objects.exists()
    store.assert_not_called()


def test_careers_viewer_cannot_see_profile_only_data(settings):
    client = staff_client(settings, 'careerapplication', change=False)
    profile = CandidateProfile.objects.create(profile_status="submitted", user=User.objects.create_user('person'),
        email='person@example.test', current_company='Restricted profile company')
    CareerApplication.objects.create(email=profile.email, name='Person')
    url = reverse('admin:talent_careerapplication_changelist')
    assert b'Restricted profile company' not in client.get(url).content
    user = User.objects.get(username='sheet-staff')
    user.user_permissions.add(Permission.objects.get(codename='view_candidateprofile'))
    assert b'Restricted profile company' in client.get(url).content


def test_name_opens_latest_authorized_resume_directly(settings):
    from talent.models import Resume
    client = staff_client(settings, 'candidateprofile')
    user = User.objects.get(username='sheet-staff')
    user.user_permissions.add(*Permission.objects.filter(
        codename__in=['view_resume', 'download_candidate_resume']))
    profile = CandidateProfile.objects.create(profile_status="submitted", user=User.objects.create_user('person'))
    resume = Resume.objects.create(candidate=profile, original_name='resume.pdf',
        file='synthetic.pdf', scan_status='clean', processing_status='completed')
    url = reverse('admin:talent_candidateprofile_resumes', args=[profile.pk]) + '?open=1'
    response = client.get(url)
    assert response.status_code == 302
    assert response.url == f'/workspace/resumes/{resume.pk}/private/?preview=1'
    resume.scan_status = 'infected'
    resume.save(update_fields=['scan_status'])
    assert client.get(url).status_code == 404


def test_column_filters_combine_preserve_and_clear(settings):
    from django.utils import timezone
    client = staff_client(settings, 'candidateprofile')
    match = CandidateProfile.objects.create(profile_status="submitted", user=User.objects.create_user('match'),
        full_name='Asha Review', email='asha@example.test', current_company='Enter Labs',
        headline='Backend Engineer', recruiter_comments='Called today',
        change_reason='Phone screening', screening_status='shortlisted',
        submitted_at=timezone.now())
    CandidateProfile.objects.create(profile_status="submitted", user=User.objects.create_user('excluded'),
                                   full_name='Asha Other', screening_status='new')
    params = {'sheet_name': 'asha', 'sheet_company': 'enter', 'sheet_designation': 'backend',
              'sheet_comments': 'called', 'sheet_reason': 'screening',
              'sheet_status': 'shortlisted', 'sheet_contact': 'asha@',
              'sheet_date_from': timezone.localdate().isoformat()}
    response = client.get(reverse('admin:talent_candidateprofile_changelist'), params)
    assert response.status_code == 200
    assert list(response.context['cl'].result_list) == [match]
    assert ('sheet_status', 'shortlisted') in response.context['candidate_sidebar_preserved']
    chips = response.context['candidate_applied_chips']
    status_chip = next(chip for chip in chips if chip['label'] == 'Screening: Shortlisted')
    assert 'sheet_status=' not in status_chip['url']
    assert 'sheet_name=asha' in status_chip['url']
    assert 'sheet_' not in response.context['candidate_filter_clear']
    assert b'column_filters.js' not in response.content
    assert b'id="enter-candidate-filter-btn"' in response.content


def test_careers_column_filters_use_application_values_without_profile_access():
    from talent.candidate_admin_filters import CandidateFilterForm
    obj = CareerApplication.objects.create(name='Asha Review', email='asha@example.test',
        position='Engineer', current_ctc='12.50', expected_ctc='20',
        internal_note='Called today', change_reason='Phone screening', review_status='shortlisted')
    CareerApplication.objects.create(name='Other', current_ctc='Not collected')
    form = CandidateFilterForm({'sheet_name': 'asha', 'sheet_contact': 'asha@',
        'sheet_comments': 'called', 'sheet_reason': 'screening', 'sheet_status': 'shortlisted',
        'sheet_job': 'engineer', 'ctc_kind': 'current', 'min_ctc': '12.5', 'max_ctc': '12.5'})
    assert list(form.filter_careers_queryset(CareerApplication.objects.all(),
                                           can_view_profiles=False)) == [obj]
    form = CandidateFilterForm({'ctc_kind': 'expected', 'min_ctc': '20', 'max_ctc': '20'})
    assert list(form.filter_careers_queryset(CareerApplication.objects.all(),
                                           can_view_profiles=False)) == [obj]


@pytest.mark.parametrize('params', [{'sheet_status': 'invalid'},
    {'sheet_date_from': '2026-12-12', 'sheet_date_to': '2026-12-11'},
    {'sheet_date_from': 'invalid'}])
def test_invalid_column_filters_fail_closed(params):
    form = CandidateFilterForm(params)
    assert not form.is_valid()
    assert not form.filter_queryset(CandidateProfile.objects.all()).exists()
    assert not form.filter_careers_queryset(CareerApplication.objects.all(),
                                           can_view_profiles=True).exists()


def test_profile_status_is_only_visible_and_filterable_by_superusers(settings):
    client = staff_client(settings, 'candidateprofile')
    profile = CandidateProfile.objects.create(user=User.objects.create_user('person'),
        full_name='Status Review', profile_status='submitted')
    url = reverse('admin:talent_candidateprofile_changelist')
    response = client.get(url)
    assert b'column-profile_status' not in response.content
    assert b'sidebar_profile_status__exact' not in response.content
    assert b'column-screening_status' in response.content
    detail = reverse('admin:talent_candidateprofile_change', args=[profile.pk])
    assert b'Profile status:' not in client.get(detail).content
    assert client.get(url, {'profile_status__exact': 'submitted'}).status_code == 403
    user = User.objects.get(username='sheet-staff')
    user.is_superuser = True
    user.save(update_fields=['is_superuser'])
    response = client.get(url, {'profile_status__exact': 'submitted'})
    assert response.status_code == 200
    assert b'column-profile_status' in response.content
    assert b'sidebar_profile_status__exact' in response.content
    assert list(response.context['cl'].result_list) == [profile]
    assert b'Profile status:' in client.get(detail).content


def test_careers_recruiters_cannot_filter_private_profile_status(settings):
    client = staff_client(settings, 'careerapplication')
    url = reverse('admin:talent_careerapplication_changelist')
    assert b'sidebar_profile_status__exact' not in client.get(url).content
    assert client.get(url, {'profile_status__exact': 'draft'}).status_code == 403
