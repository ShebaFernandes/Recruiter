import pytest
from django.contrib.auth.models import User
from django.utils import timezone
from talent import candidate_discovery as discovery
from talent.discovery_models import CandidateRoleAlert, CandidateRoleWatch
from talent.models import CandidateProfile, Resume

pytestmark = pytest.mark.django_db


def account(client, name='owner'):
    user = User.objects.create_user(username=name)
    profile = CandidateProfile.objects.create(user=user, email_verified_at=timezone.now(),
                                             skills=['Golang'], total_experience='5')
    client.force_authenticate(user)
    return profile


def test_discovery_requires_candidate(client):
    for path in ['recommendations', 'resume-feedback', 'role-watch']:
        assert client.get(f'/api/v1/candidate/{path}/').status_code in (401, 403)


def test_matching_uses_owner_and_explains_evidence(client):
    profile = account(client)
    Resume.objects.create(candidate=profile, file='synthetic.pdf',
                          processing_status='completed', scan_status='clean')
    result = client.get('/api/v1/candidate/recommendations/')
    assert result.status_code == 200
    backend = next(row for row in result.data['matches']
                   if row['opportunity_id'] == 'senior-backend-engineer')
    assert backend['relevant']
    assert 'go' in backend['reasons'][0]
    profile.skills = ['unrelated-specific-skill']
    profile.save()
    assert not any(row['relevant'] for row in client.get(
        '/api/v1/candidate/recommendations/').data['matches'])


def test_resume_feedback_waits_for_clean_processed_resume(client):
    profile = account(client)
    assert not client.get('/api/v1/candidate/resume-feedback/').data['ready']
    Resume.objects.create(candidate=profile, file='synthetic.docx', original_name='test.docx',
                          processing_status='completed', scan_status='clean')
    result = client.get('/api/v1/candidate/resume-feedback/').data
    assert result['ready']
    assert any('measurable' in value for value in result['suggestions'])


def test_alerts_baseline_new_jobs_dedup_and_ownership(client, monkeypatch):
    profile = account(client)
    profile.user.email = 'synthetic@example.com'
    profile.user.save()
    url = '/api/v1/candidate/role-watch/'
    assert client.put(url, {'enabled': True}, format='json').status_code == 400
    Resume.objects.create(candidate=profile, file='synthetic.docx', original_name='test.docx',
                          processing_status='completed', scan_status='clean')
    assert client.put(url, {'enabled': True}, format='json').data['enabled']
    baseline = len(client.get(url).data['alerts'])
    jobs = discovery.catalog()
    new = {**jobs[0], 'id': 'synthetic-new-role', 'skills': ['Golang'], 'experience': '4–6 years'}
    monkeypatch.setattr(discovery, 'catalog', lambda: [*jobs, new])
    from talent.role_alert_delivery import scan_publications
    scan_publications()
    assert len(client.get(url).data['alerts']) == baseline + 1
    assert len(client.get(url).data['alerts']) == baseline + 1
    assert CandidateRoleAlert.objects.filter(candidate=profile).count() == baseline + 1
    other = account(client, 'other')
    assert not client.get(url).data['alerts']
    assert CandidateRoleWatch.objects.get(candidate=other).enabled is False
    assert client.put(url, {'enabled': 'bad'}, format='json').status_code == 400


def test_catalog_matches_reviewed_publication():
    import json
    from pathlib import Path
    manifest = json.loads((Path(__file__).resolve().parents[2] /
                           'frontend/catalog/opportunity-publication.json').read_text())
    assert {r['id'] for r in discovery.catalog()} == {
        key for key, value in manifest['opportunities'].items()
        if value.get('approved') and value.get('published')
    }


def test_all_published_jobs_are_valid_application_choices():
    from talent.opportunity_catalog import OPPORTUNITY_TITLES
    from talent.opportunity_views import ApplicationSerializer
    for role in discovery.catalog():
        serializer = ApplicationSerializer(data={'opportunity_id': role['id']})
        assert serializer.is_valid(), serializer.errors
        assert OPPORTUNITY_TITLES[role['id']] == role['title']


def test_aliases_match_composite_requirements(client):
    profile = account(client)
    result = discovery.match_role({'id': 'synthetic', 'title': 'Developer',
                                  'skills': ['Python / Golang'], 'experience': '4+ years',
                                  'location': 'Remote', 'mode': 'Remote'}, profile)
    assert result['relevant']


def test_wfo_keeps_existing_on_site_matching_semantics():
    assert discovery.normal('WFO') == discovery.normal('Work from office') == 'on-site'
