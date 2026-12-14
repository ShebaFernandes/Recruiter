import pytest
from django.contrib.auth.models import Permission, User
from tests.workspace_client import WorkspaceClient as Client
from django.urls import reverse
from talent.models import CandidateProfile

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize('allowed', [False, True])
def test_saved_answer_visible_only_to_authorized_staff(settings, allowed):
    settings.STORAGES = {
        **settings.STORAGES,
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    }
    candidate = CandidateProfile.objects.create(profile_status="submitted", 
        user=User.objects.create_user('synthetic-candidate'),
        full_name='Synthetic Candidate',
        meaningful_work='Built a platform.\n<script>private answer</script>',
    )
    staff = User.objects.create_user('synthetic-staff', is_staff=True)
    staff.user_permissions.add(Permission.objects.get(codename='view_candidateprofile'))
    if allowed:
        staff.user_permissions.add(Permission.objects.get(codename='view_private_career_preferences'))
    client = Client()
    client.force_login(staff)
    response = client.get(reverse('admin:talent_candidateprofile_change', args=[candidate.pk]))
    assert response.status_code == 200
    html = response.content.decode()
    if allowed:
        assert 'What is the most meaningful thing' in html
        assert 'Built a platform.' in html
        assert '&lt;script&gt;private answer&lt;/script&gt;' in html
        assert '<script>private answer</script>' not in html
        fieldsets = list(response.context['adminform'])
        answer_group = next(group for group in fieldsets if group.name == "Candidate's answer")
        assert 'collapse' not in answer_group.classes
        assert html.index('Built a platform.') < html.index('Profile and Career Journey')
        assert html.count('Built a platform.') == 1
    else:
        assert 'Built a platform.' not in html
        assert 'meaningful_work_answer' not in html
    candidate.refresh_from_db()
    assert candidate.meaningful_work == 'Built a platform.\n<script>private answer</script>'


def test_candidate_form_values_are_clear_and_zero_values_are_preserved(settings):
    from decimal import Decimal

    settings.STORAGES = {
        **settings.STORAGES,
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    }
    candidate = CandidateProfile.objects.create(profile_status="submitted", 
        user=User.objects.create_user('form-candidate', email='login@example.test'),
        location='Bengaluru', full_name='Form Candidate', email='submitted@example.test', phone='9876543210',
        total_experience=0, experience_provenance='candidate_claim',
        current_salary_lpa=Decimal('0'), expected_salary_lpa=Decimal('12.5'),
        notice_period_days=0, work_preferences=['Remote', 'Hybrid'],
        skills=['Python', 'SQL'], education=['B.Tech'],
        career_preferences={
            'preferred_locations': ['Bengaluru', 'Mumbai'],
            'availability': 'Actively looking', 'desired_role': '<script>Private role</script>',
            'share_search_preferences': False,
        },
    )
    client = Client()
    client.force_login(User.objects.create_superuser('form-admin', password='synthetic-pass'))
    response = client.get(reverse('admin:talent_candidateprofile_change', args=[candidate.pk]))
    assert response.status_code == 200
    html = response.content.decode()
    for value in ['submitted@example.test', '0 years', '0 LPA', '12.5 LPA',
                  'Immediately available', 'Remote, Hybrid', 'Python, SQL',
                  'Bengaluru', 'Current location:', 'Actively looking']:
        assert value in html
    assert '&lt;script&gt;Private role&lt;/script&gt;' in html
    assert '<script>Private role</script>' not in html
    groups = list(response.context['adminform'])
    system = next(group for group in groups if group.name == 'System and consent records')
    assert 'collapse' in system.classes
    fields = {
        name for _, opts in response.context['adminform'].fieldsets for name in opts['fields']
    }
    assert 'headline' not in fields and 'summary' not in fields
    assert 'meaningful_work_answer' not in fields and 'career_preferences' not in fields
    assert 'preferences_display' in fields
    staff = User.objects.create_user('limited-form-admin', is_staff=True)
    staff.user_permissions.add(Permission.objects.get(codename='view_candidateprofile'))
    client.force_login(staff)
    limited = client.get(reverse('admin:talent_candidateprofile_change', args=[candidate.pk]))
    assert limited.status_code == 200
    assert b'Private role' not in limited.content and b'Bengaluru' in limited.content
    candidate.refresh_from_db()
    assert candidate.email == 'submitted@example.test'
    assert candidate.career_preferences['preferred_locations'] == ['Bengaluru', 'Mumbai']
