"""Validated evidence writes. AI extraction must use these boundaries."""

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import EngineeringAssertion, EngineeringAssertionEvent, EngineeringEvidence


def is_verification_evidence(item):
    return bool(
        item.source.kind in {"assessment_result", "external_evidence"}
        and item.source.reviewed_at
        and item.source.assessment_method.strip()
        and item.source.review_notes.strip()
        and item.source.created_by_id
        and item.quote.strip()
        and item.quote in item.source.original_text
    )


def add_excerpt(source, quote, location=None):
    if not quote.strip() or quote not in source.original_text:
        raise ValidationError("Evidence must be an exact excerpt of the original source.")
    return EngineeringEvidence.objects.create(source=source, quote=quote, location=location or {})


def _snapshot(assertion):
    return {
        "finding": assertion.finding,
        "details": assertion.details,
        "attribution": assertion.attribution,
        "demonstrated_on": assertion.demonstrated_on.isoformat()
        if assertion.demonstrated_on
        else None,
        "date_precision": assertion.date_precision,
        "origin": assertion.origin,
        "status": assertion.status,
        "revision": assertion.revision,
        "evidence_ids": list(assertion.evidence.values_list("id", flat=True)),
    }


@transaction.atomic
def create_assertion(
    *,
    candidate,
    signal,
    finding,
    origin,
    evidence,
    project=None,
    actor=None,
    status="unverified",
    reason="Initial finding",
    **fields,
):
    if project and project.candidate_id != candidate.pk:
        raise ValidationError("Project belongs to another candidate.")
    if origin not in EngineeringAssertion.Origin.values:
        raise ValidationError("Invalid information origin.")
    if status not in EngineeringAssertion.Status.values:
        raise ValidationError("Invalid verification status.")
    if status not in {"unverified", "supported"}:
        raise ValidationError("Initial findings require a separate verification action.")
    evidence = list(evidence)
    if not evidence or any(item.source.candidate_id != candidate.pk for item in evidence):
        raise ValidationError("Findings require evidence belonging to the same candidate.")
    assertion = EngineeringAssertion.objects.create(
        candidate=candidate,
        signal=signal,
        project=project,
        finding=finding,
        origin=origin,
        status=status,
        **fields,
    )
    assertion.evidence.set(evidence)
    EngineeringAssertionEvent.objects.create(
        assertion=assertion,
        actor=actor,
        revision=1,
        reason=reason,
        snapshot=_snapshot(assertion),
    )
    return assertion


@transaction.atomic
def assess_assertion(*, assertion_id, actor, expected_revision, status, reason, corroboration=()):
    from .permissions import is_approved_recruiter

    if not is_approved_recruiter(actor):
        raise ValidationError("An approved recruiter is required.")
    assertion = EngineeringAssertion.objects.select_for_update().get(pk=assertion_id)
    if assertion.revision != expected_revision:
        raise ValidationError("This finding has changed. Reload before assessing it.")
    if status not in EngineeringAssertion.Status.values or not reason.strip():
        raise ValidationError("A valid status and assessment reason are required.")
    corroboration = list(corroboration)
    if any(item.source.candidate_id != assertion.candidate_id for item in corroboration):
        raise ValidationError("Evidence belongs to another candidate.")
    if status == "verified" and len(reason.strip()) < 10:
        raise ValidationError("Explain why the selected evidence corroborates this capability.")
    if status == "verified" and not any(is_verification_evidence(item) for item in corroboration):
        raise ValidationError(
            (
                "Verification requires reviewed assessment or independent evidence "
                "with evaluation notes."
            )
        )
    assertion.evidence.add(*corroboration)
    assertion.status = status
    assertion.revision += 1
    from django.utils import timezone

    assertion.last_established_at = timezone.now()
    assertion.save(update_fields=["status", "revision", "last_established_at"])
    EngineeringAssertionEvent.objects.create(
        assertion=assertion,
        actor=actor,
        revision=assertion.revision,
        reason=reason,
        snapshot=_snapshot(assertion),
    )
    return assertion
