"""Candidate-owned evidence review. Corrections append claims; assessments are immutable."""

import json

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .intelligence_services import add_excerpt, create_assertion
from .intelligence_views import assertion_data
from .models import EngineeringAssertion, EngineeringProject, EngineeringSource
from .permissions import IsCandidate


class Correction(serializers.Serializer):
    assertion_id = serializers.IntegerField(min_value=1)
    revision = serializers.IntegerField(min_value=1)
    correction = serializers.CharField(max_length=6000, trim_whitespace=True)


@api_view(["GET", "POST"])
@permission_classes([IsCandidate])
def evidence(request):
    candidate = request.user.candidate_profile
    if request.method == "POST":
        serializer = Correction(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with transaction.atomic():
            original = get_object_or_404(
                EngineeringAssertion.objects.select_for_update(),
                pk=data["assertion_id"],
                candidate=candidate,
            )
            if original.revision != data["revision"]:
                return Response(
                    {"detail": "Evidence changed; refresh before correcting."}, status=409
                )
            existing = EngineeringAssertion.objects.filter(
                candidate=candidate,
                signal=original.signal,
                origin="candidate_claim",
                evidence__source__title=f"Candidate correction to assertion {original.pk}",
                evidence__source__original_text=data["correction"],
                evidence__source__created_by=request.user,
            ).first()
            if existing:
                return Response(candidate_assertion_data(existing))
            source = EngineeringSource.objects.create(
                candidate=candidate,
                kind="candidate_claim",
                original_text=data["correction"],
                title=f"Candidate correction to assertion {original.pk}",
                created_by=request.user,
            )
            correction = create_assertion(
                candidate=candidate,
                signal=original.signal,
                project=original.project,
                finding=data["correction"],
                origin="candidate_claim",
                evidence=[add_excerpt(source, data["correction"])],
                actor=request.user,
                reason=f"Candidate correction to assertion {original.pk}; original preserved",
                needs_verification="Candidate correction requires review alongside original.",
            )
        return Response(candidate_assertion_data(correction), status=201)
    assertions = (
        candidate.engineering_assertions.select_related("signal", "extraction_job")
        .prefetch_related("evidence__source", "measurements", "history")
    )
    from .assertion_eligibility import historical_withholding_reason

    return Response(
        {
            "assertions": [candidate_assertion_data(a) for a in assertions
                           if not historical_withholding_reason(a)],
            "skills": skill_claim_data(candidate),
            "employments": list(candidate.work_experiences.values("id", "company", "role")),
            "projects": list(
                candidate.engineering_projects.values(
                    "id", "name", "description", "employment_id", "started_on", "ended_on"
                )
            ),
            "jobs": [
                {
                    "id": job.pk,
                    "state": job.state,
                    "error_code": job.error_code,
                    "sections_total": job.checkpoint.get("sections"),
                    "sections_completed": len(job.checkpoint.get("completed", [])),
                    "can_retry": job.state == "failed" and job.attempts < 3,
                }
                for job in candidate_engineering_jobs(candidate)
            ],
        }
    )


class ProjectEdit(serializers.Serializer):
    expected_name = serializers.CharField(max_length=240)
    expected_description = serializers.CharField(max_length=6000, allow_blank=True)
    expected_context = serializers.JSONField(required=False)
    employment_id = serializers.IntegerField(min_value=1, allow_null=True, required=False)
    started_on = serializers.DateField(allow_null=True, required=False)
    ended_on = serializers.DateField(allow_null=True, required=False)
    name = serializers.CharField(max_length=240)
    description = serializers.CharField(max_length=6000, allow_blank=True)


@api_view(["PATCH"])
@permission_classes([IsCandidate])
@transaction.atomic
def project(request, project_id):
    item = get_object_or_404(
        EngineeringProject.objects.select_for_update(),
        pk=project_id,
        candidate=request.user.candidate_profile,
    )
    if item.engineeringassertion_set.filter(status__in=["verified", "recruiter_assessed"]).exists():
        return Response(
            {"detail": "Assessed project context requires recruiter review; add a clarification."},
            status=409,
        )
    serializer = ProjectEdit(data=request.data)
    serializer.is_valid(raise_exception=True)
    if (
        item.name != serializer.validated_data["expected_name"]
        or item.description != serializer.validated_data["expected_description"]
    ):
        return Response({"detail": "Project changed; refresh before editing."}, status=409)
    from django.utils import timezone

    current_context = {
        "employment_id": item.employment_id,
        "started_on": item.started_on.isoformat() if item.started_on else None,
        "ended_on": item.ended_on.isoformat() if item.ended_on else None,
    }
    changes = {
        k: serializer.validated_data[k] for k in current_context if k in serializer.validated_data
    }
    if changes and serializer.validated_data.get("expected_context") != current_context:
        return Response({"detail": "Project context changed; refresh before editing."}, status=409)
    employment = item.employment
    if changes.get("employment_id") is not None:
        employment = item.candidate.work_experiences.filter(pk=changes["employment_id"]).first()
        if not employment:
            return Response({"detail": "Select your own employment record."}, status=400)
    elif "employment_id" in changes:
        employment = None
    start = changes.get("started_on", item.started_on)
    end = changes.get("ended_on", item.ended_on)
    if (
        start
        and start > timezone.localdate()
        or end
        and end > timezone.localdate()
        or start
        and end
        and end < start
    ):
        return Response({"detail": "Use valid demonstrated project dates."}, status=400)
    if employment and (
        start
        and employment.start_date
        and start < employment.start_date
        or end
        and employment.end_date
        and end > employment.end_date
    ):
        return Response({"detail": "Project dates fall outside this employment."}, status=400)
    # Keep established project/evidence links intact; editing never deletes assertions.
    EngineeringSource.objects.create(
        candidate=item.candidate,
        kind="candidate_claim",
        created_by=request.user,
        title=f"Project {item.pk} edit history",
        original_text=json.dumps(
            {
                "before": {"name": item.name, "description": item.description, **current_context},
                "after": serializer.validated_data,
            },
            default=str,
        ),
    )
    item.name = serializer.validated_data["name"]
    item.description = serializer.validated_data["description"]
    item.employment = employment
    item.started_on, item.ended_on = start, end
    item.save(update_fields=["name", "description", "employment", "started_on", "ended_on"])
    return Response({"id": item.pk, "name": item.name, "description": item.description})


@api_view(["POST"])
@permission_classes([IsCandidate])
@transaction.atomic
def retry(request, job_id):
    from django.utils import timezone

    from .engineering_ai import allowed
    from .models import EngineeringExtractionJob

    job = get_object_or_404(
        EngineeringExtractionJob.objects.select_for_update(),
        pk=job_id,
        resume__candidate=request.user.candidate_profile,
    )
    if (
        job.state != "failed"
        or job.attempts >= 3
        or job.resume.processing_status != "completed"
        or job.resume.scan_status != "clean"
    ):
        return Response({"detail": "This extraction cannot be retried."}, status=409)
    if job.extractor_version.startswith("ai") and not allowed(job.resume):
        return Response(
            {"detail": "AI processing is disabled or consent is unavailable."}, status=409
        )
    job.state = "queued"
    job.error_code = ""
    job.available_at = timezone.now()
    job.save(update_fields=["state", "error_code", "available_at"])
    return Response({"id": job.pk, "state": job.state}, status=202)


def candidate_engineering_jobs(candidate):
    from .models import EngineeringExtractionJob

    return EngineeringExtractionJob.objects.filter(resume__candidate=candidate).order_by("-pk")


def candidate_assertion_data(assertion):
    data = assertion_data(assertion, include_history=False)
    # Candidate review does not grant access to private recruiter assessment notes.
    own_ids = {
        e.pk
        for e in assertion.evidence.all()
        if e.source.kind == "candidate_claim"
        or e.source.created_by_id == assertion.candidate.user_id
    }
    data["restricted_evidence_count"] = len(data["evidence"]) - len(own_ids)
    data["evidence"] = [e for e in data["evidence"] if e["id"] in own_ids]
    for excerpt in data["evidence"]:
        excerpt.pop("review_notes", None)
        excerpt.pop("assessment_method", None)
    return data


class SkillClaimInput(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    stack_role = serializers.ChoiceField(choices=["", "primary", "secondary"], default="")
    years = serializers.DecimalField(
        max_digits=4, decimal_places=1, min_value=0, allow_null=True, default=None
    )
    last_used = serializers.CharField(max_length=30, allow_blank=True, default="")


@api_view(["POST"])
@permission_classes([IsCandidate])
@transaction.atomic
def skill_claim(request):
    from django.utils import timezone

    from .engineering_details import parse_demonstrated_date
    from .models import CandidateProfile, EngineeringSkillClaim

    candidate = CandidateProfile.objects.select_for_update().get(user=request.user)
    serializer = SkillClaimInput(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    last_used, precision = None, "unknown"
    if data["last_used"]:
        try:
            last_used, precision = parse_demonstrated_date(data["last_used"])
        except Exception:
            return Response(
                {"detail": "Enter an explicit last-used date or leave it unknown."}, 400
            )
        if last_used > timezone.localdate():
            return Response({"detail": "Future dates cannot establish skill use."}, status=400)
    name = data["name"].casefold()
    existing = EngineeringSkillClaim.objects.filter(
        candidate=candidate, normalized_name=name, active=True
    ).first()
    if existing and (
        existing.years, existing.last_used, existing.date_precision, existing.stack_role
    ) == (
        data["years"], last_used, precision, data["stack_role"]
    ):
        return Response({"skills": skill_claim_data(candidate)})
    EngineeringSkillClaim.objects.filter(
        candidate=candidate, normalized_name=name, active=True
    ).update(active=False)
    source = EngineeringSource.objects.create(
        candidate=candidate,
        kind="candidate_claim",
        created_by=request.user,
        title="Candidate skill claim",
        original_text=(
            f"Technology: {data['name']}\nStack role: {data['stack_role'] or 'Unknown'}"
            f"\nYears claimed: {data['years'] if data['years'] is not None else 'Unknown'}"
            f"\nLast used: {data['last_used'] or 'Unknown'}"
        ),
    )
    EngineeringSkillClaim.objects.create(
        candidate=candidate,
        source=source,
        name=data["name"],
        normalized_name=name,
        stack_role=data["stack_role"],
        years=data["years"],
        last_used=last_used,
        date_precision=precision,
    )
    if name not in {skill.casefold() for skill in candidate.skills}:
        candidate.skills = [*candidate.skills, data["name"]]
        candidate.save(update_fields=["skills", "profile_updated_at"])
    return Response({"skills": skill_claim_data(candidate)}, status=201)


def skill_claim_data(candidate):
    return [
        {
            "id": claim.pk,
            "name": claim.name,
            "stack_role": claim.stack_role,
            "years": claim.years,
            "last_used": claim.last_used,
            "date_precision": claim.date_precision,
            "source_id": claim.source_id,
            "quote": claim.source.original_text,
            "origin": "candidate_claim",
            "status": "unverified",
            "last_established_at": claim.created_at,
        }
        for claim in candidate.engineering_skill_claims.filter(active=True).order_by(
            "normalized_name"
        )
    ]
