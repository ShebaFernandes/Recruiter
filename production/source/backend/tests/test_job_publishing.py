import copy

import pytest
from django.contrib.auth.models import User
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient
from talent.candidate_discovery import catalog, source_catalog
from talent.job_publishing import JobForm, save_job
from talent.models import (
    CandidateProfile,
    OpportunityApplication,
    OpportunityPosting,
    OpportunityPublicationEvent,
    Resume,
)
from talent.opportunity_catalog import opportunity_title

from tests.test_staff_team import client_for
from tests.test_staff_team import team as team

pytestmark = pytest.mark.django_db


def details(version=0):
    return dict(
        title="Consumer Product Manager",
        salary="70 LPA",
        location="Bengaluru",
        experience="7+ Years",
        mode="WFO",
        category="Product & Design",
        industry="Gaming",
        description="Build and scale consumer products.",
        skills="B2C Product Management · SQL\nA/B Testing",
        standout="Consumer scale.",
        mismatch="Enterprise-only profiles.",
        interviews="Funnels\nRetention",
        expect="- Products you built.\n- Growth experiments.",
        techEnvironment="Mixpanel",
        version=version,
    )


def submit(user, intent="save", row=None, data=None):
    url = (
        reverse("admin:enter_job_edit", args=[row.reference])
        if row
        else reverse("admin:enter_job_add")
    )
    return client_for(user).post(
        url, {**(data or details(row.version if row else 0)), "intent": intent}
    )


@pytest.mark.parametrize("actor_index", [0, 1])
def test_admin_create_preview_publish_and_draft_isolation(team, mailoutbox, actor_index):
    user = team[actor_index]
    original = copy.deepcopy(source_catalog())
    assert len(original) == 54
    assert submit(user).status_code == 302
    row = OpportunityPosting.objects.get()
    reference = row.reference
    assert reference.startswith("job-") and len(reference) <= 100
    assert row.state == "draft" and row.published is None
    assert row.draft["skills"] == ["B2C Product Management", "SQL", "A/B Testing"]
    assert row.draft["expect"] == ["Products you built.", "Growth experiments."]
    assert Client().get("/api/v1/opportunities/published/").json() == {"jobs": []}
    preview = client_for(user).get(f"/api/v1/opportunities/preview/{reference}/")
    assert preview.status_code == 200 and preview.json()["job"]["id"] == reference
    assert "no-store" in preview["Cache-Control"]
    assert submit(user, "preview", row).status_code == 302
    row.refresh_from_db()
    assert row.published is None
    assert submit(user, "publish", row).status_code == 302
    row.refresh_from_db()
    public = Client().get("/api/v1/opportunities/published/").json()["jobs"]
    assert public == [{**row.published, "id": reference}]
    assert opportunity_title(reference) == row.draft["title"]
    assert len(catalog()) == 55 and source_catalog() == original
    published = copy.deepcopy(row.published)
    data = details(row.version)
    data["title"] = "Unpublished edit"
    assert submit(user, "save", row, data).status_code == 302
    row.refresh_from_db()
    assert row.reference == reference and row.published == published
    assert (
        Client().get("/api/v1/opportunities/published/").json()["jobs"][0]["title"]
        == published["title"]
    )
    assert OpportunityPublicationEvent.objects.filter(posting=row).count() == 4
    assert not mailoutbox


@pytest.mark.parametrize("actor_kind", ["member", "candidate", "anonymous", "inactive"])
def test_publish_and_preview_require_active_admin(team, actor_kind):
    owner, _, _, member = team
    assert submit(owner).status_code == 302
    row = OpportunityPosting.objects.get()
    user = (
        member
        if actor_kind == "member"
        else User.objects.create_user(
            actor_kind, is_staff=actor_kind == "inactive", is_active=actor_kind != "inactive"
        )
    )
    c = client_for(user) if actor_kind != "anonymous" else Client()
    for endpoint in [
        reverse("admin:enter_jobs"),
        reverse("admin:enter_job_add"),
        reverse("admin:enter_job_edit", args=[row.reference]),
    ]:
        assert c.get(endpoint).status_code in (302, 403)
        assert c.post(endpoint, {**details(row.version), "intent": "publish"}).status_code in (
            302,
            403,
        )
    assert c.get(f"/api/v1/opportunities/preview/{row.reference}/").status_code == 403
    row.refresh_from_db()
    assert row.state == "draft" and row.published is None


def test_incomplete_publish_draft_and_stale_writes(team):
    owner, *_ = team
    data = details()
    data["description"] = ""
    response = submit(owner, "publish", data=data)
    assert response.status_code == 200
    assert b"Complete this field before publishing" in response.content
    assert not OpportunityPosting.objects.exists()
    assert submit(owner, data=data).status_code == 302
    row = OpportunityPosting.objects.get()
    stale = details(row.version)
    assert submit(owner, row=row).status_code == 302
    row.refresh_from_db()
    response = submit(owner, "publish", row, stale)
    assert response.status_code == 200 and b"another tab" in response.content
    row.refresh_from_db()
    assert row.published is None
    assert OpportunityPublicationEvent.objects.count() == 2


def test_csrf_get_and_bad_intents_never_publish(team):
    owner, *_ = team
    c = Client(enforce_csrf_checks=True)
    c.force_login(owner)
    url = reverse("admin:enter_job_add")
    assert c.post(url, {**details(), "intent": "publish"}).status_code == 403
    assert c.get(url + "?intent=publish").status_code == 200
    assert not OpportunityPosting.objects.exists()
    assert submit(owner, "delete").status_code == 200
    assert not OpportunityPosting.objects.exists()


def test_actor_authority_is_rechecked_under_lock(team):
    _, manager, *_ = team
    form = JobForm(details())
    assert form.is_valid()
    manager.staff_membership.delete()
    from django.core.exceptions import PermissionDenied

    with pytest.raises(PermissionDenied):
        save_job(manager, form, "publish")
    assert not OpportunityPosting.objects.exists()


def test_published_job_accepts_application_and_close_preserves_it(team):
    owner, *_ = team
    assert submit(owner, "publish").status_code == 302
    row = OpportunityPosting.objects.get()
    user = User.objects.create_user("new-job-applicant")
    profile = CandidateProfile.objects.create(
        user=user,
        phone="9876543210",
        email_verified_at=timezone.now(),
        current_company="Example",
        location="Bengaluru",
        profile_status="submitted",
        career_preferences={"preferred_locations": ["Bengaluru"]},
    )
    Resume.objects.create(
        candidate=profile,
        file="synthetic.docx",
        original_name="synthetic.docx",
        scan_status="clean",
        processing_status="completed",
    )
    c = APIClient()
    c.force_authenticate(user)
    body = {"opportunity_id": row.reference, "note": "Interested"}
    assert c.post("/api/v1/opportunities/applications/", body, format="json").status_code == 201
    application = OpportunityApplication.objects.get()
    protected = list(OpportunityApplication.objects.values())
    assert c.post("/api/v1/opportunities/applications/", body, format="json").status_code == 200
    assert submit(owner, "close", row).status_code == 302
    row.refresh_from_db()
    assert row.state == "closed"
    assert Client().get("/api/v1/opportunities/published/").json() == {"jobs": []}
    assert c.post("/api/v1/opportunities/applications/", body, format="json").status_code == 400
    assert list(OpportunityApplication.objects.values()) == protected
    assert application.opportunity_id == row.reference
    assert opportunity_title(row.reference) == row.published["title"]
    assert len(source_catalog()) == 54


def test_google_login_accepts_published_managed_job_only(team):
    from talent.google_oauth import destination

    owner, *_ = team
    submit(owner)
    row = OpportunityPosting.objects.get()
    path = f"/opportunities/{row.reference}?apply=1"
    assert destination(path) == "/"
    submit(owner, "publish", row)
    row.refresh_from_db()
    assert destination(path) == f"/opportunities?role={row.reference}&apply=1"
    assert destination(f"/opportunities?role={row.reference}&apply=1").endswith("&apply=1")
    submit(owner, "close", row)
    assert destination(path) == "/"


def test_existing_source_applications_and_profiles_survive_job_management(team):
    owner, *_ = team
    user = User.objects.create_user("existing-catalog-applicant")
    profile = CandidateProfile.objects.create(user=user, full_name="Existing candidate")
    OpportunityApplication.objects.create(
        candidate=profile,
        opportunity_id="senior-product-manager",
        note="Keep my application exactly as submitted",
    )
    before_profiles = list(CandidateProfile.objects.values())
    before_applications = list(OpportunityApplication.objects.values())
    before_jobs = source_catalog()
    submit(owner, "publish")
    row = OpportunityPosting.objects.get()
    update = details(row.version)
    update["title"] = "Changed draft"
    submit(owner, "save", row, update)
    row.refresh_from_db()
    submit(owner, "close", row)
    assert list(CandidateProfile.objects.values()) == before_profiles
    assert list(OpportunityApplication.objects.values()) == before_applications
    assert source_catalog() == before_jobs and len(before_jobs) == 54
