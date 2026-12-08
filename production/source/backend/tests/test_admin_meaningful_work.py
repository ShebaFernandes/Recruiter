import pytest
from django.contrib.auth.models import Permission, User
from django.test import Client
from django.urls import reverse
from talent.models import CandidateProfile

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize('allowed', [False, True])
def test_saved_answer_visible_only_to_authorized_staff(settings, allowed):
    settings.STORAGES = {
        **settings.STORAGES,
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    }
    candidate = CandidateProfile.objects.create(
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
