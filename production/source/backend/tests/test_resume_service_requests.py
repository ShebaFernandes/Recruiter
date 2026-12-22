"""Option 1 uses truthful service-request evidence, never invented AI consent."""

import hashlib
from datetime import timedelta
from unittest.mock import Mock

import pytest
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.db import DatabaseError
from django.utils import timezone
from talent import legal
from talent.models import CandidateProfile, CareerApplication, Resume, ResumeServiceRequest
from talent.resume_processing import _resume_ai_allowed
from talent.resume_rights import record_restriction
from talent.resume_service_requests import record_service_request, service_request_allowed

pytestmark = pytest.mark.django_db


@pytest.fixture
def configuration(settings, monkeypatch, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.LEGAL_CONTENT_APPROVED = True
    settings.LEGAL_WORKFLOW_PREVIEW = False
    settings.LEGAL_RESUME_SERVICE_APPROVED = True
    settings.LEGAL_RESUME_AI_APPROVED = False
    settings.LEGAL_RESUME_SERVICE_VERSION = "fictional-service-v1"
    settings.LEGAL_RESUME_SERVICE_EFFECTIVE_DATE = "2026-12-16"
    settings.LEGAL_PRIVACY_EFFECTIVE_DATE = "2026-12-16"
    text = "Fictional requested resume processing, with rules-only refusal available."
    settings.LEGAL_RESUME_SERVICE_SHA256 = hashlib.sha256(text.encode()).hexdigest()
    settings.LEGAL_RESUME_SERVICE_DECISION_REFERENCE = "synthetic-only-review-decision"
    settings.LEGAL_RESUME_SERVICE_PRIVACY_SHA256 = "b" * 64
    settings.LEGAL_PRIVACY_SHA256 = "b" * 64
    settings.LEGAL_PRIVACY_VERSION = "fictional-privacy-v1"
    settings.RESUME_SERVICE_STARTS_AT = (timezone.now() - timedelta(seconds=5)).isoformat()
    settings.RESUME_AI_ROLLOUT_MODE = "canary"
    settings.RESUME_AI_CANARY_RESUME_IDS = set()
    docs = {
        "resume_processing": {
            "text": text,
            "version": settings.LEGAL_RESUME_SERVICE_VERSION,
            "sha256": settings.LEGAL_RESUME_SERVICE_SHA256,
            "unpublished": False,
        },
        "privacy": {
            "text": "Fictional policy",
            "version": settings.LEGAL_PRIVACY_VERSION,
            "sha256": settings.LEGAL_PRIVACY_SHA256,
            "unpublished": False,
        },
        "submission": {
            "text": "I confirm my fictional profile.",
            "version": "fictional-submit-v1",
            "sha256": "c" * 64,
            "unpublished": False,
        },
    }
    monkeypatch.setattr(legal, "documents", lambda: docs)
    return docs


def owner_resume(kind="candidate"):
    user = User.objects.create_user("fictional-service-" + kind)
    if kind == "candidate":
        owner = CandidateProfile.objects.create(user=user, email="same@example.invalid")
        resume = Resume(candidate=owner, original_name="fictional.pdf")
    else:
        owner = CareerApplication.objects.create(name="Fictional", email="same@example.invalid")
        resume = Resume(career_application=owner, original_name="fictional.pdf")
    resume.file.save("fictional.pdf", ContentFile(b"fictional synthetic bytes"), save=True)
    resume.file_sha256 = hashlib.sha256(b"fictional synthetic bytes").hexdigest()
    resume.save(update_fields=["file_sha256"])
    return user, owner, resume


def request(resume, user=None, version="fictional-service-v1"):
    return record_service_request(
        resume,
        action="profile_submit" if resume.candidate_id else "career_submit",
        submitted_version=version,
        actor=user if resume.candidate_id else None,
    )


@pytest.mark.parametrize("kind", ["candidate", "career"])
def test_request_is_independent_idempotent_and_not_voluntary_consent(configuration, settings, kind):
    user, owner, resume = owner_resume(kind)
    assert not service_request_allowed(resume)
    event = request(resume, user)
    assert event and event.basis == "requested_service_processing"
    assert request(resume, user).pk == event.pk
    assert event.action == ("profile_submit" if kind == "candidate" else "career_submit")
    resume.refresh_from_db()
    assert not resume.ai_processing_consent_at and not resume.ai_processing_consent_version
    assert event.file_sha256 == resume.file_sha256
    assert service_request_allowed(resume)
    assert not _resume_ai_allowed(resume)  # finite canary not configured yet
    settings.RESUME_AI_CANARY_RESUME_IDS = {resume.pk}
    assert _resume_ai_allowed(resume)


@pytest.mark.parametrize("version", [None, "", "stale"])
def test_missing_or_stale_disclosure_cannot_authorise(configuration, version):
    user, _, resume = owner_resume()
    assert request(resume, user, version) is None
    assert not ResumeServiceRequest.objects.exists()


def test_old_upload_or_changed_policy_cannot_be_authorised(configuration, settings):
    user, _, resume = owner_resume()
    Resume.objects.filter(pk=resume.pk).update(uploaded_at=timezone.now() - timedelta(days=1))
    resume.refresh_from_db()
    assert request(resume, user) is None
    Resume.objects.filter(pk=resume.pk).update(uploaded_at=timezone.now())
    settings.LEGAL_PRIVACY_SHA256 = "d" * 64
    assert request(resume, user) is None


def test_later_approved_privacy_policy_keeps_new_service_requests(configuration, settings):
    user, _, resume = owner_resume()
    starts = timezone.now() - timedelta(seconds=5)
    settings.RESUME_SERVICE_STARTS_AT = starts.isoformat()
    settings.LEGAL_PRIVACY_EFFECTIVE_DATE = timezone.localdate().isoformat()
    settings.LEGAL_PRIVACY_VERSION = "fictional-privacy-v2"
    settings.LEGAL_PRIVACY_SHA256 = "e" * 64
    settings.LEGAL_RESUME_SERVICE_PRIVACY_SHA256 = "e" * 64
    legal.documents()["privacy"].update(
        version=settings.LEGAL_PRIVACY_VERSION,
        sha256=settings.LEGAL_PRIVACY_SHA256,
    )
    event = request(resume, user)
    assert event is not None
    assert event.privacy_version == "fictional-privacy-v2"
    assert event.privacy_sha256 == "e" * 64
    assert service_request_allowed(resume)


def test_refusal_persists_and_replacement_requires_own_action(configuration):
    user, owner, resume = owner_resume()
    assert request(resume, user)
    replacement = Resume(candidate=owner, original_name="replacement.pdf", version=2)
    replacement.file.save("replacement.pdf", ContentFile(b"new synthetic bytes"), save=True)
    assert not service_request_allowed(resume) and not service_request_allowed(replacement)
    record_restriction(actor=user, candidate=owner, kind="withdrawn", request_reference="fictional")
    assert request(replacement, user) is None
    assert ResumeServiceRequest.objects.filter(resume=resume).exists()  # audit retained


def test_actor_and_file_binding_cannot_be_substituted(configuration):
    user, _, resume = owner_resume()
    wrong = User.objects.create_user("fictional-wrong-owner")
    assert request(resume, wrong) is None
    assert request(resume, user)
    Resume.objects.filter(pk=resume.pk).update(file_sha256="f" * 64)
    resume.refresh_from_db()
    assert not service_request_allowed(resume)


def test_email_matching_cannot_transfer_request(configuration):
    user, _, candidate = owner_resume()
    assert request(candidate, user)
    _, _, career = owner_resume("career")
    assert not service_request_allowed(career)
    assert request(career)
    record_restriction(
        actor=user,
        candidate=candidate.candidate,
        kind="withdrawn",
        request_reference="candidate-only",
    )
    assert service_request_allowed(career)


def test_unknown_or_disabled_approval_and_database_failure_stay_rules_only(
    configuration, settings, monkeypatch
):
    user, _, resume = owner_resume()
    settings.LEGAL_RESUME_SERVICE_APPROVED = False
    assert request(resume, user) is None
    settings.LEGAL_RESUME_SERVICE_APPROVED = True
    monkeypatch.setattr(ResumeServiceRequest.objects, "filter", Mock(side_effect=DatabaseError()))
    assert not service_request_allowed(resume)


def test_option1_does_not_revive_legacy_consent(configuration, settings):
    _, _, resume = owner_resume()
    resume.ai_processing_consent_at = timezone.now()
    resume.ai_processing_consent_version = settings.LEGAL_RESUME_AI_VERSION
    resume.ai_processing_consent_sha256 = settings.LEGAL_RESUME_AI_SHA256
    settings.RESUME_AI_CANARY_RESUME_IDS = {resume.pk}
    assert not _resume_ai_allowed(resume)


@pytest.mark.parametrize("kind", ["refused", "withdrawn"])
def test_submission_still_succeeds_without_service_permission(configuration, client, kind):
    user, owner, resume = owner_resume()
    owner.email_verified_at = timezone.now()
    owner.phone, owner.current_company, owner.location = "9876543210", "Fictional Ltd", "Bengaluru"
    owner.total_experience, owner.current_salary_lpa, owner.expected_salary_lpa = 3, 10, 20
    owner.notice_period_days = 30
    owner.career_preferences = {"preferred_locations": ["Bengaluru"]}
    owner.save()
    resume.scan_status, resume.processing_status = "clean", "completed"
    resume.save()
    record_restriction(actor=user, candidate=owner, kind=kind, request_reference="fictional")
    client.force_authenticate(user)
    response = client.post(
        "/api/v1/candidate/profile/submit/",
        {
            "consent": True,
            "submission_accepted": True,
            "submission_version": "fictional-submit-v1",
            "resume_processing_version": "fictional-service-v1",
            "talent_network": True,
        },
        format="json",
    )
    assert response.status_code == 200, response.data
    assert not ResumeServiceRequest.objects.exists()


def test_existing_candidate_submit_records_service_request_not_ai_consent(configuration, client):
    user, owner, resume = owner_resume()
    owner.email_verified_at = timezone.now()
    owner.phone, owner.current_company, owner.location = "9876543210", "Fictional Ltd", "Bengaluru"
    owner.total_experience, owner.current_salary_lpa, owner.expected_salary_lpa = 3, 10, 20
    owner.notice_period_days = 30
    owner.career_preferences = {"preferred_locations": ["Bengaluru"]}
    owner.save()
    resume.scan_status, resume.processing_status = "clean", "completed"
    resume.save()
    client.force_authenticate(user)
    response = client.post(
        "/api/v1/candidate/profile/submit/",
        {
            "consent": True,
            "submission_accepted": True,
            "submission_version": "fictional-submit-v1",
            "resume_processing_version": "fictional-service-v1",
            "talent_network": True,
        },
        format="json",
    )
    assert response.status_code == 200, response.data
    event = ResumeServiceRequest.objects.get(resume=resume)
    assert event.action == "profile_submit" and event.actor_id == user.pk
    resume.refresh_from_db()
    assert resume.ai_processing_consent_at is None
    assert service_request_allowed(resume)


@pytest.mark.parametrize("version", ["fictional-service-v1", "stale"])
def test_career_application_uses_its_own_submission_evidence(
    configuration, client, settings, version
):
    from io import BytesIO

    from django.core.files.uploadedfile import SimpleUploadedFile
    from docx import Document

    document = Document()
    document.add_paragraph("Fictional synthetic resume. Skills: Python. Education: MRes.")
    content = BytesIO()
    document.save(content)
    settings.RESUME_HYBRID_ENABLED = True
    response = client.post(
        "/api/v1/careers/applications/",
        {
            "position": "Fictional Role",
            "name": "Fictional",
            "email": "fictional-career@example.invalid",
            "phone": "9876543210",
            "linkedin": "https://linkedin.com/in/fictional",
            "current_company": "Fictional Ltd",
            "current_location": "Bengaluru",
            "total_experience": "3",
            "notice_period_days": "30",
            "current_ctc": "10",
            "expected_ctc": "20",
            "motivation": "Fictional application only.",
            "resume_processing_version": version,
            "resume": SimpleUploadedFile(
                "fictional.docx",
                content.getvalue(),
                content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ),
        },
        format="multipart",
    )
    assert response.status_code == 201, response.data
    resume = CareerApplication.objects.get(pk=response.data["id"]).resume_versions.get()
    assert service_request_allowed(resume) == (version == "fictional-service-v1")
    assert resume.ai_processing_consent_at is None
    assert ResumeServiceRequest.objects.filter(resume=resume).exists() == (
        version == "fictional-service-v1"
    )


def test_evidence_failure_does_not_break_other_writes(configuration, monkeypatch):
    user, owner, resume = owner_resume()
    monkeypatch.setattr(
        ResumeServiceRequest.objects,
        "get_or_create",
        Mock(side_effect=DatabaseError("synthetic only")),
    )
    assert request(resume, user) is None
    owner.headline = "Manual title preserved"
    owner.save(update_fields=["headline"])
    owner.refresh_from_db()
    assert owner.headline == "Manual title preserved"


@pytest.mark.parametrize("mode,ids", [("consenting", {1}), ("canary", {1, 2, 3, 4})])
def test_requested_service_cannot_expand_beyond_controlled_canary(
    configuration, settings, mode, ids
):
    user, _, resume = owner_resume()
    assert request(resume, user)
    settings.RESUME_AI_ROLLOUT_MODE = mode
    settings.RESUME_AI_CANARY_RESUME_IDS = ids | {resume.pk}
    assert not _resume_ai_allowed(resume)


def test_future_or_mismatched_publication_cannot_authorise(configuration, settings):
    user, _, resume = owner_resume()
    settings.LEGAL_RESUME_SERVICE_EFFECTIVE_DATE = (
        timezone.localdate() + timedelta(days=1)
    ).isoformat()
    assert request(resume, user) is None
    settings.LEGAL_RESUME_SERVICE_EFFECTIVE_DATE = timezone.localdate().isoformat()
    configuration["privacy"]["unpublished"] = True
    assert request(resume, user) is None


def test_repeated_submission_does_not_queue_duplicate_processing(
    configuration, settings, monkeypatch
):
    from talent import resume_field_jobs
    from talent.resume_service_requests import queue_current_service_followup

    user, _, resume = owner_resume()
    assert request(resume, user)
    settings.RESUME_AI_CANARY_RESUME_IDS = {resume.pk}
    dispatch = Mock(return_value="queued")
    monkeypatch.setattr(resume_field_jobs, "enqueue_reprocess", dispatch)
    assert queue_current_service_followup(resume) == "queued"
    assert queue_current_service_followup(resume) == "already_queued"
    dispatch.assert_called_once()


def test_existing_validated_result_is_not_processed_again(configuration, settings, monkeypatch):
    from talent import resume_field_jobs
    from talent.resume_service_requests import queue_current_service_followup

    user, _, resume = owner_resume()
    assert request(resume, user)
    settings.RESUME_AI_CANARY_RESUME_IDS = {resume.pk}
    Resume.objects.filter(pk=resume.pk).update(
        extracted_data={"_hybrid_fields": {"ai_reason": "validated"}}
    )
    dispatch = Mock()
    monkeypatch.setattr(resume_field_jobs, "enqueue_reprocess", dispatch)
    assert queue_current_service_followup(resume) == "already_extracted"
    dispatch.assert_not_called()


def test_modified_notice_snapshot_is_not_valid_permission(configuration):
    user, _, resume = owner_resume()
    assert request(resume, user)
    ResumeServiceRequest.objects.filter(resume=resume).update(notice_text="modified snapshot")
    assert not service_request_allowed(resume)


@pytest.mark.parametrize(
    "key,value",
    [
        ("LEGAL_RESUME_SERVICE_VERSION", "draft-service-v1"),
        ("LEGAL_RESUME_SERVICE_DECISION_REFERENCE", "UNCONFIRMED_OPTION1_LEGAL_OUTCOME"),
    ],
)
def test_review_placeholders_cannot_be_activated(configuration, settings, key, value):
    user, _, resume = owner_resume()
    setattr(settings, key, value)
    assert request(resume, user) is None
