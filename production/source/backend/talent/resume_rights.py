"""Deny-only rights handling, independent of any proposed lawful basis or notice."""

import hashlib

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from .models import CandidateProfile, CareerApplication, ResumeAIRestriction


def external_ai_denied(resume):
    if resume.candidate_id:
        return ResumeAIRestriction.objects.filter(candidate_id=resume.candidate_id).exists()
    if resume.career_application_id:
        return ResumeAIRestriction.objects.filter(
            career_application_id=resume.career_application_id
        ).exists()
    return True


@transaction.atomic
def record_restriction(*, actor, candidate=None, application=None, kind, request_reference):
    """Record a verified request. No public email lookup, permission grant or reprocessing."""
    from .staff_team import is_team_admin

    if (candidate is None) == (application is None):
        raise ValidationError("Exactly one owner is required.")
    if kind not in {"refused", "withdrawn"} or not request_reference.strip():
        raise ValidationError("A refusal or withdrawal and request reference are required.")
    owner = candidate if candidate is not None else application
    model = CandidateProfile if candidate is not None else CareerApplication
    own_candidate = candidate is not None and candidate.user_id == actor.pk
    permission = (
        "talent.change_candidateprofile"
        if candidate is not None
        else ("talent.change_careerapplication")
    )
    if (
        not actor.is_authenticated
        or not actor.is_active
        or not (own_candidate or (is_team_admin(actor) and actor.has_perm(permission)))
    ):
        raise PermissionDenied("Not authorised to record this request.")
    model.objects.select_for_update().get(pk=owner.pk)
    owner_filter = {"candidate": owner} if candidate is not None else {"career_application": owner}
    digest = hashlib.sha256(f"{kind}:{request_reference}".encode()).hexdigest()
    evidence, _ = ResumeAIRestriction.objects.get_or_create(
        **owner_filter,
        reference_sha256=digest,
        defaults={"kind": kind, "recorded_by": actor},
    )
    resumes = owner.resumes if candidate is not None else owner.resume_versions
    resumes.update(
        ai_processing_consent_at=None,
        ai_processing_consent_version="",
        ai_processing_consent_sha256="",
    )
    return evidence
