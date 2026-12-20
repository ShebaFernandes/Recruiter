"""Synthetic-only deny controls; no permission grants and no provider network calls."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.test import override_settings
from talent.models import CandidateProfile, CareerApplication, Resume
from talent.resume_fields import extract_fields
from talent.resume_rights import external_ai_denied, record_restriction


@pytest.mark.django_db
def test_refusal_before_upload_survives_versions_without_affecting_profile():
    user = User.objects.create_user("fictional-owner")
    owner = CandidateProfile.objects.create(user=user, headline="Verified title", skills=["Python"])
    evidence = record_restriction(
        actor=user, candidate=owner, kind="refused", request_reference="synthetic-request-1"
    )
    again = record_restriction(
        actor=user, candidate=owner, kind="refused", request_reference="synthetic-request-1"
    )
    assert evidence.pk == again.pk and "synthetic-request-1" not in evidence.reference_sha256
    for version in (1, 2):
        assert external_ai_denied(Resume.objects.create(candidate=owner, version=version))
    owner.refresh_from_db()
    assert owner.headline == "Verified title" and owner.skills == ["Python"]


@pytest.mark.django_db
def test_withdrawal_clears_existing_receipts_and_cannot_cross_email_owners():
    from django.utils import timezone

    user = User.objects.create_user("fictional-withdrawal")
    owner = CandidateProfile.objects.create(user=user, email="same@example.test")
    resume = Resume.objects.create(
        candidate=owner,
        ai_processing_consent_at=timezone.now(),
        ai_processing_consent_version="old",
        ai_processing_consent_sha256="a" * 64,
    )
    application = CareerApplication.objects.create(name="Synthetic", email=owner.email)
    career = Resume.objects.create(career_application=application)
    record_restriction(actor=user, candidate=owner, kind="withdrawn", request_reference="request-2")
    resume.refresh_from_db()
    assert resume.ai_processing_consent_at is None
    assert not resume.ai_processing_consent_version and external_ai_denied(resume)
    assert not external_ai_denied(career)


@pytest.mark.django_db
def test_other_candidate_cannot_restrict_someone_else_or_career_application():
    actor = User.objects.create_user("fictional-other")
    owner = CandidateProfile.objects.create(user=User.objects.create_user("fictional-private"))
    application = CareerApplication.objects.create(name="Synthetic")
    for kwargs in ({"candidate": owner}, {"application": application}):
        with pytest.raises(PermissionDenied):
            record_restriction(
                actor=actor, kind="withdrawn", request_reference="request-3", **kwargs
            )


@pytest.mark.django_db
def test_superadmin_can_record_verified_career_refusal_for_future_versions():
    actor = User.objects.create_superuser("fictional-admin", password="unused-synthetic")
    owner = CareerApplication.objects.create(name="Synthetic", skills=["SQL"])
    record_restriction(
        actor=actor, application=owner, kind="refused", request_reference="request-4"
    )
    assert external_ai_denied(Resume.objects.create(career_application=owner))
    owner.refresh_from_db()
    assert owner.skills == ["SQL"]


@override_settings(
    RESUME_AI_ENABLED=True,
    RESUME_HYBRID_AI_ENABLED=True,
    RESUME_AI_MAX_ATTEMPTS=2,
    RESUME_AI_MAX_INPUT_TOKENS=20000,
)
@pytest.mark.parametrize(
    "checks, expected_calls, expected_reservations",
    [
        ([False], 0, 0),
        ([True, False], 0, 0),
        ([True, True, False], 0, 1),
        ([True, True, True, False], 1, 1),
    ],
)
def test_revocation_before_reservation_send_or_apply(checks, expected_calls, expected_reservations):
    provider = Mock()
    provider.generate.return_value = SimpleNamespace(data={"skills": []})
    reserve, record = Mock(return_value=123), Mock()
    permission = Mock(side_effect=checks)
    result = extract_fields(
        {"raw_text": "Experience\nResearch using fictional technologies"},
        ai_allowed=True,
        still_allowed=permission,
        provider=provider,
        reserve=reserve,
        record=record,
    )
    assert result["ai_reason"] == "permission_revoked"
    assert provider.generate.call_count == expected_calls
    assert reserve.call_count == expected_reservations
    if expected_reservations:
        assert record.call_args.args[2] == "permission_revoked"
    if expected_calls:
        assert record.call_args.args[1] is provider.generate.return_value


@override_settings(
    RESUME_AI_ENABLED=True,
    RESUME_HYBRID_AI_ENABLED=True,
    RESUME_AI_MAX_ATTEMPTS=2,
    RESUME_AI_MAX_INPUT_TOKENS=20000,
)
def test_withdrawal_between_transient_retry_prevents_second_request():
    from talent.ai_providers import AIProviderUnavailable

    provider = Mock()
    provider.generate.side_effect = AIProviderUnavailable()
    reserve = Mock(return_value=123)
    result = extract_fields(
        {"raw_text": "Experience\nResearch using fictional technologies"},
        ai_allowed=True,
        still_allowed=Mock(side_effect=[True, True, True, False]),
        provider=provider,
        reserve=reserve,
        record=Mock(),
    )
    assert result["ai_reason"] == "permission_revoked"
    assert provider.generate.call_count == reserve.call_count == 1


@pytest.mark.django_db
def test_no_grant_path_and_inactive_owner_cannot_record_request():
    from django.core.exceptions import ValidationError

    actor = User.objects.create_user("fictional-no-grant")
    owner = CandidateProfile.objects.create(user=actor)
    with pytest.raises(ValidationError):
        record_restriction(actor=actor, candidate=owner, kind="accepted", request_reference="x")
    actor.is_active = False
    with pytest.raises(PermissionDenied):
        record_restriction(actor=actor, candidate=owner, kind="withdrawn", request_reference="x")


@override_settings(RESUME_AI_ALLOW_PAID=True, APP_ENV="local")
def test_database_failure_during_fresh_permission_check_keeps_rules(monkeypatch):
    from django.db import DatabaseError
    from talent import resume_field_jobs, resume_processing

    resume = SimpleNamespace(
        pk=999,
        version=1,
        extracted_data={},
        candidate_id=None,
        career_application_id=99,
        career_application=SimpleNamespace(extraction_protected_fields=[]),
    )
    monkeypatch.setattr(resume_processing, "resume_ai_processing_approved", lambda: True)
    monkeypatch.setattr(resume_processing, "_resume_ai_allowed", lambda _: True)
    monkeypatch.setattr(Resume.objects, "get", Mock(side_effect=DatabaseError()))
    reserve = Mock()
    monkeypatch.setattr(resume_field_jobs, "reserve_fields_attempt", reserve)
    result = resume_field_jobs.extract_version(
        resume,
        {"raw_text": "Education\nMRes in Computing"},
        SimpleNamespace(pk=1),
    )
    assert result["_hybrid_fields"]["ai_reason"] == "permission_revoked"
    assert result["education"] == ["MRes in Computing"]
    reserve.assert_not_called()


def test_initial_permission_database_failure_denies_external_processing(monkeypatch):
    from django.db import DatabaseError
    from talent import resume_rights
    from talent.resume_processing import _resume_ai_allowed

    monkeypatch.setattr(resume_rights, "external_ai_denied", Mock(side_effect=DatabaseError()))
    assert _resume_ai_allowed(SimpleNamespace()) is False


@pytest.mark.django_db
@override_settings(LEGAL_CONTENT_APPROVED=False, LEGAL_WORKFLOW_PREVIEW=False)
@pytest.mark.parametrize("kind", ["refused", "withdrawn"])
def test_restriction_does_not_block_existing_profile_submission(client, kind):
    from django.utils import timezone

    user = User.objects.create_user("fictional-submit-" + kind)
    owner = CandidateProfile.objects.create(
        user=user,
        email_verified_at=timezone.now(),
        phone="9876543210",
        total_experience=5,
        current_salary_lpa=20,
        expected_salary_lpa=25,
        notice_period_days=30,
        current_company="Fictional Ltd",
        location="Bengaluru",
        career_preferences={"preferred_locations": ["Bengaluru"]},
    )
    Resume.objects.create(
        candidate=owner, file="fictional.pdf", scan_status="clean", processing_status="completed"
    )
    record_restriction(
        actor=user, candidate=owner, kind=kind, request_reference="fictional-refusal"
    )
    client.force_authenticate(user)
    response = client.post(
        "/api/v1/candidate/profile/submit/",
        {"consent": True, "talent_network": True},
        format="json",
    )
    assert response.status_code == 200, response.data
    owner.refresh_from_db()
    assert owner.profile_status == CandidateProfile.ProfileStatus.SUBMITTED
    assert owner.ai_restrictions.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize("kind", ["candidate", "career"])
def test_support_command_records_choice_without_processing(kind):
    from django.core.management import call_command
    from talent.models import ResumeProcessingJob

    actor = User.objects.create_superuser("fictional-privacy-operator", password=None)
    if kind == "candidate":
        owner = CandidateProfile.objects.create(
            user=User.objects.create_user("fictional-choice-owner")
        )
        resume = Resume.objects.create(candidate=owner)
        options = {"candidate_id": owner.pk}
    else:
        owner = CareerApplication.objects.create(name="Fictional choice")
        resume = Resume.objects.create(career_application=owner)
        options = {"career_application_id": owner.pk}
    call_command(
        "record_resume_ai_choice",
        actor_id=actor.pk,
        decision="withdrawn",
        request_reference="fictional-ticket",
        **options,
    )
    assert external_ai_denied(resume)
    assert not ResumeProcessingJob.objects.exists()
