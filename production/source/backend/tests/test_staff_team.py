import pytest
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from tests.workspace_client import WorkspaceClient as Client
from django.urls import reverse
from talent.models import StaffMembership
from talent.staff_team import assign_role

pytestmark = pytest.mark.django_db


@pytest.fixture
def team(settings):
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    owner = User.objects.create_superuser("owner", "owner@example.test", "FixturePass!7361")
    manager = User.objects.create_user("manager", email="manager@example.test")
    other = User.objects.create_user("other", email="other@example.test")
    assign_role(owner, manager, "admin", owner)
    assign_role(owner, other, "admin", owner)
    member = User.objects.create_user("member", email="member@example.test")
    membership = assign_role(manager, member, "member", manager)
    membership.sections = ["candidates", "careers"]
    membership.save(update_fields=["sections"])
    assign_role(manager, member, "member", manager)
    return owner, manager, other, member


def client_for(user):
    client = Client()
    client.force_login(user)
    return client


def test_hierarchy_and_sheet_access(team):
    owner, manager, other, member = team
    member.refresh_from_db()
    assert member.is_staff and not member.is_superuser
    assert member.staff_membership.assigned_by == manager
    assert member.has_perm("talent.change_candidateprofile")
    assert member.has_perm("talent.download_candidate_resume")
    assert not member.has_perm("auth.change_user")
    assert not manager.has_perm("auth.change_user")
    client = client_for(member)
    assert client.get(reverse("admin:talent_candidateprofile_changelist")).status_code == 200
    assert client.get(reverse("admin:talent_careerapplication_changelist")).status_code == 200


@pytest.mark.parametrize("operation", ["promote", "other_admin", "own_access", "other_member"])
def test_admin_cannot_escalate_or_manage_other_teams(team, operation):
    owner, manager, other, member = team
    if operation == "promote":
        target, role, assigned_by = member, "admin", owner
    elif operation == "other_admin":
        target, role, assigned_by = other, "member", manager
    elif operation == "own_access":
        target, role, assigned_by = manager, "member", manager
    else:
        target = User.objects.create_user("other-member")
        assign_role(other, target, "member", other)
        role, assigned_by = "member", manager
    with pytest.raises(PermissionDenied):
        assign_role(manager, target, role, assigned_by)


def test_member_directory_read_only_and_auth_routes_denied(team):
    owner, manager, other, member = team
    client = client_for(member)
    url = reverse("admin:enter_team")
    response = client.get(url)
    assert response.status_code == 200
    assert b"Member" in response.content
    assert b"+ Add member" not in response.content
    assert client.get(url, {"action": "add"}).status_code == 403
    assert (
        client.post(url, {"action": "edit", "member": member.staff_membership.pk}).status_code
        == 403
    )
    assert client.get(reverse("admin:auth_user_changelist")).status_code == 403
    assert client.get(reverse("admin:auth_group_changelist")).status_code == 403


def test_admin_creation_ignores_forged_privileges(team):
    owner, manager, other, member = team
    response = client_for(manager).post(
        reverse("admin:enter_team"),
        {
            "action": "add",
            "full_name": "New Recruiter",
            "email": "new@example.test",
            "password1": "FixturePass!7361",
            "password2": "FixturePass!7361",
            "is_active": "on",
            "role": "admin",
            "assigned_by": owner.pk,
            "is_superuser": "on",
            "groups": "1",
        },
    )
    assert response.status_code == 302
    created = User.objects.get(username="new@example.test")
    assert created.staff_membership.role == "member"
    assert created.staff_membership.assigned_by == manager
    assert not created.is_superuser
    assert created.has_perm("talent.view_candidateprofile")
    assert not created.has_perm("talent.view_careerapplication")
    assert not created.check_password("FixturePass!7361")
    from django.core import mail

    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["new@example.test"]
    assert "reset-password=" in mail.outbox[0].body


def test_other_team_hidden_from_admin_and_assign_superadmin_only(team):
    owner, manager, other, member = team
    another = User.objects.create_user("another")
    membership = assign_role(other, another, "member", other)
    client = client_for(manager)
    url = reverse("admin:enter_team")
    assert client.get(url, {"action": "edit", "member": membership.pk}).status_code == 404
    assert (
        client.post(
            url,
            {"action": "edit", "member": membership.pk, "full_name": "Changed", "is_active": "on"},
        ).status_code
        == 404
    )
    assert client.get(url, {"action": "assign"}).status_code == 403


def test_deactivation_and_reactivation(team):
    owner, manager, other, member = team
    client = client_for(owner)
    url = reverse("admin:enter_team")
    payload = {
        "action": "edit",
        "member": member.staff_membership.pk,
        "full_name": "Member",
        "role": "member",
        "assigned_by": manager.pk,
    }
    assert client.post(url, payload).status_code == 302
    member.refresh_from_db()
    assert not member.is_active
    assert b"member@example.test" in client.get(url, {"state": "inactive"}).content
    assert client.post(url, {**payload, "is_active": "on"}).status_code == 302
    member.refresh_from_db()
    assert member.is_active


def test_superadmin_protected_and_admin_must_reassign_members(team):
    owner, manager, other, member = team
    with pytest.raises(PermissionDenied):
        assign_role(owner, owner, "admin", owner)
    response = client_for(owner).post(
        reverse("admin:enter_team"),
        {
            "action": "edit",
            "member": manager.staff_membership.pk,
            "full_name": "Manager",
            "role": "member",
            "assigned_by": other.pk,
            "is_active": "on",
        },
    )
    assert response.status_code == 200
    assert b"Reassign this Admin" in response.content
    assert StaffMembership.objects.get(user=manager).role == "admin"


def test_csrf_and_legacy_staff_denied(team):
    owner, manager, other, member = team
    client = Client(enforce_csrf_checks=True)
    client.force_login(owner)
    assert client.post(reverse("admin:enter_team"), {"action": "add"}).status_code == 403
    candidate = User.objects.create_user("candidate")
    assert client_for(candidate).get(reverse("admin:enter_team")).status_code == 302
    legacy = User.objects.create_user("legacy", is_staff=True)
    assert client_for(legacy).get(reverse("admin:enter_team")).status_code == 403


def test_filter_search_and_escaping(team):
    owner, manager, other, member = team
    member.first_name = '<script>alert("x")</script>'
    member.save(update_fields=["first_name"])
    response = client_for(owner).get(
        reverse("admin:enter_team"),
        {
            "role": "member",
            "q": "member@example",
        },
    )
    assert b"&lt;script&gt;" in response.content
    assert b'<script>alert("x")</script>' not in response.content


def test_simple_add_only_requires_name_email_and_role(team):
    owner, manager, other, member = team
    response = client_for(owner).post(
        reverse("admin:enter_team"),
        {
            "action": "add",
            "full_name": "New Admin",
            "email": "newadmin@example.test",
            "role": "admin",
        },
    )
    assert response.status_code == 302
    created = User.objects.get(username="newadmin@example.test")
    assert created.staff_membership.role == "admin"
    assert created.staff_membership.assigned_by == owner
    assert created.is_active and created.is_staff and not created.is_superuser


def test_failed_invitation_rolls_back_account_and_permissions(team):
    from unittest.mock import patch

    from talent.account_security import AccountEmailDeliveryError

    owner, manager, other, member = team
    with patch("talent.staff_team._send_account_email", side_effect=AccountEmailDeliveryError):
        response = client_for(manager).post(
            reverse("admin:enter_team"),
            {
                "action": "add",
                "full_name": "Failed",
                "email": "failed@example.test",
            },
        )
    assert response.status_code == 200
    assert b"Invitation could not be sent" in response.content
    assert not User.objects.filter(email="failed@example.test").exists()


def test_admin_assigns_sections_and_links_and_urls_follow_grants(team):
    owner, manager, other, member = team
    url = reverse("admin:enter_team")
    member_id = member.staff_membership.pk
    response = client_for(manager).post(
        url,
        {
            "action": "access",
            "member": member_id,
            "sections": ["careers"],
        },
    )
    assert response.status_code == 302
    client = client_for(User.objects.get(pk=member.pk))
    home = client.get(reverse("admin:index"), {"overview": "1"})
    assert b"/workspace/career-applications/" in home.content
    assert b"/workspace/candidates/" not in home.content
    assert b"/workspace/company-enquiries/" not in home.content
    assert client.get(reverse("admin:talent_careerapplication_changelist")).status_code == 200
    assert client.get(reverse("admin:talent_candidateprofile_changelist")).status_code == 403
    assert client.get(reverse("admin:talent_hiringenquiry_changelist")).status_code == 403
    assert (
        client_for(other)
        .post(
            url,
            {
                "action": "access",
                "member": member_id,
                "sections": ["candidates"],
            },
        )
        .status_code
        == 404
    )
    assert (
        client_for(member)
        .post(
            url,
            {
                "action": "access",
                "member": member_id,
                "sections": ["candidates"],
            },
        )
        .status_code
        == 403
    )


def test_empty_access_denies_workspace_and_can_be_revoked(team):
    owner, manager, other, member = team
    client_for(manager).post(
        reverse("admin:enter_team"),
        {
            "action": "access",
            "member": member.staff_membership.pk,
        },
    )
    client = client_for(User.objects.get(pk=member.pk))
    assert client.get(reverse("admin:enter_team")).status_code == 200
    assert client.get(reverse("admin:talent_candidateprofile_changelist")).status_code == 403
    assert client.get(reverse("admin:talent_careerapplication_changelist")).status_code == 403


def test_network_grant_cannot_read_or_edit_other_candidate_records(team):
    from talent.models import CandidateProfile

    owner, manager, other, member = team
    network = CandidateProfile.objects.create(
        user=User.objects.create_user("network"),
        full_name="Network candidate",
        talent_network_role="Engineer",
        profile_status="submitted",
    )
    private = CandidateProfile.objects.create(
        user=User.objects.create_user("unlisted-private"),
        full_name="Hidden candidate",
    )
    client_for(manager).post(
        reverse("admin:enter_team"),
        {
            "action": "access",
            "member": member.staff_membership.pk,
            "sections": ["candidates"],
        },
    )
    client = client_for(User.objects.get(pk=member.pk))
    url = reverse("admin:talent_candidateprofile_changelist")
    response = client.get(url, {"application_path": "network"})
    assert response.status_code == 200
    assert b"Network candidate" in response.content
    assert b"Hidden candidate" not in response.content
    assert client.get(url).status_code == 200
    assert client.get(url, {"application_path": "opportunity"}).status_code == 200
    assert (
        client.get(
            url + str(network.pk) + "/sheet-cell/", {"column": "recruiter_comments"}
        ).status_code
        == 200
    )
    assert (
        client.get(
            url + str(private.pk) + "/sheet-cell/", {"column": "recruiter_comments"}
        ).status_code
        == 404
    )
    response = client.get(reverse("admin:talent_candidateprofile_change", args=[private.pk]))
    assert response.status_code in {302, 404}


def test_section_values_validated_and_admin_access_cannot_be_changed(team):
    owner, manager, other, member = team
    client = client_for(owner)
    url = reverse("admin:enter_team")
    response = client.post(
        url,
        {
            "action": "access",
            "member": member.staff_membership.pk,
            "sections": ["auth_users"],
        },
    )
    assert response.status_code == 200
    assert StaffMembership.objects.get(user=member).sections == ["candidates", "careers"]
    assert (
        client.get(url, {"action": "access", "member": manager.staff_membership.pk}).status_code
        == 403
    )


@pytest.mark.parametrize("actor_index", [1, 3])
def test_only_superadmin_can_read_drafts_in_lists_details_resumes_or_cells(team, actor_index):
    from django.utils import timezone
    from talent.models import CandidateProfile, Resume

    owner, manager, other, member = team
    draft = CandidateProfile.objects.create(
        user=User.objects.create_user("draft-person"),
        full_name="Private Draft Person",
        profile_status="draft",
        talent_network_role="Engineer",
    )
    CandidateProfile.objects.create(
        user=User.objects.create_user("submitted-person"),
        full_name="Visible Submitted Person",
        profile_status="submitted",
        submitted_at=timezone.now(),
        talent_network_role="Engineer",
    )
    resume = Resume.objects.create(
        candidate=draft,
        original_name="private-draft.pdf",
        file="private/draft.pdf",
        scan_status="clean",
        processing_status="completed",
    )
    client = client_for(team[actor_index])
    url = reverse("admin:talent_candidateprofile_changelist")
    for query in ({}, {"application_type": "network"}, {"application_path": "network"}):
        response = client.get(url, query)
        assert response.status_code == 200
        assert b"Private Draft Person" not in response.content
        assert b"Visible Submitted Person" in response.content
        assert b"Filter Profile status" not in response.content
        assert b"column-submission_or_import_date" not in response.content
        assert b"Filter Submitted at" not in response.content
    assert (
        client.get(
            url + str(draft.pk) + "/sheet-cell/", {"column": "recruiter_comments"}
        ).status_code
        == 404
    )
    assert client.get(url + str(draft.pk) + "/resumes/").status_code == 404
    assert client.get(reverse("admin:talent_resume_private", args=[resume.pk])).status_code == 404
    assert client.get(url, {"profile_status__exact": "draft"}).status_code == 403
    owner_response = client_for(owner).get(url)
    assert b"column-submission_or_import_date" in owner_response.content
    assert b"Private Draft Person" in owner_response.content
    assert b"Visible Submitted Person" in owner_response.content


def test_combined_navigation_and_application_type_filter(team):
    client = client_for(team[0])
    response = client.get(reverse("admin:index"), {"overview": "1"})
    assert b">Candidates</a>" in response.content
    assert b">All candidates</a>" not in response.content
    assert b">Opportunities not listed</a>" not in response.content
    assert b">Opportunities listed</a>" not in response.content
    response = client.get(reverse("admin:talent_candidateprofile_changelist"))
    assert b"Application type" in response.content
    assert b"All types" in response.content


@pytest.mark.parametrize("actor_index", [1, 3])
def test_careers_submission_date_is_superadmin_only_with_shared_sheet_ui(team, actor_index):
    from talent.models import CareerApplication

    obj = CareerApplication.objects.create(
        name="Submitted Careers Applicant", email="career@example.test"
    )
    client = client_for(team[actor_index])
    url = reverse("admin:talent_careerapplication_changelist")
    response = client.get(url)
    assert response.status_code == 200
    assert b"Submitted Careers Applicant" in response.content
    assert b"column-created_at" not in response.content
    assert b"Filter Created at" not in response.content
    assert b"admin/enter/spreadsheet.js" in response.content
    assert b"admin/enter/ivory.css" in response.content
    assert b"column-internal_note" in response.content
    assert b"column-change_reason" in response.content
    assert b"column-review_status" in response.content
    detail = client.get(reverse("admin:talent_careerapplication_change", args=[obj.pk]))
    assert detail.status_code == 200
    assert "created_at" not in repr(detail.context_data["adminform"].fieldsets)
    owner = client_for(team[0])
    assert b"column-created_at" in owner.get(url).content
    owner_detail = owner.get(reverse("admin:talent_careerapplication_change", args=[obj.pk]))
    assert "created_at" in repr(owner_detail.context_data["adminform"].fieldsets)


def test_administration_tools_navigation_is_superadmin_only(team):
    for user in team[1:]:
        response = client_for(user).get(reverse("admin:enter_team"))
        assert response.status_code == 200
        assert b"enter-admin-tools" not in response.content
        assert b"Administration tools" not in response.content
    response = client_for(team[0]).get(reverse("admin:enter_team"))
    assert b"Superadmin tools" not in response.content


def test_home_is_minimal_and_role_scoped_without_recent_actions(team):
    for index, user in enumerate(team):
        response = client_for(user).get(reverse("admin:index"), {"overview": "1"})
        assert response.status_code == 200
        assert b"Recent actions" not in response.content
        assert b"recent-actions-module" not in response.content
        assert b"My actions" not in response.content
        assert b"home-workspace-link" in response.content
        assert b">Team</a>" in response.content
        assert b"Administration tools" not in response.content
        if index != 0:
            assert b"Resume processing jobs" not in response.content
            assert b"/admin/auth/user/" not in response.content
        if index == 3:
            assert b"/admin/talent/hiringenquiry/" not in response.content
            assert b"/workspace/candidates/" in response.content


def test_admin_root_opens_first_permitted_sheet_or_team(team):
    owner, manager, other, member = team
    for user in (owner, manager, member):
        response = client_for(user).get(reverse("admin:index"))
        assert response.status_code == 302
        assert response.url in {reverse("admin:talent_candidateprofile_changelist"), "/workspace/candidates/"}
    client_for(manager).post(
        reverse("admin:enter_team"),
        {
            "action": "access",
            "member": member.staff_membership.pk,
            "sections": ["careers"],
        },
    )
    response = client_for(member).get(reverse("admin:index"))
    assert response.url in {reverse("admin:talent_careerapplication_changelist"), "/workspace/career-applications/"}
    client_for(manager).post(
        reverse("admin:enter_team"),
        {
            "action": "access",
            "member": member.staff_membership.pk,
            "sections": ["company"],
        },
    )
    assert client_for(member).get(reverse("admin:index")).url == "/workspace/company-enquiries/"
    client_for(manager).post(
        reverse("admin:enter_team"),
        {
            "action": "access",
            "member": member.staff_membership.pk,
        },
    )
    assert client_for(member).get(reverse("admin:index")).url == "/workspace/team/"


def test_talent_breadcrumb_opens_permitted_sheet_directly(team):
    owner, manager, other, member = team
    for user in (owner, manager):
        response = client_for(user).get(reverse("admin:app_list", args=["talent"]))
        assert response.status_code == 302
        assert response.url in {reverse("admin:talent_candidateprofile_changelist"), "/workspace/candidates/"}
    client_for(manager).post(
        reverse("admin:enter_team"),
        {
            "action": "access",
            "member": member.staff_membership.pk,
            "sections": ["careers"],
        },
    )
    response = client_for(member).get(reverse("admin:app_list", args=["talent"]))
    assert response.status_code == 302
    assert response.url in {reverse("admin:talent_careerapplication_changelist"), "/workspace/career-applications/"}


def test_superadmin_account_tools_are_inside_team_only(team):
    for user in team:
        response = client_for(user).get(reverse("admin:enter_team"))
        assert b'aria-label="Superadmin tools"' not in response.content
        assert b"/admin/auth/user/" not in response.content
        assert b"/admin/talent/deletionrequest/" not in response.content
        assert b"Administration tools" not in response.content


def test_workspace_navigation_is_on_top_and_role_scoped(team):
    for user in (team[0], team[1], team[3]):
        response = client_for(user).get(reverse("admin:enter_team"))
        assert b'aria-label="Workspace navigation"' in response.content
        assert b'id="nav-sidebar"' not in response.content
        assert b'id="toggle-nav-sidebar"' not in response.content
    client_for(team[1]).post(
        reverse("admin:enter_team"),
        {
            "action": "access",
            "member": team[3].staff_membership.pk,
            "sections": ["careers"],
        },
    )
    html = client_for(team[3]).get(reverse("admin:enter_team")).content.decode()
    nav = html.split('aria-label="Workspace navigation">', 1)[1].split("</nav>", 1)[0]
    assert "/workspace/career-applications/" in nav
    assert "/workspace/team/" in nav
    assert "/workspace/candidates/" not in nav
    assert "/workspace/company-enquiries/" not in nav


def test_header_groups_account_actions_and_analytics_is_superadmin_only(team):
    for index, user in enumerate(team):
        html = client_for(user).get(reverse("admin:enter_team")).content.decode()
        assert ("enter-analytics-link" in html) == (index == 0)
        menu = html.split('<details class="enter-account-menu">', 1)[1].split("</details>", 1)[0]
        assert "View site" not in menu and "Log out" in menu
        assert "Password" not in menu and "Account settings" in menu
        assert 'method="post"' in menu and "csrfmiddlewaretoken" in menu


def test_header_shows_assigned_role_and_view_site_is_absent(team):
    for user, role in zip(team, ["Superadmin", "Admin", "Admin", "Member"], strict=True):
        html = client_for(user).get(reverse("admin:enter_team")).content.decode()
        assert '<span class="enter-admin-role">' + role + "</span>" in html
        assert "View site" not in html
        assert ">Recruiter<" not in html
        assert "+ Add recruiter" not in html


def test_account_settings_contains_security_and_assigned_role(team):
    for user, role in zip(team, ["Superadmin", "Admin", "Admin", "Member"], strict=True):
        response = client_for(user).get(reverse("admin:enter_account_settings"))
        assert response.status_code == 200
        assert b"Account settings" in response.content
        assert role.encode() in response.content
        assert (b"Change password" in response.content) == user.has_usable_password()


def test_team_uses_deleted_users_label_without_manager_column_or_users_link(team):
    html = client_for(team[0]).get(reverse("admin:enter_team")).content
    assert b"Deleted users" in html
    assert b">Inactive" not in html
    assert b"<th>Assigned by</th>" not in html
    assert b"/admin/auth/user/" not in html


def test_edit_member_is_inline_and_deleted_accounts_remain_editable(team):
    owner, manager, other, member = team
    url = reverse("admin:enter_team")
    for actor in (owner, manager):
        response = client_for(actor).get(
            url, {"action": "edit", "member": member.staff_membership.pk}
        )
        assert response.status_code == 200
        assert b'class="team-inline-edit"' in response.content
        assert b'id="team-edit-form"' in response.content
        assert b'class="team-form"' not in response.content
        assert b'form="team-edit-form"' in response.content
    member.is_active = False
    member.save(update_fields=["is_active"])
    response = client_for(manager).get(
        url, {"action": "edit", "member": member.staff_membership.pk}
    )
    assert b'class="team-inline-edit"' in response.content
    assert b"member@example.test" in response.content


def test_superadmin_delete_is_recoverable_and_moves_user_to_deleted_tab(team):
    from django.contrib.admin.models import LogEntry

    owner, manager, other, member = team
    url = reverse("admin:enter_team")
    client = client_for(owner)
    assert b"Delete member" in client.get(url).content
    response = client.post(url, {"action": "delete", "member": member.staff_membership.pk})
    assert response.status_code == 302
    assert response.url.endswith("?state=inactive")
    member.refresh_from_db()
    assert not member.is_active
    assert StaffMembership.objects.filter(user=member).exists()
    assert b"member@example.test" not in client.get(url).content
    assert b"member@example.test" in client.get(url, {"state": "inactive"}).content
    assert LogEntry.objects.filter(
        object_id=str(member.pk), change_message__contains="Deleted users"
    ).exists()
    assert client_for(member).get(reverse("admin:enter_account_settings")).status_code == 302
    assert (
        client.post(
            url,
            {
                "action": "edit",
                "member": member.staff_membership.pk,
                "full_name": "Member",
                "role": "member",
                "assigned_by": manager.pk,
                "is_active": "on",
            },
        ).status_code
        == 302
    )
    member.refresh_from_db()
    assert member.is_active


@pytest.mark.parametrize("actor_index", [1, 3])
def test_delete_button_and_action_are_superadmin_only(team, actor_index):
    owner, manager, other, member = team
    client = client_for(team[actor_index])
    url = reverse("admin:enter_team")
    assert b'class="team-delete-form"' not in client.get(url).content
    assert (
        client.post(url, {"action": "delete", "member": member.staff_membership.pk}).status_code
        == 403
    )
    member.refresh_from_db()
    assert member.is_active


def test_delete_requires_csrf_post_and_cannot_remove_superadmin_or_admin_with_members(team):
    owner, manager, other, member = team
    url = reverse("admin:enter_team")
    client = client_for(owner)
    assert (
        client.get(url, {"action": "delete", "member": member.staff_membership.pk}).status_code
        == 403
    )
    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.force_login(owner)
    assert (
        csrf_client.post(
            url, {"action": "delete", "member": member.staff_membership.pk}
        ).status_code
        == 403
    )
    own_membership = StaffMembership.objects.create(user=owner, role="admin", assigned_by=other)
    assert client.post(url, {"action": "delete", "member": own_membership.pk}).status_code == 403
    assert (
        client.post(url, {"action": "delete", "member": manager.staff_membership.pk}).status_code
        == 302
    )
    manager.refresh_from_db()
    assert manager.is_active
    assert b"Reassign this Admin" in client.get(url).content


def test_inline_edit_replaces_active_checkbox_with_superadmin_delete_and_restore(team):
    owner, manager, other, member = team
    url = reverse("admin:enter_team")
    for actor in (owner, manager):
        html = (
            client_for(actor)
            .get(url, {"action": "edit", "member": member.staff_membership.pk})
            .content
        )
        assert b'id="id_is_active"' not in html
        assert (b'class="team-inline-delete team-icon"' in html) == actor.is_superuser
    # An Admin cannot bypass the missing control by forging the edit payload.
    client_for(manager).post(
        url, {"action": "edit", "member": member.staff_membership.pk, "full_name": "Member"}
    )
    member.refresh_from_db()
    assert member.is_active
    client = client_for(owner)
    client.post(url, {"action": "delete", "member": member.staff_membership.pk})
    html = client.get(url, {"action": "edit", "member": member.staff_membership.pk}).content
    assert b'value="restore"' in html
    assert b'aria-label="Restore' in html
    response = client.post(url, {"action": "restore", "member": member.staff_membership.pk})
    assert response.status_code == 302
    member.refresh_from_db()
    assert member.is_active
