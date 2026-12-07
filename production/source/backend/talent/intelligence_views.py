"""Recruiter-only engineering evidence API; existing discovery policy remains authoritative."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.response import Response

from .intelligence_services import add_excerpt, assess_assertion, create_assertion
from .models import (
    CandidateProfile,
    EngineeringAssertion,
    EngineeringEvidence,
    EngineeringProject,
    EngineeringSignal,
    EngineeringSource,
)
from .permissions import IsRecruiter
from .throttling import RecruiterSearchRateThrottle
from .views import _recruiter_can_access_candidate


def assertion_data(assertion, include_history=True):
    return {
        "id": assertion.pk,
        "signal": assertion.signal.key,
        "signal_label": assertion.signal.label,
        "domain": assertion.signal.domain,
        "finding": assertion.finding,
        "project_context": ({
            "name": assertion.project.name,
            "employer": (assertion.project.employment.company
                         if assertion.project.employment else None),
        } if assertion.project else None),
        "origin": assertion.origin,
        "status": assertion.status,
        "revision": assertion.revision,
        "personal_contribution": assertion.personal_contribution,
        "details": assertion.details,
        "attribution": assertion.attribution,
        "date_precision": assertion.date_precision,
        "demonstrated_on": assertion.demonstrated_on,
        "last_established_at": assertion.last_established_at,
        "needs_verification": assertion.needs_verification,
        "evidence": [
            {
                "id": e.pk,
                "quote": e.quote,
                "location": e.location,
                "source_id": e.source_id,
                "kind": e.source.kind,
                "title": e.source.title,
                "url": e.source.url,
                "reviewed_at": e.source.reviewed_at,
                "review_notes": e.source.review_notes,
                "assessment_method": e.source.assessment_method,
            }
            for e in assertion.evidence.all()
        ],
        "measurements": [
            {"value": m.value, "unit": m.unit, "period": m.period, "context": m.context}
            for m in assertion.measurements.all()
        ],
        "history": (
            [
                {
                    "revision": event.revision,
                    "reason": event.reason,
                    "created_at": event.created_at,
                    "actor_id": event.actor_id,
                    "actor": event.actor.recruiter_profile.full_name
                    if event.actor and hasattr(event.actor, "recruiter_profile")
                    else event.actor.candidate_profile.full_name
                    if event.actor and hasattr(event.actor, "candidate_profile")
                    else "System",
                    "snapshot": event.snapshot,
                }
                for event in assertion.history.select_related(
                    "actor__recruiter_profile", "actor__candidate_profile"
                ).order_by(
                    "revision"
                )
            ]
            if include_history
            else []
        ),
    }


@api_view(["GET"])
@permission_classes([IsRecruiter])
def catalog(request):
    return Response(
        list(
            EngineeringSignal.objects.values(
                "key", "domain", "label", "description", "catalog_version"
            )
        )
    )


@api_view(["GET"])
@permission_classes([IsRecruiter])
def candidates(request):
    # Deliberately use exactly the direct-access policy, including matching-role visibility.
    profiles = CandidateProfile.objects.select_related("user").order_by("id")
    return Response(
        [
            {"id": c.pk, "name": c.full_name, "headline": c.headline}
            for c in profiles
            if _recruiter_can_access_candidate(request.user.recruiter_profile, c)
        ]
    )


@api_view(["GET"])
@permission_classes([IsRecruiter])
def profile(request, candidate_id):
    from .candidate_intelligence import skill_claim_data

    candidate = get_object_or_404(CandidateProfile, pk=candidate_id)
    if not _recruiter_can_access_candidate(request.user.recruiter_profile, candidate):
        return Response(status=404)
    assertions = candidate.engineering_assertions.select_related(
        "signal", "project__employment", "extraction_job"
    ).prefetch_related(
        "evidence__source", "measurements", "history"
    )
    jobs = list(
        candidate.resumes.values(
            "id",
            "version",
            "engineering_jobs__id",
            "engineering_jobs__state",
            "engineering_jobs__findings_count",
            "engineering_jobs__error_code",
            "engineering_jobs__checkpoint",
        )
    )
    for job in jobs:
        checkpoint = job.pop("engineering_jobs__checkpoint") or {}
        job["review_findings"] = checkpoint.get("review", [])
        job["review_history"] = checkpoint.get("review_history", [])
        job["sections_total"] = checkpoint.get("sections")
        job["sections_completed"] = len(checkpoint.get("completed", []))
    from .assertion_eligibility import historical_withholding_reason

    historical_withheld = []
    eligible = []
    for assertion in assertions:
        reason = historical_withholding_reason(assertion)
        if reason:
            historical_withheld.append(dict(assertion_id=assertion.pk, reason=reason,
                finding=dict(signal_key=assertion.signal.key, quote=assertion.finding)))
        else:
            eligible.append(assertion)
    assertions = eligible
    domains = {a.signal.domain for a in assertions} | {"universal"}
    signals = EngineeringSignal.objects.filter(domain__in=domains).order_by("domain", "label")
    grouped = {}
    for assertion in assertions:
        grouped.setdefault(assertion.signal.key, []).append(assertion_data(assertion))
    return Response(
        {
            "id": candidate.pk,
            "name": candidate.full_name,
            "headline": candidate.headline,
            "location": candidate.location,
            "experience": candidate.known_total_experience,
            "experience_provenance": candidate.experience_provenance,
            "skill_claims": skill_claim_data(candidate),
            "sources": [
                source_data(source)
                for source in EngineeringSource.objects.filter(
                    candidate=candidate
                ).prefetch_related("excerpts")
            ],
            "extraction_jobs": jobs,
            "historical_withheld": historical_withheld,
            "projects": list(
                candidate.engineering_projects.values(
                    "id", "name", "description", "employment_id", "started_on", "ended_on"
                )
            ),
            "signals": [
                {
                    "key": s.key,
                    "label": s.label,
                    "domain": s.domain,
                    "assertions": grouped.get(s.key, []),
                    "status": (
                        "disputed" if any(a["status"] == "disputed" for a in grouped.get(s.key, []))
                        else next((status for status in (
                            "verified", "recruiter_assessed", "supported", "unverified"
                        ) if any(a["status"] == status for a in grouped.get(s.key, []))),
                                  "not_established")
                    ),
                }
                for s in signals
            ],
        }
    )


@api_view(["POST"])
@permission_classes([IsRecruiter])
def verify(request, assertion_id):
    assertion = get_object_or_404(EngineeringAssertion, pk=assertion_id)
    if not _recruiter_can_access_candidate(request.user.recruiter_profile, assertion.candidate):
        return Response(status=404)
    from .verification_serializers import AssessmentInput

    serializer = AssessmentInput(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    ids = data["corroboration_ids"]
    evidence = list(EngineeringEvidence.objects.filter(pk__in=ids))
    if len(evidence) != len(set(ids)):
        return Response({"detail": "Evidence not found."}, status=400)
    try:
        updated = assess_assertion(
            assertion_id=assertion.pk,
            actor=request.user,
            expected_revision=data["revision"],
            status=data["status"],
            reason=data["reason"],
            corroboration=evidence,
        )
    except ValidationError as error:
        conflict = any("has changed" in message for message in error.messages)
        return Response(
            {
                "detail": " ".join(error.messages),
                "code": "revision_conflict" if conflict else "invalid_assessment",
            },
            status=409 if conflict else 400,
        )
    return Response(assertion_data(updated))


@api_view(["POST"])
@permission_classes([IsRecruiter])
@throttle_classes([RecruiterSearchRateThrottle])
def interpret_search(request):
    from .models import EngineeringSearchIntent
    from .prompt_intents import intent_data, parse_prompt

    query = request.data.get("query", "")
    if not isinstance(query, str) or not query.strip() or len(query) > 4000:
        return Response({"detail": "Enter a search prompt of 1–4000 characters."}, status=400)
    criteria, questions, notes = parse_prompt(query)
    intent = EngineeringSearchIntent.objects.create(
        recruiter=request.user.recruiter_profile,
        query=query,
        criteria=criteria,
        questions=questions,
    )
    return Response({**intent_data(intent), "notes": notes})


@api_view(["POST"])
@permission_classes([IsRecruiter])
@throttle_classes([RecruiterSearchRateThrottle])
def execute_search(request):
    from .intelligence_search import Conditions, evaluate

    if request.data.get("intent_id") is not None:
        if (
            type(request.data["intent_id"]) is not int
            or type(request.data.get("intent_revision")) is not int
        ):
            return Response(
                {"detail": "Provide a valid search interpretation and revision."}, status=400
            )
        from .models import EngineeringSearchIntent
        from .prompt_intents import intent_data

        intent = get_object_or_404(
            EngineeringSearchIntent,
            pk=request.data["intent_id"],
            recruiter=request.user.recruiter_profile,
        )
        if request.data.get("intent_revision") != intent.revision:
            return Response(
                {"detail": "Search interpretation changed. Refresh it before searching."},
                status=409,
            )
        if not intent_data(intent)["ready"]:
            return Response(
                {"detail": "Answer the clarification questions before searching."}, status=409
            )
    serializer = Conditions(data=request.data.get("criteria", {}))
    serializer.is_valid(raise_exception=True)
    criteria = serializer.validated_data
    profiles = CandidateProfile.objects.filter(profile_status="submitted").select_related("user")
    profiles = profiles.prefetch_related(Prefetch(
        "engineering_assertions",
        queryset=EngineeringAssertion.objects.select_related(
            "signal", "project__employment", "extraction_job"
        ).prefetch_related(
            "evidence__source", "measurements"
        ), to_attr="search_assertions",
    ))
    unknown_experience = Q(total_experience=0, experience_provenance="unknown")
    if criteria["min_experience"] is not None:
        profiles = profiles.filter(
            Q(total_experience__gte=criteria["min_experience"]) | unknown_experience
        )
    if criteria["max_experience"] is not None:
        profiles = profiles.filter(
            Q(total_experience__lte=criteria["max_experience"]) | unknown_experience
        )
    from .intelligence_queryset import apply_profile_constraints

    profiles = apply_profile_constraints(profiles, criteria)
    results = []
    for candidate in profiles:
        if not _recruiter_can_access_candidate(request.user.recruiter_profile, candidate):
            continue
        result = evaluate(candidate, criteria, recruiter=request.user.recruiter_profile)
        if result is not None:
            result["_candidate_object"] = candidate
            results.append(result)
    from .semantic_search import SemanticUnavailable, retrieve

    try:
        results = retrieve(criteria["problem_query"], results)
    except SemanticUnavailable as error:
        return Response({"detail": str(error), "code": "semantic_unavailable"}, status=503)
    from .evidence_ranking import rank_result

    order = {result["candidate"]["id"]: rank_result(result, criteria) for result in results}
    results.sort(key=lambda result: order[result["candidate"]["id"]], reverse=True)
    # Collapse identical resume identities in results without merging or deleting accounts.
    # A shared name alone is never enough to identify a duplicate.
    import hashlib
    import re

    seen_resume_identities = set()
    unique_results = []
    for result in results:
        candidate = result["_candidate_object"]
        source = (
            candidate.engineeringsource_set.filter(resume__isnull=False).order_by("-pk").first()
        )
        if source and source.original_text.strip():
            text = re.sub(r"\s+", " ", source.original_text).strip().casefold()
            identity = (
                candidate.full_name.strip().casefold(),
                hashlib.sha256(text.encode()).hexdigest(),
            )
            if identity in seen_resume_identities:
                continue
            seen_resume_identities.add(identity)
        unique_results.append(result)
    results = unique_results
    for result in results:
        from .serializers import CandidateProfileSerializer

        result["profile"] = CandidateProfileSerializer(
            result.pop("_candidate_object"), context={"request": request}
        ).data
        supporting = result.pop("supporting_assertions", [])
        all_assertions = result["assertions"]
        support_ids = {
            pk
            for factor in result["ranking"].get("factors", {}).values()
            for pk in factor["assertion_ids"]
        }
        chosen = {a.pk: a for a in [
            *all_assertions[:8], *result.get("semantic_matches", []), *supporting
        ]}
        chosen.update({a.pk: a for a in all_assertions if a.pk in support_ids})
        result["assertion_count"] = len(all_assertions)
        result["semantic_matches"] = [
            assertion_data(a, include_history=False) for a in result.get("semantic_matches", [])
        ]
        result["assertions"] = [assertion_data(a, include_history=False) for a in chosen.values()]
    return Response(
        {
            "results": [r for r in results if not r["review_required"]],
            "requires_verification": [r for r in results if r["review_required"]],
        }
    )


def source_data(source):
    return {
        "id": source.pk,
        "title": source.title or f"{source.kind} source #{source.pk}",
        "kind": source.kind,
        "url": source.url,
        "created_by_id": source.created_by_id,
        "created_at": source.created_at,
        "reviewed_at": source.reviewed_at,
        "assessment_method": source.assessment_method,
        "review_notes": source.review_notes,
        "observed_on": source.observed_on,
        "excerpts": [{"id": e.pk, "quote": e.quote} for e in source.excerpts.all()],
    }


@api_view(["POST"])
@permission_classes([IsRecruiter])
@transaction.atomic
def add_source(request, candidate_id):
    from .verification_serializers import SourceInput

    candidate = get_object_or_404(CandidateProfile.objects.select_for_update(), pk=candidate_id)
    if not _recruiter_can_access_candidate(request.user.recruiter_profile, candidate):
        return Response(status=404)
    serializer = SourceInput(data=request.data)
    serializer.is_valid(raise_exception=True)
    values = serializer.validated_data.copy()
    quote = values.pop("quote")
    reviewed = values.pop("reviewed")
    source = EngineeringSource.objects.create(
        candidate=candidate,
        created_by=request.user,
        reviewed_at=timezone.now() if reviewed else None,
        **values,
    )
    add_excerpt(source, quote)
    return Response(source_data(source), status=201)


@api_view(["POST"])
@permission_classes([IsRecruiter])
@transaction.atomic
def add_finding(request, candidate_id):
    from .verification_serializers import FindingInput

    candidate = get_object_or_404(CandidateProfile.objects.select_for_update(), pk=candidate_id)
    if not _recruiter_can_access_candidate(request.user.recruiter_profile, candidate):
        return Response(status=404)
    serializer = FindingInput(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    signal = get_object_or_404(EngineeringSignal, key=data["signal"])
    evidence = list(
        EngineeringEvidence.objects.filter(
            pk__in=data["evidence_ids"], source__candidate=candidate
        ).select_related("source")
    )
    if len(evidence) != len(set(data["evidence_ids"])):
        return Response({"detail": "Choose evidence belonging to this candidate."}, status=400)
    if data["origin"] in {"assessment_result", "external_evidence", "candidate_claim"} and not any(
        e.source.kind == data["origin"] for e in evidence
    ):
        return Response(
            {"detail": "The information origin must match a linked source."}, status=400
        )
    project = None
    if data["project_id"]:
        project = get_object_or_404(EngineeringProject, pk=data["project_id"], candidate=candidate)
    from .engineering_details import assertion_fields, measurements, validate_details
    from .models import EngineeringMeasurement

    details = data["details"]
    try:
        if not isinstance(details, dict):
            raise ValidationError("Provide structured details as source-backed facts.")
        text = "\n".join(e.source.original_text for e in evidence)
        validate_details(details, text)
        if any(
            fact["quote"] and not any(fact["quote"] in e.source.original_text for e in evidence)
            for fact in details.values()
        ):
            raise ValidationError("Each fact must be backed by one linked original source.")
    except ValidationError as error:
        return Response({"detail": " ".join(error.messages)}, status=400)
    fields = assertion_fields(details)
    fields["attribution"] = data["attribution"]
    if data["attribution"] != "unknown" and not details.get("personal_contribution", {}).get(
        "value"
    ):
        return Response(
            {"detail": "Link a quoted candidate contribution before assigning attribution."},
            status=400,
        )
    assertion = create_assertion(
        **fields,
        candidate=candidate,
        signal=signal,
        finding=data["finding"],
        origin=data["origin"],
        project=project,
        evidence=evidence,
        actor=request.user,
        reason=data["reason"],
        needs_verification=data["needs_verification"],
    )
    seen = set()
    for excerpt in evidence:
        for measurement in measurements(excerpt.quote):
            identity = (
                measurement["value"],
                measurement["unit"],
                measurement["period"],
                measurement["original_text"],
            )
            if identity in seen or measurement["value"].adjusted() >= 18:
                continue
            seen.add(identity)
            if len(seen) > 150:
                break
            EngineeringMeasurement.objects.create(assertion=assertion, **measurement)
    return Response(assertion_data(assertion), status=201)


@api_view(["GET"])
@permission_classes([IsRecruiter])
def source_detail(request, source_id):
    source = get_object_or_404(EngineeringSource.objects.select_related("candidate"), pk=source_id)
    if not _recruiter_can_access_candidate(request.user.recruiter_profile, source.candidate):
        return Response(status=404)
    return Response({**source_data(source), "original_text": source.original_text})


@api_view(["POST"])
@permission_classes([IsRecruiter])
@transaction.atomic
@throttle_classes([RecruiterSearchRateThrottle])
def clarify_search(request, intent_id):
    from .models import EngineeringSearchIntent
    from .prompt_intents import intent_data, resolve_question

    intent = get_object_or_404(
        EngineeringSearchIntent.objects.select_for_update(),
        pk=intent_id,
        recruiter=request.user.recruiter_profile,
    )
    if request.data.get("revision") != intent.revision:
        return Response(
            {"detail": "This interpretation changed. Reload its latest revision."}, status=409
        )
    if not isinstance(request.data.get("question_id"), str) or not isinstance(
        request.data.get("choice"), str
    ):
        return Response({"detail": "Choose a clarification question and answer."}, status=400)
    try:
        resolve_question(
            intent,
            request.data.get("question_id"),
            request.data.get("choice"),
            request.data.get("condition"),
        )
    except ValidationError as error:
        return Response({"detail": " ".join(error.messages)}, status=400)
    return Response(intent_data(intent))


@api_view(['POST'])
@permission_classes([IsRecruiter])
@transaction.atomic
def review_extraction(request, job_id):
    from .models import EngineeringExtractionJob

    job = get_object_or_404(
        EngineeringExtractionJob.objects.select_for_update().select_related('resume__candidate'),
        pk=job_id,
    )
    if not _recruiter_can_access_candidate(request.user.recruiter_profile, job.resume.candidate):
        return Response(status=404)
    index = request.data.get('index')
    decision = request.data.get('decision')
    reason = request.data.get('reason')
    entries = job.checkpoint.get('review', [])
    if (type(index) is not int or not 0 <= index < len(entries)
            or decision not in {'dismissed', 'follow_up_required'}
            or not isinstance(reason, str) or not 10 <= len(reason.strip()) <= 4000):
        return Response({'detail': 'Choose a review item, decision and reason.'}, status=400)
    checkpoint = dict(job.checkpoint)
    checkpoint['review_history'] = [*checkpoint.get('review_history', []), {
        'index': index, 'decision': decision, 'reason': reason.strip(),
        'actor_id': request.user.pk, 'created_at': timezone.now().isoformat(),
    }]
    job.checkpoint = checkpoint
    job.save(update_fields=['checkpoint'])
    return Response({'review_history': checkpoint['review_history']})
