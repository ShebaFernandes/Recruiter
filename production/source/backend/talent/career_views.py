"""Public career applications with private resume storage."""

from pathlib import Path

from django.conf import settings
from django.db import connection, transaction
from rest_framework import serializers
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    parser_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .authentication import CsrfProtectedPublicAuthentication
from .contact_fields import LPAField, PhoneField
from .hiring_views import validate_attachment
from .models import CareerApplication, EnquiryNotification
from .storage_cleanup import store_private_upload
from .throttling import HiringEnquiryRateThrottle


class CareerApplicationSerializer(serializers.Serializer):
    position = serializers.CharField(max_length=400, required=False, allow_blank=True)
    name = serializers.CharField(max_length=180)
    email = serializers.EmailField()
    phone = PhoneField()
    linkedin = serializers.URLField(max_length=500)
    current_ctc = LPAField(label="Current CTC (LPA)")
    expected_ctc = LPAField(label="Expected CTC (LPA)")
    current_company = serializers.CharField(max_length=180)
    current_location = serializers.CharField(max_length=120)
    total_experience = serializers.DecimalField(
        max_digits=4, decimal_places=1, min_value=0, max_value=70
    )
    notice_period_days = serializers.ChoiceField(choices=[0, 15, 30, 45, 60, 90])
    motivation = serializers.CharField(max_length=5000)

    def validate_current_location(self, value):
        from .current_location import validate_current_location
        return validate_current_location(value)
    resume = serializers.FileField()

    def validate_resume(self, value):
        return validate_attachment(value, require_job_description=False)


@api_view(["POST"])
@authentication_classes([CsrfProtectedPublicAuthentication])
@permission_classes([AllowAny])
@parser_classes([MultiPartParser, FormParser])
@throttle_classes([HiringEnquiryRateThrottle])
def career_application(request):
    serializer = CareerApplicationSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = dict(serializer.validated_data)
    resume = data.pop("resume")
    # Voluntary, versioned consent is separate from submitting a job application.
    # Reuse the Candidate upload's legal document; never infer consent from a CV.
    consent_document = None
    if str(request.data.get("resume_ai_accepted", "")).lower() == "true":
        from . import legal

        try:
            consent_document = legal.documents().get("resume_ai")
        except OSError:
            consent_document = None
        if not consent_document:
            return Response(
                {"detail": "AI resume processing consent is not currently available."}, status=409
            )
        legal.validate_acceptance(
            {"resume_ai_accepted": True,
             "resume_ai_version": request.data.get("resume_ai_version")},
            "resume_ai", consent_document,
        )
    # Serialize the same normalized identity/job before checking or storing a resume.
    # Existing historic records remain intact; repeat submissions create no file or mail.
    data["email"] = data["email"].strip().lower()
    data["position"] = " ".join(data.get("position", "").split())
    with transaction.atomic():
        import hashlib
        key = int.from_bytes(hashlib.sha256(
            (data["email"] + "\0" + data["position"].casefold()).encode()
        ).digest()[:8], "big", signed=True)
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [key])
        if CareerApplication.objects.filter(
            email__iexact=data["email"], position__iexact=data["position"]
        ).exists():
            return Response({"detail": "You have already applied for this job."}, status=400)
        request_digest = ""
        if settings.LEGAL_RESUME_SERVICE_APPROVED:
            hasher = hashlib.sha256()
            for chunk in resume.chunks():
                hasher.update(chunk)
            request_digest = hasher.hexdigest()
            resume.seek(0)
        stored_name = store_private_upload(resume, "career-applications", resume.name)
        application = CareerApplication.objects.create(
            **data,
            resume=stored_name,
            original_filename=Path(resume.name).name[:255],
        )
        if settings.RESUME_HYBRID_ENABLED:
            from .resume_field_jobs import queue_career_resume
            version = queue_career_resume(
                application, consent_document=consent_document, file_sha256=request_digest
            )
            if settings.LEGAL_RESUME_SERVICE_APPROVED:
                from .resume_service_requests import record_service_request

                record_service_request(
                    version, action="career_submit",
                    submitted_version=request.data.get("resume_processing_version"),
                )
        EnquiryNotification.objects.create(career_application=application)
        from .submission_receipts import acknowledge
        acknowledge(f'career:{application.pk}', application.email, application.name,
                    application.position)
    return Response(
        {"id": application.pk, "detail": "Thank you. Your application has been received."},
        status=201,
    )
