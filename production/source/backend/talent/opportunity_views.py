from django.db import transaction
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .candidate_discovery import source_catalog
from .candidate_experience import resume_identity_issue
from .contact_fields import PhoneField
from .models import CandidateProfile, OpportunityApplication, OpportunityPosting
from .permissions import IsCandidate

OPPORTUNITY_IDS = [role["id"] for role in source_catalog()]


class ApplicationSerializer(serializers.Serializer):
    opportunity_id = serializers.CharField(max_length=100)
    note = serializers.CharField(max_length=5000, required=False, allow_blank=True)

    def validate_opportunity_id(self, value):
        from .role_alert_delivery import active_catalog

        if value not in active_catalog():
            raise serializers.ValidationError("This opportunity is no longer available.")
        return value


@api_view(["GET", "POST"])
@permission_classes([IsCandidate])
def apply(request):
    if request.method == "GET":
        rows = (
            OpportunityApplication.objects.filter(candidate__user=request.user)
            .order_by("-created_at")
            .values("id", "opportunity_id", "created_at")
        )
        return Response(list(rows))
    profile = CandidateProfile.objects.get(user=request.user)
    if profile.profile_status != CandidateProfile.ProfileStatus.SUBMITTED:
        return Response({"detail": "Submit your candidate profile before applying."}, status=400)
    try:
        PhoneField().run_validation(profile.phone)
    except serializers.ValidationError:
        return Response(
            {"phone": ["Add a valid phone number to your profile before applying."]}, status=400
        )
    from .current_location import validate_current_location

    try:
        validate_current_location(profile.location)
    except serializers.ValidationError:
        return Response({"detail": "Confirm one current location before applying."}, status=400)
    if not profile.current_company.strip():
        return Response({"detail": "Confirm your current company before applying."}, status=400)
    latest = profile.resumes.first()
    if not latest or latest.processing_status != "completed" or latest.scan_status != "clean":
        return Response({"detail": "Upload and process your resume before applying."}, status=400)
    if resume_identity_issue(latest, profile):
        return Response({"detail": "Confirm resume ownership before applying."}, status=400)
    with transaction.atomic():
        reference = request.data.get("opportunity_id", "")
        if isinstance(reference, str) and reference.startswith("job-"):
            # Serializes application acceptance with close/publish without rewriting old applications.
            list(OpportunityPosting.objects.select_for_update().filter(reference=reference))
        serializer = ApplicationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application, created = OpportunityApplication.objects.get_or_create(
            candidate=CandidateProfile.objects.get(user=request.user),
            opportunity_id=serializer.validated_data["opportunity_id"],
            defaults={
                "note": serializer.validated_data.get("note", ""),
                "submitted_resume": latest,
            },
        )
    if created:
        from .opportunity_catalog import opportunity_title
        from .submission_receipts import acknowledge

        acknowledge(
            f"opportunity:{application.pk}",
            request.user.email,
            profile.full_name,
            opportunity_title(application.opportunity_id),
        )
    return Response(
        {
            "id": application.pk,
            "detail": (
                "Your application has been received."
                if created
                else "You have already applied for this role."
            ),
        },
        status=201 if created else 200,
    )
