import pytest
from django.contrib.auth.models import User
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from talent.models import CandidateProfile, Resume

pytestmark = pytest.mark.django_db


def test_current_city_required_and_preferred_locations_preserved(client, settings):
    settings.LEGAL_CONTENT_APPROVED = False
    settings.LEGAL_WORKFLOW_PREVIEW = False
    user = User.objects.create_user("location-candidate")
    profile = CandidateProfile.objects.create(
        user=user, email_verified_at=timezone.now(), phone="9876543210",
        total_experience=5, current_salary_lpa=20, expected_salary_lpa=25,
        notice_period_days=30, location="", current_company="Example Ltd",
    )
    Resume.objects.create(candidate=profile, file="synthetic.pdf", original_name="synthetic.pdf",
                          processing_status="completed", scan_status="clean")
    client.force_authenticate(user)
    endpoint = "/api/v1/candidate/profile/submit/"
    response = client.post(endpoint, {"consent": True}, format="json")
    assert response.status_code == 400
    assert "location" in [item["field"] for item in response.data["missing_fields"]]
    response = client.patch("/api/v1/candidate/profile/", {
        "location": "Pune", "career_preferences": {"preferred_locations": ["Mumbai", " Pune ", "Hyderabad"]},
    }, format="json")
    assert response.status_code == 200, response.data
    profile.refresh_from_db()
    assert profile.career_preferences["preferred_locations"] == ["Mumbai", "Pune", "Hyderabad"]
    user.refresh_from_db()  # force_authenticate reuses this User across requests.
    submitted = client.post(endpoint, {"consent": True}, format="json")
    assert submitted.status_code == 200, submitted.data
    profile.refresh_from_db()
    assert profile.career_preferences["preferred_locations"] == ["Mumbai", "Pune", "Hyderabad"]
    assert profile.location == "Pune"
    response = client.patch("/api/v1/candidate/profile/", {
        "career_preferences": {"preferred_locations": [" "]},
    }, format="json")
    assert response.status_code == 400


def test_admin_only_shows_application_location_and_no_resume_fallback(settings):
    settings.STORAGES = {**settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}
    candidate = CandidateProfile.objects.create(user=User.objects.create_user("location-review"),
        full_name="Location Review", location="Resume City",
        career_preferences={"preferred_locations": ["Mumbai", "Pune"]})
    admin = User.objects.create_superuser("location-admin", password="synthetic-pass")
    client = Client()
    client.force_login(admin)
    url = reverse("admin:talent_candidateprofile_change", args=[candidate.pk])
    html = client.get(url).content.decode()
    assert html.count("Resume City") == 1
    assert "Mumbai, Pune" not in html
    listing = client.get(reverse("admin:talent_candidateprofile_changelist")).content.decode()
    assert "Resume City" in listing
    candidate.career_preferences = {}
    candidate.save()
    html = client.get(url).content.decode()
    assert "Not provided" not in html and "Resume City" in html
