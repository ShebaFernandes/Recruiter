from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils import timezone
from talent import candidate_import as importer
from talent.models import CandidateImportBatch, CandidateProfile, StaffMembership
from talent.staff_sections import can_import_candidates
from talent.staff_team import assign_role

from tests.test_candidate_import import URL, Reader
from tests.test_staff_team import client_for
from tests.test_staff_team import team as team

pytestmark = pytest.mark.django_db


@pytest.fixture
def import_team(team):
    for user in team:
        user.refresh_from_db()
    return team


def member_batch(member):
    result = importer.create_snapshot(member, URL, Reader())
    result.confirmed_at = timezone.now()
    result.save()
    return result


def test_candidates_access_automatically_allows_member_import(import_team):
    owner, manager, other, member = import_team
    assert can_import_candidates(member)
    client = client_for(member)
    listing = client.get(reverse("admin:talent_candidateprofile_changelist"))
    assert listing.status_code == 200
    assert b"/workspace/candidate-import/" in listing.content
    response = client.get("/workspace/candidate-import/")
    assert response.status_code == 200
    assert b"Google Sheet link" in response.content
    with patch.object(importer, "GoogleReader", Reader):
        response = client.post("/workspace/candidate-import/", {"sheet_url": URL})
    assert response.status_code == 302
    assert response["Location"].startswith("/workspace/candidate-import/")
    assert client.get(response["Location"]).status_code == 200
    batch = CandidateImportBatch.objects.get(actor=member)
    with (
        patch.object(importer, "scan_enquiry_upload"),
        patch.object(importer, "store_private_upload", return_value="private/member-test.pdf"),
        patch("django.core.mail.message.EmailMessage.send", side_effect=AssertionError("No mail")),
    ):
        with pytest.raises(importer.ImportProblem):
            importer.import_one(member, batch.pk, Reader)
        batch.confirmed_at = timezone.now()
        batch.save()
        assert importer.import_one(member, batch.pk, Reader).state == "imported"
    assert CandidateProfile.objects.count() == 1


def test_candidates_access_removal_revokes_button_and_direct_routes(import_team):
    owner, manager, other, member = import_team
    batch = member_batch(member)
    assert member.has_perm("talent.view_candidateprofile")
    assign_role(owner, member, "member", manager, sections=["careers"])
    assert not can_import_candidates(member)
    client = client_for(member)
    for suffix in ["", f"{batch.pk}/"]:
        assert client.get("/workspace/candidate-import/" + suffix).status_code == 403
    assert client.post(f"/workspace/candidate-import/{batch.pk}/step/").status_code == 403
    assert client.post(f"/workspace/candidate-import/{batch.pk}/retry/").status_code == 403
    with pytest.raises(PermissionDenied):
        importer.import_one(member, batch.pk, Reader)
    assert not CandidateProfile.objects.exists()


def test_no_member_membership_no_import_even_with_candidate_permissions(import_team):
    owner, manager, other, member = import_team
    assert not can_import_candidates(manager)
    StaffMembership.objects.filter(user=member).delete()
    assert not can_import_candidates(member)
    assert client_for(member).get("/workspace/candidate-import/").status_code == 403


def test_member_cannot_open_another_import_or_grant_own_access(import_team):
    owner, manager, other, member = import_team
    batch = member_batch(owner)
    client = client_for(member)
    assert client.get(f"/workspace/candidate-import/{batch.pk}/").status_code == 404
    assert (
        client.post(
            "/workspace/team/",
            {"action": "access", "member": member.staff_membership.pk, "sections": ["candidates"]},
        ).status_code
        == 403
    )


def test_revocation_during_resume_download_prevents_creation(import_team):
    owner, manager, other, member = import_team
    batch = member_batch(member)

    class RevokingReader(Reader):
        def resume(self, url):
            assign_role(owner, member, "member", manager, sections=["careers"])
            return super().resume(url)

    with (
        patch.object(importer, "scan_enquiry_upload"),
        patch.object(importer, "store_private_upload", return_value="private/revoked.pdf"),
        patch.object(importer.default_storage, "delete") as delete,
    ):
        with pytest.raises(PermissionDenied):
            importer.import_one(member, batch.pk, RevokingReader)
    delete.assert_called_once_with("private/revoked.pdf")
    assert not CandidateProfile.objects.exists()
    assert batch.rows.get().state == "failed"


def test_disabled_member_and_removed_permissions_fail_closed(import_team):
    owner, manager, other, member = import_team
    User.objects.filter(pk=member.pk).update(is_active=False)
    assert not can_import_candidates(member)
    User.objects.filter(pk=member.pk).update(is_active=True)
    member.user_permissions.clear()
    assert not can_import_candidates(member)
