from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from talent.career_views import CareerApplicationSerializer
from talent.models import CandidateProfile, CareerApplication
from talent.serializers import CandidateProfileSerializer


def payload():
    return {
        'name': 'Synthetic Applicant', 'email': 'synthetic@example.test',
        'phone': '9876543210', 'linkedin': 'https://linkedin.com/in/synthetic',
        'position': 'Synthetic role', 'current_company': 'Example Ltd',
        'current_location': 'Pune', 'total_experience': '0', 'notice_period_days': '0',
        'current_ctc': '0', 'expected_ctc': '10', 'motivation': 'Build useful tools',
        'resume': SimpleUploadedFile('synthetic.pdf', b'%PDF-1.4 synthetic'),
    }


@pytest.mark.parametrize('field', [
    'current_company', 'current_location', 'total_experience', 'notice_period_days',
    'name', 'email', 'phone', 'linkedin', 'current_ctc', 'expected_ctc', 'motivation', 'resume',
])
def test_career_details_are_required(field):
    data = payload()
    del data[field]
    serializer = CareerApplicationSerializer(data=data)
    assert not serializer.is_valid()
    assert field in serializer.errors


@pytest.mark.parametrize('city', ['Pune, Mumbai', 'Pune; Mumbai', 'Pune\nMumbai', ' '])
def test_career_location_is_one_city(city):
    data = payload()
    data['current_location'] = city
    serializer = CareerApplicationSerializer(data=data)
    assert not serializer.is_valid()
    assert 'current_location' in serializer.errors


@pytest.mark.django_db
def test_career_details_persist_and_repeat_does_not_store_again():
    with patch('talent.career_views.validate_attachment', side_effect=lambda f, **kw: f), \
         patch('talent.career_views.store_private_upload', return_value='career-applications/synthetic.pdf') as store, \
         patch('talent.submission_receipts.acknowledge'):
        client = APIClient()
        response = client.post('/api/v1/careers/applications/', payload(), format='multipart')
        assert response.status_code == 201, response.data
        row = CareerApplication.objects.get(pk=response.data['id'])
        assert row.current_company == 'Example Ltd'
        assert row.current_location == 'Pune'
        assert row.total_experience == 0
        assert row.notice_period_days == 0
        assert client.post('/api/v1/careers/applications/', payload(), format='multipart').status_code == 400
        assert store.call_count == 1
        assert CareerApplication.objects.count() == 1


@pytest.mark.django_db
def test_candidate_submission_requires_company_and_current_city(django_user_model):
    profile = CandidateProfile.objects.create(user=django_user_model.objects.create_user('synthetic'),
        career_preferences={'preferred_locations': ['Mumbai', 'Pune']})
    fields = {item['field'] for item in CandidateProfileSerializer()._submission_missing(profile)}
    assert {'current_company', 'location'} <= fields
    profile.current_company = 'Example Ltd'
    profile.location = 'Pune'
    fields = {item['field'] for item in CandidateProfileSerializer()._submission_missing(profile)}
    assert 'current_company' not in fields and 'location' not in fields
    assert profile.career_preferences['preferred_locations'] == ['Mumbai', 'Pune']


@pytest.mark.django_db
def test_career_sheet_shows_and_edits_own_details_without_candidate_profile(settings, django_user_model):
    from django.urls import reverse
    from django.test import Client
    settings.STORAGES = {**settings.STORAGES,
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}}
    row = CareerApplication.objects.create(name='Synthetic Applicant', email='synthetic@example.test',
        current_company='Example Ltd', current_location='Pune', total_experience=0, notice_period_days=0)
    user = django_user_model.objects.create_superuser('synthetic-owner', password='synthetic-only')
    client = Client()
    client.force_login(user)
    html = client.get(reverse('admin:talent_careerapplication_changelist')).content.decode()
    for value in ['Example Ltd', 'Pune', '0 years', 'Immediately available']:
        assert value in html
    path = reverse('admin:talent_careerapplication_sheet_cell', args=[row.pk])
    for column, value in [('company_display', 'Updated Ltd'), ('application_locations', 'Chennai'),
                          ('experience_display', '2.5'), ('notice_display', '15')]:
        cell = client.get(path, {'column': column})
        assert cell.status_code == 200
        response = client.post(path, {'column': column, 'value': value,
                               'version': cell.json()['version']}, content_type='application/json')
        assert response.status_code == 200, response.content
    row.refresh_from_db()
    assert row.current_company == 'Updated Ltd' and row.current_location == 'Chennai'
    assert str(row.total_experience) == '2.5' and row.notice_period_days == 15
