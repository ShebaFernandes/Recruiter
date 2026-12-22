import json

import pytest
from django.contrib.auth.models import User
from django.test import Client
from django.urls import reverse
from talent.models import CandidateProfile, StaffMembership
from talent.staff_team import assign_role

pytestmark = pytest.mark.django_db


@pytest.fixture
def workspace(settings):
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    owner = User.objects.create_superuser(
        "workspace-owner", "owner@example.test", "FixturePass!7361"
    )
    manager = User.objects.create_user(
        "workspace-manager", email="manager@example.test", password="FixturePass!7361"
    )
    member = User.objects.create_user(
        "workspace-member", email="member@example.test", password="FixturePass!7361"
    )
    assign_role(owner, manager, "admin", owner)
    membership = assign_role(manager, member, "member", manager)
    membership.sections = ["candidates", "careers"]
    membership.save(update_fields=["sections"])
    assign_role(manager, member, "member", manager)
    submitted = CandidateProfile.objects.create(
        user=User.objects.create_user("submitted-person"),
        full_name="Shared Submitted",
        profile_status="submitted",
    )
    draft = CandidateProfile.objects.create(
        user=User.objects.create_user("draft-person"),
        full_name="Private Draft",
        profile_status="draft",
    )
    return owner, manager, member, submitted, draft


def signed_in(user):
    client = Client()
    client.force_login(user)
    return client


@pytest.mark.parametrize("index", [1, 2])
def test_staff_workspace_reuses_permissions_and_keeps_links_in_workspace(workspace, index):
    owner, manager, member, submitted, draft = workspace
    client = signed_in(workspace[index])
    response = client.get("/workspace/candidates/")
    assert response.status_code == 200
    assert b"Shared Submitted" in response.content
    assert b"Private Draft" not in response.content
    assert b"column-submission_or_import_date" not in response.content
    assert b'href="/workspace/team/"' in response.content
    assert b'href="/workspace/candidates/"' in response.content
    assert b'href="/admin/' not in response.content
    assert b'action="/admin/' not in response.content
    assert (
        client.get(
            "/workspace/candidates/" + str(draft.pk) + "/sheet-cell/",
            {"column": "recruiter_comments"},
        ).status_code
        == 404
    )
    endpoint = "/workspace/candidates/" + str(submitted.pk) + "/sheet-cell/"
    data = client.get(endpoint, {"column": "recruiter_comments"}).json()
    response = client.post(
        endpoint,
        data=json.dumps(
            {"column": "recruiter_comments", "value": "Workspace note", "version": data["version"]}
        ),
        content_type="application/json",
    )
    assert response.status_code == 200
    submitted.refresh_from_db()
    assert submitted.recruiter_comments == "Workspace note"


@pytest.mark.parametrize("index", [1, 2])
def test_admin_entrance_is_superadmin_only(workspace, index):
    client = signed_in(workspace[index])
    response = client.get("/admin/")
    assert response.status_code == 302 and response.url == "/workspace/"
    response = client.get("/admin/talent/candidateprofile/")
    assert response.status_code == 302 and response.url == "/workspace/candidates/"
    assert client.post("/admin/team/", {"action": "delete", "member": "1"}).status_code == 403
    assert client.get("/admin/auth/user/").status_code == 403
    assert client.get("/admin/website-analytics/").status_code == 403
    assert client.get("/workspace/auth/user/").status_code == 404
    assert client.get("/workspace/website-analytics/").status_code == 404


def test_workspace_root_landing_and_revocation(workspace):
    owner, manager, member, submitted, draft = workspace
    membership = StaffMembership.objects.get(user=member)
    client = signed_in(member)
    assert client.get("/workspace/").url == "/workspace/candidates/"
    membership.sections = ["careers"]
    membership.save(update_fields=["sections"])
    assign_role(manager, member, "member", manager)
    assert client.get("/workspace/").url == "/workspace/career-applications/"
    assert client.get("/workspace/candidates/").status_code == 403
    assert client.get("/workspace/career-applications/").status_code == 200
    membership.sections = []
    membership.save(update_fields=["sections"])
    assign_role(manager, member, "member", manager)
    assert client.get("/workspace/").url == "/workspace/team/"
    assert client.get("/workspace/career-applications/").status_code == 403
    assert client.get("/workspace/account/").status_code == 200


def test_superadmin_remains_in_admin(workspace):
    client = signed_in(workspace[0])
    assert client.get("/workspace/candidates/").url == "/admin/talent/candidateprofile/"
    response = client.get(reverse("admin:talent_candidateprofile_changelist"))
    assert response.status_code == 200
    assert b"Private Draft" in response.content


def test_workspace_login_logout_and_csrf(workspace):
    client = Client()
    response = client.get("/workspace/candidates/")
    assert response.status_code == 302
    assert response.url.startswith("/workspace/login/?next=")
    response = client.post(
        "/workspace/login/?next=/workspace/candidates/",
        {
            "username": workspace[2].username,
            "password": "FixturePass!7361",
            "next": "/workspace/candidates/",
        },
    )
    assert response.status_code == 302 and response.url == "/workspace/candidates/"
    assert client.get(response.url).status_code == 200
    assert client.post("/workspace/logout/").status_code == 200
    assert client.get("/workspace/candidates/").status_code == 302
    csrf = Client(enforce_csrf_checks=True)
    csrf.force_login(workspace[1])
    assert csrf.post("/workspace/team/", {"action": "add"}).status_code == 403



def test_company_enquiries_section_is_empty_and_preserves_records(workspace):
    from talent.models import HiringEnquiry
    from talent.staff_sections import SECTION_LABELS

    record = HiringEnquiry.objects.create(
        kind='hire', company='Hidden company', full_name='Hidden contact',
        work_email='hidden@example.test',
    )
    assert 'company' in SECTION_LABELS
    for user in workspace[:2]:
        client = signed_in(user)
        path = '/admin/talent/hiringenquiry/' if user.is_superuser else '/workspace/company-enquiries/'
        response = client.get(path)
        assert response.status_code == 200
        assert response.context['cl'].result_count == 0
        assert b'Hidden company' not in response.content
        assert b'Company Enquiries' in response.content
    assert HiringEnquiry.objects.filter(pk=record.pk).exists()
