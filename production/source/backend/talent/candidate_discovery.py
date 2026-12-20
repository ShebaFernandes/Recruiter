"""Owner-only discovery, resume feedback and in-account role alerts."""

import json
import re
from pathlib import Path

from django.db import transaction
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .discovery_models import CandidateRoleAlert, CandidateRoleWatch
from .models import CandidateProfile
from .permissions import IsCandidate


def source_catalog():
    return json.loads((Path(__file__).parent / "data/public_opportunities.json").read_text())


def catalog():
    from .job_publishing import published_additions
    return source_catalog() + published_additions()


ALIASES = {
    "golang": "go",
    "react.js": "react",
    "reactjs": "react",
    "postgres": "postgresql",
    "k8s": "kubernetes",
    "bangalore": "bengaluru",
    "onsite": "on-site",
    "work from office": "on-site",
    "wfo": "on-site",
    "work from home": "remote",
}


def normal(value):
    value = str(value).lower().strip()
    return ALIASES.get(value, value)


def contains(text, term):
    return f" {normal(term)} " in f" {re.sub(r'[^a-z0-9+#.]+', ' ', normal(text))} "


def match_role(role, profile):
    prefs = profile.career_preferences or {}
    skills = {normal(s) for s in [*profile.skills, *prefs.get("strongest_skills", [])] if s}
    matched = sorted(
        s
        for s in skills
        if any(
            contains(r, s) or any(normal(part) == s for part in re.split(r"\s*/\s*", r))
            for r in role["skills"]
        )
    )
    desired = prefs.get("desired_role", "")
    title_match = bool(
        desired and (contains(role["title"], desired) or contains(desired, role["title"]))
    )
    reasons = [f"Relevant skills: {', '.join(matched[:4])}"] if matched else []
    cautions = []
    score = min(60, len(matched) * 15) + (25 if title_match else 0)
    if title_match:
        reasons.append(f"Matches your preferred role: {desired}")
    experience_match = None
    years = str(profile.total_experience if profile.total_experience is not None else "").strip()
    requirement = role["experience"]
    interval = re.match(r"(\d+(?:\.\d+)?)\s*[–—-]\s*(\d+(?:\.\d+)?)", requirement)
    minimum = re.match(r"(\d+(?:\.\d+)?)\s*\+", requirement)
    exact = re.fullmatch(r"(\d+(?:\.\d+)?)\s+years?", requirement, re.I)
    if re.fullmatch(r"\d+(?:\.\d+)?", years) and (interval or minimum or exact):
        fits = (
            float(interval[1]) <= float(years) <= float(interval[2])
            if interval
            else float(years) >= float(minimum[1])
            if minimum
            else float(years) == float(exact[1])
        )
        experience_match = fits
        if fits:
            score += 10
            reasons.append("Your experience fits the published requirement")
        else:
            score -= 8
            cautions.append(f"Experience to review: {requirement}; your profile: {years} years")
    locations = prefs.get("preferred_locations", [])
    if locations:
        if any(
            normal(p) == normal(r)
            for p in locations
            for r in re.split(r"\s*[/,]\s*", role["location"])
        ):
            score += 5
            reasons.append("Matches a preferred location")
        else:
            cautions.append(f"Location to review: {role['location']}")
    modes = [
        normal(p) for p in profile.work_preferences if normal(p) in ("remote", "hybrid", "on-site")
    ]
    if modes and role["mode"]:
        if normal(role["mode"]) in modes:
            score += 5
            reasons.append(f"Matches your work preference: {role['mode']}")
        else:
            cautions.append(f"Work mode to review: {role['mode']}")
    return {
        "opportunity_id": role["id"],
        "score": score,
        "reasons": reasons,
        "cautions": cautions,
        "relevant": bool(matched or title_match),
        "skills_match": bool(matched),
        "experience_match": experience_match,
    }


@api_view(["GET"])
@permission_classes([IsCandidate])
def recommendations(request):
    profile = CandidateProfile.objects.get(user=request.user)
    from .role_alert_delivery import active_catalog

    resume = profile.resumes.first()
    ready = bool(
        resume and resume.scan_status == "clean" and resume.processing_status == "completed"
    )
    matches = []
    for role in active_catalog().values():
        match = match_role(role, profile)
        match["relevant"] = bool(
            ready and match["skills_match"] and match["experience_match"] is True
        )
        matches.append(match)
    return Response({"ready": ready, "matches": sorted(matches, key=lambda row: -row["score"])})


@api_view(["GET"])
@permission_classes([IsCandidate])
def resume_feedback(request):
    profile = CandidateProfile.objects.get(user=request.user)
    resume = profile.resumes.first()
    if not resume or resume.processing_status != "completed" or resume.scan_status != "clean":
        return Response(
            {
                "ready": False,
                "suggestions": [
                    "Upload a CV and wait for its security scan and processing to finish."
                ],
            }
        )
    text = resume.extracted_data.get("raw_text", "")
    suggestions, strengths = [], []
    if re.search(r"(?im)^\s*(professional )?summary\b", text):
        strengths.append("Your CV includes a summary section.")
    else:
        suggestions.append("CV: Consider a short summary of your existing experience and focus.")
    if re.search(r"\d+\s*(%|percent|users|customers|hours|million)", text, re.I):
        strengths.append("Your CV contains measurable detail; verify its accuracy and context.")
    else:
        suggestions.append(
            "CV: Add measurable outcomes where you can verify them; never invent numbers."
        )
    if not re.search(r"(?im)^\s*projects?\b", text):
        suggestions.append(
            "CV: Consider describing a real project and your individual contribution."
        )
    if not profile.skills:
        suggestions.append(
            "ENTER profile: Add skills you have actually used; this does not edit your CV."
        )
    if not profile.phone:
        suggestions.append(
            "ENTER profile: Add a current phone number separately if you want it saved."
        )
    return Response(
        {
            "ready": True,
            "resume_id": resume.pk,
            "suggestions": suggestions,
            "strengths": strengths,
            "basis": "Rule-based checks of extracted CV text and saved profile; no AI rewrite.",
        }
    )


class WatchInput(serializers.Serializer):
    enabled = serializers.BooleanField()


@api_view(["GET", "PUT"])
@permission_classes([IsCandidate])
def role_watch(request):
    profile = CandidateProfile.objects.get(user=request.user)
    from .role_alert_delivery import active_catalog, cancel_watch, eligible_profile, enqueue_matches

    roles = list(active_catalog().values())
    with transaction.atomic():
        watch, _ = CandidateRoleWatch.objects.get_or_create(candidate=profile)
        watch = CandidateRoleWatch.objects.select_for_update().get(pk=watch.pk)
        if request.method == "PUT":
            data = WatchInput(data=request.data)
            data.is_valid(raise_exception=True)
            enabled = data.validated_data["enabled"]
            if enabled and not watch.enabled:
                resume = profile.resumes.first()
                if (
                    not resume
                    or resume.processing_status != "completed"
                    or resume.scan_status != "clean"
                ):
                    return Response({"detail": "Upload and process your CV first."}, status=400)
                if not eligible_profile(profile):
                    return Response(
                        {
                            "detail": "Your account needs a verified sign-in email "
                            "before matching-job emails can be enabled."
                        },
                        status=400,
                    )
                watch.enabled = True
                enqueue_matches(watch, roles, "initial")
                watch.seen_ids = sorted(set(watch.seen_ids) | {role["id"] for role in roles})
            if not enabled:
                cancel_watch(watch)
            else:
                watch.enabled = True
                watch.save()
    alerts = list(
        CandidateRoleAlert.objects.filter(candidate=profile)
        .order_by("-created_at")
        .values("opportunity_id", "created_at")
    )
    return Response(
        {
            "enabled": watch.enabled,
            "channel": "email",
            "alerts": alerts,
            "initial_matches": CandidateRoleAlert.objects.filter(
                candidate=profile, delivery__kind="initial", email_state__in=["pending", "retry"]
            ).count(),
        }
    )
