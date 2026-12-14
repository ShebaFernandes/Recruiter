import pytest
from django.contrib.auth.models import User
from django.utils import timezone
from talent.models import CandidateProfile, Resume

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "network,existing,expected",
    [
        (True, "", "Not specified"),
        (True, "Backend Engineer", "Backend Engineer"),
        (False, "", ""),
    ],
)
def test_submission_without_role_preserves_network_path(
    client, settings, network, existing, expected
):
    settings.LEGAL_CONTENT_APPROVED = False
    settings.LEGAL_WORKFLOW_PREVIEW = False
    user = User.objects.create_user("synthetic-network-candidate")
    profile = CandidateProfile.objects.create(
        user=user,
        email_verified_at=timezone.now(),
        phone="9876543210",
        total_experience=5,
        current_salary_lpa=20,
        expected_salary_lpa=25,
        notice_period_days=30,
        talent_network_role=existing, current_company="Example Ltd", location="Bengaluru",
        career_preferences={"preferred_locations": ["Bengaluru"]},
    )
    Resume.objects.create(
        candidate=profile,
        file="synthetic.pdf",
        original_name="synthetic.pdf",
        scan_status="clean",
        processing_status="completed",
    )
    client.force_authenticate(user)
    response = client.post(
        "/api/v1/candidate/profile/submit/",
        {"consent": True, "talent_network": network},
        format="json",
    )
    assert response.status_code == 200, response.data
    profile.refresh_from_db()
    assert profile.profile_status == CandidateProfile.ProfileStatus.SUBMITTED
    assert profile.talent_network_role == expected
    assert not profile.career_preferences.get("desired_role")
