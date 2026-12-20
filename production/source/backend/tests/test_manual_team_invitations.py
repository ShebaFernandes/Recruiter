"""Manual submissions reuse candidate identities and grant only the intended sections."""

from unittest.mock import patch

import pytest
from django import forms
from django.contrib.auth.models import User
from django.urls import reverse
from talent.account_security import AccountEmailDeliveryError
from talent.models import (
    AccountActionToken,
    AccountRecoveryGuard,
    CandidateProfile,
    DeletedAccountTombstone,
    StaffMembership,
    UserRole,
)
from talent.staff_team import assign_role

from tests.test_staff_team import client_for
from tests.test_staff_team import team as team

pytestmark = pytest.mark.django_db


@pytest.fixture
def candidate():
    user = User.objects.create_user(
        "legacy-candidate-login",
        email="candidate@example.test",
        first_name="Saved name",
        password="ExistingCandidatePass!419",
    )
    UserRole.objects.create(user=user, role="candidate")
    profile = CandidateProfile.objects.create(
        user=user,
        full_name="Saved candidate name",
        skills=["Python"],
        career_preferences={"preferred_locations": ["Bengaluru"]},
    )
    return user, profile


def submit(actor, email, **extra):
    return client_for(actor).post(
        reverse("admin:enter_team"),
        {
            "action": "add",
            "full_name": "Entered invitation name",
            "email": email,
            "role": "member",
            **extra,
        },
    )


def protected(user):
    return (
        User.objects.filter(pk=user.pk)
        .values(
            "id",
            "username",
            "email",
            "password",
            "first_name",
            "last_name",
            "date_joined",
        )
        .get(),
        list(CandidateProfile.objects.filter(user=user).values()),
        list(UserRole.objects.filter(user=user).values()),
    )


def test_get_does_not_invite_or_assign_existing_candidate(team, candidate, mailoutbox):
    owner, *_ = team
    user, _ = candidate
    response = client_for(owner).get(
        reverse("admin:enter_team"),
        {
            "action": "add",
            "email": user.email,
        },
    )
    assert response.status_code == 200
    assert b"Saving sends an invitation" in response.content
    user.refresh_from_db()
    assert not user.is_staff
    assert not StaffMembership.objects.filter(user=user).exists()
    assert not AccountActionToken.objects.filter(user=user).exists()
    assert not mailoutbox


@pytest.mark.parametrize("actor_index", [0, 1])
def test_manual_candidate_invitation_preserves_identity_and_scopes_access(
    team,
    candidate,
    mailoutbox,
    actor_index,
):
    user, profile = candidate
    before = protected(user)
    count = User.objects.count()
    response = submit(team[actor_index], "CANDIDATE@EXAMPLE.TEST", sections=["careers", "company"])
    assert response.status_code == 302
    assert User.objects.count() == count
    assert protected(user) == before
    user.refresh_from_db()
    profile.refresh_from_db()
    assert user.is_staff and user.is_active
    assert user.check_password("ExistingCandidatePass!419")
    assert user.staff_membership.role == "member"
    assert user.staff_membership.sections == ["candidates"]
    assert user.has_perm("talent.view_candidateprofile")
    assert not user.has_perm("talent.view_careerapplication")
    assert not user.has_perm("talent.view_hiringenquiry")
    assert not user.has_perm("auth.change_user")
    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == [user.email]
    assert "reset-password=" in mailoutbox[0].body
    assert "Set your password" in mailoutbox[0].alternatives[0].content
    repeated = submit(team[actor_index], user.email)
    assert repeated.status_code == 200
    assert len(mailoutbox) == 1


def test_email_failure_rolls_back_existing_candidate_grants(team, candidate, mailoutbox):
    owner, *_ = team
    user, _ = candidate
    before = protected(user)
    with patch("talent.staff_team._send_account_email", side_effect=AccountEmailDeliveryError):
        response = submit(owner, user.email)
    assert response.status_code == 200
    assert b"Invitation could not be sent" in response.content
    user.refresh_from_db()
    assert not user.is_staff
    assert not user.groups.exists() and not user.user_permissions.exists()
    assert not StaffMembership.objects.filter(user=user).exists()
    assert not AccountActionToken.objects.filter(user=user).exists()
    assert protected(user) == before
    assert not mailoutbox


def test_superadmin_can_manually_reinvite_inactive_member(team, mailoutbox):
    owner, manager, _, member = team
    member.is_active = False
    member.save(update_fields=["is_active"])
    before = protected(member)
    response = submit(owner, member.email)
    assert response.status_code == 302
    member.refresh_from_db()
    assert member.is_active
    assert member.staff_membership.sections == ["candidates"]
    assert protected(member) == before
    assert len(mailoutbox) == 1
    assert member.staff_membership.assigned_by == owner


def test_failed_reinvitation_keeps_inactive_member_and_original_access(team):
    owner, _, _, member = team
    member.is_active = False
    member.save(update_fields=["is_active"])
    membership = member.staff_membership
    previous = list(StaffMembership.objects.filter(pk=membership.pk).values())
    with patch("talent.staff_team._send_account_email", side_effect=AccountEmailDeliveryError):
        response = submit(owner, member.email)
    assert response.status_code == 200
    member.refresh_from_db()
    assert not member.is_active
    assert list(StaffMembership.objects.filter(pk=membership.pk).values()) == previous


def test_superadmin_can_invite_legacy_staff_without_replacing_credentials(team, mailoutbox):
    owner, *_ = team
    user = User.objects.create_user("legacy-staff", email="legacy@example.test", is_staff=True)
    before = protected(user)
    assert submit(owner, user.email).status_code == 302
    assert protected(user) == before
    assert user.staff_membership.role == "member"
    assert user.staff_membership.sections == ["candidates"]
    assert len(mailoutbox) == 1


@pytest.mark.parametrize(
    "target_kind", ["owner", "admin", "active_member", "inactive_member", "legacy"]
)
def test_manager_cannot_claim_existing_staff_or_other_team(team, target_kind, mailoutbox):
    owner, manager, other, member = team
    if target_kind == "owner":
        target = owner
    elif target_kind == "admin":
        target = other
    elif target_kind == "legacy":
        target = User.objects.create_user("legacy", email="legacy@example.test", is_staff=True)
    else:
        target = member
        if target_kind == "inactive_member":
            target.is_active = False
            target.save(update_fields=["is_active"])
    before = protected(target)
    assert submit(manager, target.email).status_code == 200
    assert protected(target) == before
    assert not mailoutbox


@pytest.mark.parametrize(
    "blocked_kind", ["inactive", "tombstone", "username_collision"]
)
def test_existing_identity_ambiguity_or_deletion_blocks_invitation(
    team,
    candidate,
    blocked_kind,
    mailoutbox,
):
    owner, *_ = team
    user, _ = candidate
    if blocked_kind == "inactive":
        user.is_active = False
        user.save(update_fields=["is_active"])
    elif blocked_kind == "tombstone":
        DeletedAccountTombstone.objects.create(
            subject_user_id=user.pk,
            subject_joined_at=user.date_joined,
        )
    else:
        User.objects.create_user(user.email, email="different@example.test")
    before = protected(user)
    assert submit(owner, user.email).status_code == 200
    assert protected(user) == before
    assert not StaffMembership.objects.filter(user=user).exists()
    assert not mailoutbox


def test_recovery_quarantine_blocks_manual_invites(team, candidate, mailoutbox):
    owner, *_ = team
    user, _ = candidate
    AccountRecoveryGuard.objects.update_or_create(pk=1, defaults={"quarantined": True})
    assert submit(owner, user.email).status_code == 503
    assert not StaffMembership.objects.filter(user=user).exists()
    assert not mailoutbox


def test_assignment_rejects_unrecognized_member_sections(team, candidate):
    owner, *_ = team
    user, _ = candidate
    with pytest.raises(forms.ValidationError, match="valid Member sections"):
        assign_role(owner, user, "member", owner, sections=["auth_users"])
    user.refresh_from_db()
    assert not user.is_staff
    assert not StaffMembership.objects.filter(user=user).exists()
