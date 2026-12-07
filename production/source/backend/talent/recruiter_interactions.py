"""Recruiter-scoped operational history; never engineering competence ranking input."""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .models import CandidateProfile, RecruiterInteraction
from .permissions import IsRecruiter
from .views import _recruiter_can_access_candidate


class InteractionInput(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["contact", "interview_feedback", "candidate_interest"])
    happened_on = serializers.DateField(default=timezone.localdate)
    note = serializers.CharField(min_length=10, max_length=6000)
    interest = serializers.ChoiceField(
        choices=["", "interested", "not_interested", "unknown"], default=""
    )

    def validate(self, data):
        if data["happened_on"] > timezone.localdate():
            raise serializers.ValidationError("Future dates cannot establish contact or feedback.")
        if data["kind"] == "candidate_interest" and not data["interest"]:
            raise serializers.ValidationError("Record stated interest or mark it unknown.")
        if data["kind"] != "candidate_interest" and data["interest"]:
            raise serializers.ValidationError("Interest belongs to a candidate-interest record.")
        return data


@api_view(["GET", "POST"])
@permission_classes([IsRecruiter])
def interactions(request, candidate_id):
    candidate = get_object_or_404(CandidateProfile, pk=candidate_id)
    recruiter = request.user.recruiter_profile
    if not _recruiter_can_access_candidate(recruiter, candidate):
        return Response(status=404)
    if request.method == "POST":
        serializer = InteractionInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        RecruiterInteraction.objects.create(
            candidate=candidate, recruiter=recruiter, **serializer.validated_data
        )
    return Response(
        {
            "interactions": [
                {
                    "id": item.pk,
                    "kind": item.kind,
                    "happened_on": item.happened_on,
                    "note": item.note,
                    "interest": item.interest,
                    "created_at": item.created_at,
                    "origin": "recruiter_claim",
                    "verification": "unverified",
                }
                for item in candidate.recruiter_interactions.filter(recruiter=recruiter).order_by(
                    "-happened_on", "-pk"
                )
            ]
        },
        status=201 if request.method == "POST" else 200,
    )
