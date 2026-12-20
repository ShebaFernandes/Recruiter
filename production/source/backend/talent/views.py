import hashlib
import logging
import math
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.models import Count, Q
from django.http import FileResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.authtoken.models import Token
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

from .account_security import (
    consume_account_token,
    inspect_account_token,
    local_email_shortcuts_enabled,
    recently_issued,
    send_password_reset_email,
    send_verification_email,
)
from .authentication import CsrfProtectedPublicAuthentication
from .google_oauth import reauthentication
from .models import (
    AccountActionToken,
    CandidateProfile,
    CandidateStatus,
    CandidateUpdateNotification,
    ProfileView,
    Project,
    ProjectCandidate,
    RecruiterProfile,
    Resume,
    ResumeProcessingJob,
    Search,
    UserRole,
)
from .permissions import IsCandidate, IsRecruiter, is_approved_recruiter, is_verified_candidate
from .resume_processing import can_retry_resume, enqueue_resume_job
from .search_grounding import ground_saved_search
from .search_understanding import (
    SearchUnderstandingUnavailable,
    continue_search,
    understand_search,
)
from .serializers import (
    CandidateProfileSerializer,
    NotificationSerializer,
    ProjectCandidateSerializer,
    ProjectSerializer,
    SearchSerializer,
    SignupSerializer,
)
from .services import calculate_match
from .storage_cleanup import store_private_upload
from .throttling import (
    AccountDeletionRateThrottle,
    LoginRateThrottle,
    PasswordResetConfirmRateThrottle,
    PasswordResetRateThrottle,
    RecruiterSearchRateThrottle,
    ResumeOwnershipRateThrottle,
    ResumeUploadRateThrottle,
    SignupRateThrottle,
    VerificationConsumeRateThrottle,
    VerificationRateThrottle,
)


def _identity(user):
    role = user.role_profile.role
    profile = user.candidate_profile if role == UserRole.Role.CANDIDATE else user.recruiter_profile
    identity = {"id": user.id, "email": user.email, "role": role, "full_name": profile.full_name}
    if role == UserRole.Role.CANDIDATE:
        identity["has_password"] = user.has_usable_password()
        identity["has_google"] = user.external_identities.filter(provider="google").exists()
    return identity


def _authenticated_response(user, token, response_status=status.HTTP_200_OK):
    payload = {"user": _identity(user)}
    if settings.DEBUG or settings.TESTING:
        payload["token"] = token.key
    response = Response(payload, status=response_status)
    response.set_cookie(
        settings.AUTH_COOKIE_NAME,
        token.key,
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
        domain=settings.AUTH_COOKIE_DOMAIN,
        max_age=settings.AUTH_TOKEN_TTL_SECONDS,
        path="/",
    )
    return response


def _enqueue_resume_safely(job_id):
    # PostgreSQL remains the durable outbox. A transient SQS outage must not
    # turn an already committed upload/retry into an HTTP failure: the worker's
    # dispatcher will enqueue records whose enqueued_at is still null.
    try:
        enqueue_resume_job(job_id)
    except Exception:
        return


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    return Response({"status": "ok"})


@api_view(["GET"])
@permission_classes([AllowAny])
def readiness(request):
    if settings.LEGAL_CONTENT_APPROVED:
        from . import legal

        try:
            legal.documents()
        except Exception:
            return Response(
                {"status": "not_ready", "legal_documents": "unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        return Response(
            {"status": "not_ready", "database": "unavailable"},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return Response(
        {
            "status": "ready",
            "database": "ok",
            "resume_queue": settings.RESUME_QUEUE_BACKEND,
        }
    )


@ensure_csrf_cookie
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def csrf_token(request):
    return Response({"csrfToken": get_token(request)})


@api_view(["POST"])
@authentication_classes([CsrfProtectedPublicAuthentication])
@permission_classes([AllowAny])
@throttle_classes([SignupRateThrottle])
def signup(request):
    from . import legal

    accepted = {}
    signup_action = None
    if settings.CANDIDATE_SIMPLE_SIGNUP_ENABLED:
        from . import google_signup

        if settings.CANDIDATE_REGISTRATION_PAUSED:
            return Response({"detail": "Candidate registration is temporarily paused."}, status=503)
        try:
            signup_action = google_signup.capture(request, provider="email")
            google_signup.validate_action(signup_action, provider="email")
        except google_signup.SignupUnavailable:
            return Response({"detail": "Signup requirements are unavailable."}, status=503)
    elif legal.enabled():
        accepted = {p: legal.validate_acceptance(request.data, p) for p in ["age", "terms"]}
    if request.data.get("role") == UserRole.Role.RECRUITER:
        return Response(
            {"detail": "Recruiter accounts are created by ENTER administrators."}, status=403
        )
    serializer = SignupSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    try:
        with transaction.atomic():
            user = User.objects.create_user(
                username=data["email"],
                email=data["email"],
                password=data["password"],
                is_active=False,
            )
            UserRole.objects.create(user=user, role=data["role"])
            CandidateProfile.objects.create(
                user=user,
                full_name=data["full_name"],
                email=data["email"],
                registration_country_code=data["country_code"],
            )
            if signup_action:
                google_signup.record_action(user, signup_action, provider="email")
            else:
                for purpose, doc in accepted.items():
                    legal.record(user, purpose, doc)
    except IntegrityError:
        return Response({"detail": "An account with this email already exists."}, status=400)
    try:
        verification_url = send_verification_email(user)
    except Exception:
        return Response(
            {
                "detail": (
                    "Your account was created, but the verification email could not be sent. "
                    "Use resend verification to try again."
                ),
                "requires_email_verification": True,
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    payload = {
        "detail": "Check your email to verify your candidate account.",
        "requires_email_verification": True,
    }
    if local_email_shortcuts_enabled():
        payload["local_verification_url"] = verification_url
    return Response(payload, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@authentication_classes([CsrfProtectedPublicAuthentication])
@permission_classes([AllowAny])
@throttle_classes([LoginRateThrottle])
def login(request):
    email = str(request.data.get("email", "")).strip().lower()
    password = request.data.get("password", "")
    user = authenticate(request, username=email, password=password)
    if not user:
        inactive = User.objects.filter(username__iexact=email, is_active=False).first()
        if (
            inactive and hasattr(inactive, "candidate_profile")
            and inactive.candidate_profile.email_verified_at is None
            and inactive.check_password(password)
        ):
            return Response(
                {
                    "detail": "Verify your email before logging in.",
                    "code": "email_not_verified",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response(
            {"detail": "Invalid email or password."}, status=status.HTTP_400_BAD_REQUEST
        )
    if hasattr(user, "candidate_profile") and not is_verified_candidate(user):
        return Response(
            {"detail": "Verify your email before logging in.", "code": "email_not_verified"},
            status=status.HTTP_403_FORBIDDEN,
        )
    if not hasattr(user, "candidate_profile") and not is_approved_recruiter(user):
        return Response(
            {"detail": "Recruiter access requires approval from an ENTER administrator.",
             "code": "recruiter_not_approved"}, status=403,
        )
    Token.objects.filter(user=user).delete()
    token = Token.objects.create(user=user)
    return _authenticated_response(user, token)


@api_view(["POST"])
@authentication_classes([CsrfProtectedPublicAuthentication])
@permission_classes([AllowAny])
@throttle_classes([VerificationConsumeRateThrottle])
@transaction.atomic
def verify_email(request):
    user = consume_account_token(
        request.data.get("token"), AccountActionToken.Purpose.VERIFY_EMAIL
    )
    profile = (
        CandidateProfile.objects.select_for_update().filter(
            user=user, email_verified_at__isnull=True,
        ).first() if user else None
    )
    # An already verified account may be deliberately disabled. Verification
    # must never clear that administrative decision, even with an old valid token.
    if not profile:
        return Response(
            {"detail": "This verification link is invalid or has expired."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    user.is_active = True
    user.save(update_fields=["is_active"])
    profile.email_verified_at = timezone.now()
    profile.save(update_fields=["email_verified_at", "profile_updated_at"])
    Token.objects.filter(user=user).delete()
    token = Token.objects.create(user=user)
    return _authenticated_response(user, token)


@api_view(["POST"])
@authentication_classes([CsrfProtectedPublicAuthentication])
@permission_classes([AllowAny])
@throttle_classes([VerificationRateThrottle])
def resend_verification(request):
    email = str(request.data.get("email", "")).strip().lower()
    user = User.objects.filter(
        username__iexact=email,
        candidate_profile__isnull=False,
        candidate_profile__email_verified_at__isnull=True,
    ).first()
    if (
        user
        and hasattr(user, "candidate_profile")
        and not recently_issued(user, AccountActionToken.Purpose.VERIFY_EMAIL)
    ):
        try:
            send_verification_email(user)
        except Exception:
            pass
    return Response(
        {"detail": "If an unverified candidate account exists, a verification email is on its way."}
    )


@api_view(["POST"])
@authentication_classes([CsrfProtectedPublicAuthentication])
@permission_classes([AllowAny])
@throttle_classes([PasswordResetRateThrottle])
def request_password_reset(request):
    email = str(request.data.get("email", "")).strip().lower()
    user = User.objects.filter(username__iexact=email, is_active=True).first()
    if user and user.has_usable_password() and not recently_issued(
        user, AccountActionToken.Purpose.RESET_PASSWORD
    ):
        try:
            send_password_reset_email(user)
        except Exception:
            pass
    return Response(
        {
            "detail": (
                "If an account exists for that email, password-reset instructions are on the way."
            )
        }
    )


@api_view(["POST"])
@authentication_classes([CsrfProtectedPublicAuthentication])
@permission_classes([AllowAny])
@throttle_classes([PasswordResetConfirmRateThrottle])
def confirm_password_reset(request):
    raw_token = request.data.get("token")
    action_token = inspect_account_token(raw_token, AccountActionToken.Purpose.RESET_PASSWORD)
    if not action_token or not action_token.user.has_usable_password():
        return Response(
            {"detail": "This password-reset link is invalid or has expired."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    password = str(request.data.get("password", ""))
    try:
        validate_password(password, action_token.user)
    except ValidationError as error:
        return Response({"password": list(error.messages)}, status=status.HTTP_400_BAD_REQUEST)
    user = consume_account_token(raw_token, AccountActionToken.Purpose.RESET_PASSWORD)
    if not user:
        return Response(
            {"detail": "This password-reset link is invalid or has expired."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    user.set_password(password)
    user.save(update_fields=["password"])
    Token.objects.filter(user=user).delete()
    AccountActionToken.objects.filter(
        user=user,
        purpose=AccountActionToken.Purpose.RESET_PASSWORD,
        used_at__isnull=True,
    ).update(used_at=timezone.now())
    return Response({
        "detail": "Your password has been reset. You can now log in.",
        "role": user.role_profile.role if hasattr(user, "role_profile") else None,
    })


@api_view(["POST"])
def logout(request):
    Token.objects.filter(user=request.user).delete()
    response = Response(status=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(
        settings.AUTH_COOKIE_NAME,
        domain=settings.AUTH_COOKIE_DOMAIN,
        path="/",
        samesite=settings.AUTH_COOKIE_SAMESITE,
    )
    from . import google_oauth

    for name in (
        google_oauth.BROWSER_COOKIE, google_oauth.PENDING_COOKIE, google_oauth.PROOF_COOKIE,
    ):
        response.delete_cookie(google_oauth.cookie_name(name), path="/", samesite="Lax")
    return response


@api_view(["GET"])
def me(request):
    return Response(_identity(request.user))


def _notify_recruiters_of_candidate_update(profile, change_type, resume=None, message=""):
    recruiters = [
        recruiter
        for recruiter in RecruiterProfile.objects.all()
        if _recruiter_can_access_candidate(recruiter, profile)
    ]
    if change_type == CandidateUpdateNotification.ChangeType.PROFILE:
        CandidateUpdateNotification.objects.filter(
            recruiter__in=recruiters,
            candidate=profile,
            resume__isnull=True,
            change_type=CandidateUpdateNotification.ChangeType.PROFILE,
            is_read=False,
        ).delete()
        message = message or "Profile updated"
    else:
        message = "Updated resume"
    CandidateUpdateNotification.objects.bulk_create(
        [
            CandidateUpdateNotification(
                recruiter=recruiter,
                candidate=profile,
                resume=resume,
                change_type=change_type,
                message=message,
            )
            for recruiter in recruiters
        ],
        ignore_conflicts=True,
    )


@api_view(["GET", "PATCH"])
@permission_classes([IsCandidate])
@transaction.atomic
def candidate_profile(request):
    from . import legal
    # Keep the profile and resume status in the same snapshot as a worker finishes.
    profile = CandidateProfile.objects.select_for_update().get(user=request.user)
    if request.method == "PATCH":
        from copy import deepcopy

        from .candidate_experience import profile_values, record_candidate_edits

        before = profile_values(profile)
        before_preferences = deepcopy(profile.career_preferences)
        before_build_lead = profile.build_lead_preference
        previous_strongest = profile.career_preferences.get("strongest_skills")
        was_submitted = profile.profile_status == CandidateProfile.ProfileStatus.SUBMITTED
        previous_experience_count = profile.work_experiences.count()
        serializer = CandidateProfileSerializer(
            profile, data=request.data, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        after = profile_values(profile)
        if (before != after or before_preferences != profile.career_preferences
                or before_build_lead != profile.build_lead_preference):
            legal.activity(profile)
        edited_fields = {field for field in before if before[field] != after[field]}
        if previous_strongest != profile.career_preferences.get("strongest_skills"):
            edited_fields.add("skills")
        record_candidate_edits(profile, edited_fields)
        if (
            was_submitted
            and not legal.enabled()
            and profile.profile_status == CandidateProfile.ProfileStatus.SUBMITTED
            and serializer.validated_data
        ):
            changed_fields = set(serializer.validated_data)
            if "work_experiences" in changed_fields:
                message = (
                    "New experience added"
                    if profile.work_experiences.count() > previous_experience_count
                    else "Experience updated"
                )
            elif changed_fields.intersection(
                {"notice_period_days", "work_preferences", "visibility", "employment_type"}
            ):
                message = "Availability changed"
            else:
                message = "Profile updated"
            _notify_recruiters_of_candidate_update(
                profile, change_type="profile", message=message
            )
    return Response(CandidateProfileSerializer(profile, context={"request": request}).data)


@api_view(["POST"])
@permission_classes([IsCandidate])
@transaction.atomic
def submit_candidate_profile(request):
    from . import legal

    accepted = None
    if legal.enabled():
        accepted = legal.validate_acceptance(request.data, "submission")
    profile = request.user.candidate_profile
    interests = None
    if "desired_role" in request.data:
        interests = CandidateProfileSerializer(
            profile,
            data={"career_preferences": {"desired_role": request.data["desired_role"]}},
            partial=True,
        )
        interests.is_valid(raise_exception=True)
        if not interests.validated_data["career_preferences"]["desired_role"].strip():
            return Response(
                {"desired_role": "Tell us what job you are looking for before submitting."},
                status=status.HTTP_400_BAD_REQUEST,
            )
    serializer = CandidateProfileSerializer(profile, context={"request": request})
    missing = serializer.data["submission_missing_fields"]
    if missing:
        return Response(
            {
                "detail": "Complete the required profile details before submitting.",
                "missing_fields": missing,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    current_consent = (
        profile.submission_consent_at
        and profile.submission_consent_version == settings.SUBMISSION_CONSENT_VERSION
    )
    if not accepted and request.data.get("consent") is not True and not current_consent:
        return Response(
            {"detail": "Confirm profile-sharing consent before submitting."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if interests is not None:
        interests.validated_data["career_preferences"]["desired_role"] = (
            interests.validated_data["career_preferences"]["desired_role"].strip()
        )
        interests.save()
        # A requested job accompanies general applications; listed-job applications
        # use their opportunity record. Do not depend on transient browser storage.
        profile.talent_network_role = (
            interests.validated_data["career_preferences"]["desired_role"]
        )
        profile.save(update_fields=["talent_network_role", "profile_updated_at"])
    if request.data.get("talent_network") is True and not profile.talent_network_role:
        # Record the explicit network path without inventing or replacing career preferences.
        profile.talent_network_role = (
            (profile.career_preferences.get("desired_role") or "").strip() or "Not specified"
        )
        profile.save(update_fields=["talent_network_role", "profile_updated_at"])
    if profile.profile_status != CandidateProfile.ProfileStatus.SUBMITTED or not current_consent:
        now = timezone.now()
        profile.profile_status = CandidateProfile.ProfileStatus.SUBMITTED
        profile.submitted_at = now
        profile.submission_consent_at = now
        profile.submission_consent_version = settings.SUBMISSION_CONSENT_VERSION
        profile.save(
            update_fields=[
                "profile_status",
                "submitted_at",
                "submission_consent_at",
                "submission_consent_version",
                "profile_updated_at",
            ]
        )
    if accepted:
        legal.record(request.user, "submission", accepted)
        # Do not relabel a new submission instruction as legacy sharing consent.
        profile.submission_consent_at = None
        profile.submission_consent_version = ""
        profile.save(update_fields=["submission_consent_at", "submission_consent_version"])
    if settings.LEGAL_RESUME_SERVICE_APPROVED:
        from .resume_service_requests import queue_current_service_followup, record_service_request

        latest = profile.resumes.order_by("-version", "-pk").first()
        if latest and record_service_request(
            latest, action="profile_submit", actor=request.user,
            submitted_version=request.data.get("resume_processing_version"),
        ):
            transaction.on_commit(lambda: queue_current_service_followup(latest))
    legal.activity(profile)
    from .submission_receipts import acknowledge
    resume = profile.resumes.first()
    acknowledge(f'profile:{profile.pk}:resume:{resume.pk if resume else 0}',
                request.user.email, profile.full_name)
    return Response(CandidateProfileSerializer(profile, context={"request": request}).data)


@api_view(["DELETE"])
@permission_classes([IsCandidate])
@throttle_classes([AccountDeletionRateThrottle])
def delete_candidate_account(request):
    from . import legal
    if request.data.get("confirmation") != "DELETE":
        return Response(
            {"detail": "Type DELETE to confirm permanent account deletion."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not reauthentication(request, "delete_account"):
        return Response(
            {"detail": "Verify your identity again with Google or your current password."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    with transaction.atomic():
        # Cascading delete signals write the storage cleanup outbox in this transaction.
        # Access is revoked immediately; storage outages cannot leave a half-deleted account.
        CandidateProfile.objects.select_for_update().get(user=request.user)
        deletion = legal.request_deletion(request.user)
        from .models import DeletedAccountTombstone

        DeletedAccountTombstone.objects.get_or_create(
            subject_user_id=request.user.pk, subject_joined_at=request.user.date_joined,
        )
        deletion.purge_storage_versions = True
        deletion.save(update_fields=["purge_storage_versions"])
        request.user.delete()
        from .storage_cleanup import schedule_cleanup

        for key in deletion.storage_keys:
            schedule_cleanup(key, purge_versions=True)
        deletion.account_deleted_at = timezone.now()
        deletion.save(update_fields=["account_deleted_at"])
    response = Response(status=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(
        settings.AUTH_COOKIE_NAME,
        path="/",
        domain=settings.AUTH_COOKIE_DOMAIN,
        samesite=settings.AUTH_COOKIE_SAMESITE,
    )
    from . import google_oauth

    for name in (
        google_oauth.BROWSER_COOKIE, google_oauth.PENDING_COOKIE, google_oauth.PROOF_COOKIE,
    ):
        response.delete_cookie(google_oauth.cookie_name(name), path="/", samesite="Lax")
    return response


@api_view(["POST"])
@permission_classes([IsCandidate])
@parser_classes([MultiPartParser, FormParser])
@throttle_classes([ResumeUploadRateThrottle])
def resume_upload(request):
    from . import legal

    ai_consent = str(request.data.get("resume_ai_accepted", "")).lower() == "true"
    ai_consent_document = None
    if ai_consent:
        try:
            ai_consent_document = legal.documents().get("resume_ai")
        except OSError:
            ai_consent_document = None
        if not ai_consent_document:
            return Response(
                {"detail": "AI resume processing consent is not currently available."},
                status=status.HTTP_409_CONFLICT,
            )
        legal.validate_acceptance(
            {
                "resume_ai_accepted": True,
                "resume_ai_version": request.data.get("resume_ai_version"),
            },
            "resume_ai",
            ai_consent_document,
        )
    uploaded = request.FILES.get("file")
    if not uploaded:
        return Response({"detail": "Choose a resume file."}, status=status.HTTP_400_BAD_REQUEST)
    outstanding = ResumeProcessingJob.objects.filter(
        state__in=[ResumeProcessingJob.State.QUEUED, ResumeProcessingJob.State.PROCESSING]
    ).count()
    if outstanding >= settings.RESUME_QUEUE_MAX_OUTSTANDING:
        return Response(
            {"detail": "Resume processing is busy. Please try again shortly."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    extension = Path(uploaded.name).suffix.lower()
    if extension not in {".pdf", ".docx"}:
        return Response(
            {"detail": "Unsupported resume format. Upload a PDF or DOCX file."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    signature = uploaded.read(5)
    uploaded.seek(0)
    expected_signature = b"%PDF-" if extension == ".pdf" else b"PK"
    if not signature.startswith(expected_signature):
        return Response(
            {"detail": "The uploaded file content does not match its PDF or DOCX extension."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if uploaded.size > settings.RESUME_MAX_BYTES:
        max_megabytes = settings.RESUME_MAX_BYTES // (1024 * 1024)
        return Response(
            {"detail": f"Resume exceeds the {max_megabytes} MB limit."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    digest = hashlib.sha256()
    for chunk in uploaded.chunks():
        digest.update(chunk)
    uploaded.seek(0)
    profile = request.user.candidate_profile
    stored_name = store_private_upload(uploaded, "quarantine", uploaded.name)
    with transaction.atomic():
        profile = CandidateProfile.objects.select_for_update().get(pk=profile.pk)
        latest_resume = profile.resumes.order_by("-version", "-uploaded_at").first()
        version = latest_resume.version + 1 if latest_resume else 1
        resume = Resume.objects.create(
            candidate=profile,
            file=stored_name,
            original_name=Path(uploaded.name).name[:255],
            file_sha256=digest.hexdigest(),
            version=version,
            processing_status=Resume.ProcessingStatus.UPLOADED,
            scan_status=Resume.ScanStatus.QUARANTINED,
            ai_processing_consent_at=timezone.now() if ai_consent else None,
            ai_processing_consent_version=(
                ai_consent_document["version"] if ai_consent_document else ""
            ),
            ai_processing_consent_sha256=(
                ai_consent_document["sha256"] if ai_consent_document else ""
            ),
        )
        job = ResumeProcessingJob.objects.create(
            resume=resume,
            max_attempts=settings.RESUME_JOB_MAX_ATTEMPTS,
        )
        legal.activity(profile)

        def dispatch():
            try:
                enqueue_resume_job(job.pk)
            except Exception:
                # The PostgreSQL job is the durable outbox. A worker/dispatcher
                # will publish it when the queue becomes available again.
                pass

        transaction.on_commit(dispatch)
    return Response(
        CandidateProfileSerializer(profile, context={"request": request}).data,
        status=status.HTTP_202_ACCEPTED,
    )


@api_view(["POST"])
@permission_classes([IsCandidate])
@throttle_classes([ResumeOwnershipRateThrottle])
def confirm_resume_ownership(request, resume_id):
    """Bind an authenticated ownership declaration to one clean file version.

    This clears only an identity uncertainty. Employment still requires the
    worker's independent source-evidence validation on a candidate retry.
    """
    from .candidate_experience import can_confirm_resume_identity

    if request.data.get("confirmation") is not True:
        return Response({"detail": "Confirm that this exact file is your resume."},
                        status=status.HTTP_400_BAD_REQUEST)
    if not reauthentication(request, "confirm_resume"):
        return Response({"detail": "Your password is incorrect."},
                        status=status.HTTP_400_BAD_REQUEST)
    try:
        requested_version = int(request.data.get("version"))
    except (TypeError, ValueError):
        return Response({"detail": "Choose the exact resume version."},
                        status=status.HTTP_400_BAD_REQUEST)
    resume = Resume.objects.select_related("candidate__user").filter(
        pk=resume_id, candidate__user=request.user,
    ).first()
    if not resume:
        return Response(status=status.HTTP_404_NOT_FOUND)
    if (resume.version != requested_version
            or resume.processing_status != Resume.ProcessingStatus.COMPLETED
            or resume.scan_status != Resume.ScanStatus.CLEAN
            or not can_confirm_resume_identity(resume, resume.candidate)):
        return Response({"detail": "This resume is not eligible for ownership confirmation."},
                        status=status.HTTP_409_CONFLICT)
    digest = hashlib.sha256()
    size = 0
    with resume.file.open("rb") as source:
        for chunk in iter(lambda: source.read(64 * 1024), b""):
            size += len(chunk)
            if size > settings.RESUME_MAX_BYTES:
                return Response({"detail": "The stored resume exceeds the safe size limit."},
                                status=status.HTTP_409_CONFLICT)
            digest.update(chunk)
    with transaction.atomic():
        profile = CandidateProfile.objects.select_for_update().get(user=request.user)
        locked = Resume.objects.select_for_update().get(pk=resume.pk, candidate=profile)
        latest = profile.resumes.order_by("-version").first()
        if (latest.pk != locked.pk or locked.version != requested_version
                or locked.processing_status != Resume.ProcessingStatus.COMPLETED
                or locked.scan_status != Resume.ScanStatus.CLEAN
                or not can_confirm_resume_identity(locked, profile)):
            return Response({"detail": "This resume is no longer eligible."},
                            status=status.HTTP_409_CONFLICT)
        calculated = digest.hexdigest()
        if locked.file_sha256 and locked.file_sha256 != calculated:
            return Response({"detail": "The stored file no longer matches its upload."},
                            status=status.HTTP_409_CONFLICT)
        locked.file_sha256 = calculated
        locked.ownership_confirmed_file_sha256 = calculated
        locked.ownership_confirmed_at = timezone.now()
        data = dict(locked.extracted_data or {})
        outcome = dict(data.get("_employment_outcome") or {})
        outcome.update({"status": "review_required",
                        "reason_code": "identity_confirmed_offline_retry_available"})
        data["_employment_outcome"] = outcome
        locked.extracted_data = data
        locked.save(update_fields=[
            "file_sha256", "ownership_confirmed_file_sha256", "ownership_confirmed_at",
            "extracted_data",
        ])
    response = Response(
        CandidateProfileSerializer(profile, context={"request": request}).data,
    )
    response["Cache-Control"] = "private, no-store"
    return response


@api_view(["POST"])
@permission_classes([IsCandidate])
@throttle_classes([ResumeUploadRateThrottle])
def retry_resume_processing(request, resume_id):
    try:
        resume = request.user.candidate_profile.resumes.select_related(
            "processing_job"
        ).get(pk=resume_id)
    except Resume.DoesNotExist:
        return Response(status=status.HTTP_404_NOT_FOUND)
    if resume.scan_status == Resume.ScanStatus.INFECTED:
        return Response(
            {"detail": "This file did not pass the security scan. Upload a different resume."},
            status=status.HTTP_409_CONFLICT,
        )
    if not can_retry_resume(resume):
        return Response(
            {"detail": "This resume is not eligible for another processing attempt."},
            status=status.HTTP_409_CONFLICT,
        )
    with transaction.atomic():
        job = ResumeProcessingJob.objects.select_for_update().get(resume=resume)
        # Recheck under the same lease lock as the worker. Concurrent clicks
        # must never reset an already queued/processing attempt.
        resume.refresh_from_db()
        if job.state not in {ResumeProcessingJob.State.FAILED,
                             ResumeProcessingJob.State.COMPLETED} or not can_retry_resume(resume):
            return Response(
                {"detail": "This job is already queued, processing, or cannot be retried."},
                status=status.HTTP_409_CONFLICT,
            )
        job.state = ResumeProcessingJob.State.QUEUED
        job.phase = ""
        job.attempts = 0
        job.available_at = timezone.now()
        job.locked_at = None
        job.enqueued_at = None
        job.last_error = ""
        job.completed_at = None
        job.save()
        data = dict(resume.extracted_data or {})
        data['_rules_only_retry'] = True
        data['_candidate_retry_count'] = data.get('_candidate_retry_count', 0) + 1
        resume.extracted_data = data
        resume.processing_status = Resume.ProcessingStatus.QUEUED
        resume.scan_status = Resume.ScanStatus.QUARANTINED
        resume.processing_error = ""
        resume.save(
            update_fields=[
                "processing_status",
                "scan_status",
                "processing_error",
                "extracted_data",
                "processing_updated_at",
            ]
        )
        transaction.on_commit(lambda: _enqueue_resume_safely(job.pk))
    return Response(
        CandidateProfileSerializer(resume.candidate, context={"request": request}).data,
        status=status.HTTP_202_ACCEPTED,
    )


@api_view(["GET"])
def resume_download(request, resume_id):
    from .candidate_experience import resume_identity_issue

    try:
        resume = Resume.objects.select_related("candidate__user").get(pk=resume_id)
    except Resume.DoesNotExist:
        return Response(status=status.HTTP_404_NOT_FOUND)
    is_owner = resume.candidate.user_id == request.user.id
    recruiter = getattr(request.user, "recruiter_profile", None)
    if not is_owner and not (
        recruiter and _recruiter_can_access_candidate(recruiter, resume.candidate)
    ):
        # Match the unknown-ID response so this endpoint cannot be used to
        # enumerate private resume records.
        return Response(status=status.HTTP_404_NOT_FOUND)
    if not is_owner and resume_identity_issue(resume, resume.candidate):
        return Response(status=status.HTTP_404_NOT_FOUND)
    if (
        resume.scan_status != Resume.ScanStatus.CLEAN
        or resume.processing_status != Resume.ProcessingStatus.COMPLETED
    ):
        return Response(status=status.HTTP_404_NOT_FOUND)
    try:
        response = FileResponse(
            resume.file.open("rb"), as_attachment=True, filename=resume.original_name
        )
    except FileNotFoundError:
        response = Response(status=status.HTTP_404_NOT_FOUND)
    except (OSError, BotoCoreError, ClientError) as error:
        # Never log exception text, object keys or the original document filename.
        logging.getLogger(__name__).warning(
            "private_resume_download_unavailable category=%s", type(error).__name__
        )
        response = Response(
            {"detail": "Resume download is temporarily unavailable. Please retry."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
        response["Retry-After"] = "30"
    response["Cache-Control"] = "private, no-store"
    return response


@api_view(["GET", "POST"])
@permission_classes([IsRecruiter])
def projects(request):
    recruiter = request.user.recruiter_profile
    if request.method == "POST":
        serializer = ProjectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(recruiter=recruiter)
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    items = recruiter.projects.annotate(
        candidate_count=Count("memberships", distinct=True),
        search_count=Count("search", distinct=True),
    ).order_by("-created_at")
    return Response(ProjectSerializer(items, many=True).data)


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([IsRecruiter])
def project_detail(request, project_id):
    try:
        project = request.user.recruiter_profile.projects.get(pk=project_id)
    except Project.DoesNotExist:
        return Response(status=404)
    if request.method == "DELETE":
        project.delete()
        return Response(status=204)
    if request.method == "PATCH":
        serializer = ProjectSerializer(project, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
    memberships = project.memberships.select_related("candidate").prefetch_related(
        "candidate__work_experiences", "candidate__resumes"
    )
    memberships = [
        item
        for item in memberships
        if _recruiter_can_access_candidate(request.user.recruiter_profile, item.candidate)
    ]
    return Response(
        {
            "project": ProjectSerializer(
                Project.objects.annotate(
                    candidate_count=Count("memberships", distinct=True),
                    search_count=Count("search", distinct=True),
                ).get(pk=project.pk)
            ).data,
            "candidates": ProjectCandidateSerializer(
                memberships, many=True, context={"request": request}
            ).data,
            "searches": SearchSerializer(project.search_set.all()[:20], many=True).data,
        }
    )


@api_view(["POST", "DELETE"])
@permission_classes([IsRecruiter])
def project_candidate(request, project_id, candidate_id=None):
    try:
        project = request.user.recruiter_profile.projects.get(pk=project_id)
    except Project.DoesNotExist:
        return Response(status=404)
    target_id = candidate_id or request.data.get("candidate_id")
    try:
        candidate = CandidateProfile.objects.get(pk=target_id)
    except (CandidateProfile.DoesNotExist, TypeError, ValueError):
        return Response(status=404)
    if not _recruiter_can_access_candidate(request.user.recruiter_profile, candidate):
        return Response(status=404)
    if request.method == "DELETE":
        deleted, _ = ProjectCandidate.objects.filter(
            project=project, candidate=candidate
        ).delete()
        return Response(status=204 if deleted else 404)
    membership, created = ProjectCandidate.objects.get_or_create(
        project=project, candidate=candidate
    )
    return Response(
        ProjectCandidateSerializer(membership, context={"request": request}).data,
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


@api_view(["GET", "POST"])
@permission_classes([IsRecruiter])
@throttle_classes([RecruiterSearchRateThrottle])
def searches(request):
    recruiter = request.user.recruiter_profile
    if request.method == "GET":
        return Response(SearchSerializer(recruiter.searches.all()[:20], many=True).data)
    query = str(request.data.get("query", ""))
    if not query.strip():
        return Response({"detail": "Describe the candidate you are looking for."}, status=400)
    try:
        interpretation = understand_search(query)
    except SearchUnderstandingUnavailable as exc:
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
        return Response(
            {"detail": str(exc), "code": exc.code},
            status=exc.status_code,
            headers=headers,
        )
    search = Search.objects.create(
        recruiter=recruiter,
        project_id=request.data.get("project") or None,
        query=query,
        criteria=interpretation.criteria,
        state=(
            Search.State.NEEDS_CLARIFICATION
            if interpretation.follow_up_question
            else Search.State.COMPLETE
        ),
        follow_up_question=interpretation.follow_up_question,
        follow_up_options=interpretation.follow_up_options,
        understanding_source=interpretation.source,
        understanding_model=interpretation.model,
    )
    return Response(SearchSerializer(search).data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([IsRecruiter])
@throttle_classes([RecruiterSearchRateThrottle])
def search_answer(request, search_id):
    try:
        search = request.user.recruiter_profile.searches.get(pk=search_id)
    except Search.DoesNotExist:
        return Response(status=404)
    answer = str(request.data.get("answer", "")).strip()
    if not answer:
        return Response({"detail": "Answer the clarification question to continue."}, status=400)
    pending_question = ground_saved_search(search)[1] or search.follow_up_question
    try:
        interpretation = continue_search(
            search.query,
            search.criteria,
            pending_question,
            answer,
            history=search.clarification_history,
        )
    except SearchUnderstandingUnavailable as exc:
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
        return Response(
            {"detail": str(exc), "code": exc.code},
            status=exc.status_code,
            headers=headers,
        )
    search.criteria = interpretation.criteria
    search.follow_up_question = interpretation.follow_up_question
    search.follow_up_options = interpretation.follow_up_options
    search.understanding_source = interpretation.source
    search.understanding_model = interpretation.model
    search.clarification_history = [
        *search.clarification_history,
        {"question": pending_question, "answer": answer},
    ]
    search.state = (
        Search.State.NEEDS_CLARIFICATION
        if search.follow_up_question
        else Search.State.COMPLETE
    )
    search.save(
        update_fields=[
            "criteria",
            "state",
            "follow_up_question",
            "follow_up_options",
            "understanding_source",
            "understanding_model",
            "clarification_history",
            "updated_at",
        ]
    )
    return Response(SearchSerializer(search).data)


def _filtered_candidates(criteria, params, recruiter=None):
    candidates = CandidateProfile.objects.select_related("user").prefetch_related(
        "work_experiences", "resumes"
    ).filter(
        profile_status=CandidateProfile.ProfileStatus.SUBMITTED,
        submission_consent_at__isnull=False,
    ).exclude(
        Q(visibility="") | Q(visibility=CandidateProfile.Visibility.NOT_LOOKING)
    ).exclude(
        user__legalacceptance__purpose__in=["terms", "submission"]
    )
    explicit_location = str(params.get("location") or "").strip()
    location = explicit_location or str(criteria.get("location") or "").strip()
    if location and (explicit_location or not criteria.get("remote_ok")):
        candidates = candidates.filter(location__iexact=location)

    def selected(field):
        value = params.get(field)
        return criteria.get(field) if value in (None, "") else value

    minimum = _numeric_filter(selected("min_experience"), "minimum experience")
    maximum = _numeric_filter(
        selected("max_experience"), "maximum experience"
    )
    notice = _numeric_filter(
        selected("notice_period_days"),
        "notice period",
    )
    minimum_salary = _numeric_filter(params.get("min_salary_lpa"), "minimum compensation")
    salary = _numeric_filter(
        selected("max_salary_lpa"),
        "maximum compensation",
    )
    if minimum is not None and maximum is not None and minimum > maximum:
        raise ValueError("Minimum experience cannot exceed maximum experience.")
    if minimum_salary is not None and salary is not None and minimum_salary > salary:
        raise ValueError("Minimum compensation cannot exceed maximum compensation.")
    # Legacy matching-only visibility has no review group: unknown cannot grant sharing.
    if minimum is not None or maximum is not None:
        candidates = candidates.exclude(total_experience=0, experience_provenance="unknown")
    if minimum not in (None, ""):
        candidates = candidates.filter(total_experience__gte=minimum)
    if maximum not in (None, ""):
        candidates = candidates.filter(total_experience__lte=maximum)
    if notice not in (None, ""):
        candidates = candidates.filter(notice_period_days__lte=notice)
    if minimum_salary is not None:
        candidates = candidates.filter(expected_salary_lpa__gte=minimum_salary)
    if salary not in (None, ""):
        candidates = candidates.filter(expected_salary_lpa__lte=salary)
    role = str(params.get("role") or criteria.get("role") or "").strip()
    if role:
        role = role.replace(" Engineer", "")
        candidates = candidates.filter(Q(headline__icontains=role) | Q(summary__icontains=role))
    employment_type = str(
        params.get("employment_type") or criteria.get("employment_type") or ""
    ).strip()
    if employment_type:
        candidates = candidates.filter(employment_type__iexact=employment_type)
    stage_filter = str(params.get("stage", "")).strip()
    if stage_filter:
        if not recruiter:
            raise ValueError("A recruiter is required for recruiting-stage filters.")
        if stage_filter == "viewed":
            candidates = candidates.filter(profileview__recruiter=recruiter)
        elif stage_filter == "unviewed":
            candidates = candidates.exclude(profileview__recruiter=recruiter)
        elif stage_filter in CandidateStatus.Status.values:
            candidates = candidates.filter(
                candidatestatus__recruiter=recruiter,
                candidatestatus__status=stage_filter,
            )
        else:
            raise ValueError("Choose a valid recruiting stage filter.")

    skills_value = params.get("skills") or params.get("skill")
    requested_skills = (
        [item.strip() for item in str(skills_value).split(",") if item.strip()]
        if skills_value
        else criteria.get("skills") or []
    )
    preference_value = params.get("work_preferences") or params.get("work_preference")
    requested_preferences = (
        [item.strip() for item in str(preference_value).split(",") if item.strip()]
        if preference_value
        else criteria.get("work_preferences") or []
    )
    if connection.vendor == "postgresql":
        # Keep the existing case-insensitive semantics while filtering inside
        # PostgreSQL instead of materialising every candidate in Python.
        if requested_skills:
            for value in requested_skills:
                candidates = candidates.extra(
                    where=[
                        "EXISTS (SELECT 1 FROM jsonb_array_elements_text("
                        "talent_candidateprofile.skills) AS skill(value) "
                        "WHERE LOWER(skill.value) = LOWER(%s))"
                    ],
                    params=[value],
                )
        if requested_preferences:
            placeholders = ", ".join(["%s"] * len(requested_preferences))
            candidates = candidates.extra(
                where=[
                    "EXISTS (SELECT 1 FROM jsonb_array_elements_text("
                    "talent_candidateprofile.work_preferences) AS preference(value) "
                    f"WHERE LOWER(preference.value) IN ({placeholders}))"
                ],
                params=[value.casefold() for value in requested_preferences],
            )
        return list(candidates.distinct())

    # SQLite remains useful for lightweight local tooling, but production and
    # all readiness tests use PostgreSQL.
    candidate_list = list(candidates)
    if requested_skills:
        requested = {value.casefold() for value in requested_skills}
        candidate_list = [
            candidate
            for candidate in candidate_list
            if requested.issubset({value.casefold() for value in candidate.skills})
        ]
    if requested_preferences:
        requested = {value.casefold() for value in requested_preferences}
        candidate_list = [
            candidate
            for candidate in candidate_list
            if requested.intersection(
                {value.casefold() for value in candidate.work_preferences}
            )
        ]
    return candidate_list


def _numeric_filter(value, label):
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        raise ValueError(f"Enter a valid number for {label}.")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Enter a valid number for {label}.") from exc
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{label.title()} must be a finite, non-negative number.")
    return number


def _recruiter_can_access_candidate(recruiter, candidate):
    """Apply candidate-controlled discovery rules to direct recruiter access."""
    if not is_approved_recruiter(recruiter.user):
        return False
    from .models import LegalAcceptance

    if LegalAcceptance.objects.filter(
        user=candidate.user, purpose__in=["terms", "submission"],
    ).exists():
        return False  # New acceptance is not sharing permission, even with preview mode off.
    if candidate.profile_status != CandidateProfile.ProfileStatus.SUBMITTED:
        return False
    if not candidate.submission_consent_at:
        return False
    if candidate.visibility == CandidateProfile.Visibility.NOT_LOOKING:
        return False
    if candidate.visibility == CandidateProfile.Visibility.APPROVED_RECRUITERS:
        return True
    if candidate.visibility != CandidateProfile.Visibility.MATCHING_ROLES:
        return False
    for search in recruiter.searches.filter(state=Search.State.COMPLETE):
        criteria, clarification = ground_saved_search(search)
        if not clarification and any(
            item.pk == candidate.pk for item in _filtered_candidates(criteria, {})
        ):
            return True
    return False


@api_view(["GET"])
@permission_classes([IsRecruiter])
@throttle_classes([RecruiterSearchRateThrottle])
def search_results(request, search_id):
    try:
        search = request.user.recruiter_profile.searches.get(pk=search_id)
    except Search.DoesNotExist:
        return Response(status=404)
    if search.state != Search.State.COMPLETE:
        return Response({"detail": "This search needs clarification first."}, status=409)
    safe_criteria, clarification = ground_saved_search(search)
    if clarification:
        return Response({"detail": clarification}, status=409)
    try:
        candidates = _filtered_candidates(
            safe_criteria, request.query_params, request.user.recruiter_profile
        )
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=400)
    data = []
    for candidate in candidates:
        score, reasons = calculate_match(candidate, safe_criteria)
        data.append(
            {
                "candidate": CandidateProfileSerializer(
                    candidate, context={"request": request}
                ).data,
                "match_score": score,
                "match_reasons": reasons,
            }
        )
    data.sort(key=lambda row: row["match_score"], reverse=True)
    return Response({"search": SearchSerializer(search).data, "count": len(data), "results": data})


@api_view(["GET"])
@permission_classes([IsRecruiter])
def candidate_detail(request, candidate_id):
    try:
        candidate = CandidateProfile.objects.prefetch_related(
            "work_experiences", "resumes"
        ).get(pk=candidate_id)
    except CandidateProfile.DoesNotExist:
        return Response(status=404)
    if not _recruiter_can_access_candidate(request.user.recruiter_profile, candidate):
        return Response(status=404)
    ProfileView.objects.update_or_create(
        recruiter=request.user.recruiter_profile, candidate=candidate
    )
    return Response(CandidateProfileSerializer(candidate, context={"request": request}).data)


@api_view(["PUT", "DELETE"])
@permission_classes([IsRecruiter])
@transaction.atomic
def candidate_status(request, candidate_id):
    try:
        candidate = CandidateProfile.objects.get(pk=candidate_id)
    except CandidateProfile.DoesNotExist:
        return Response(status=404)
    recruiter = request.user.recruiter_profile
    if not _recruiter_can_access_candidate(recruiter, candidate):
        return Response(status=404)
    if request.method == "DELETE":
        from .models import RecruiterInteraction

        previous = CandidateStatus.objects.filter(recruiter=recruiter, candidate=candidate).first()
        if previous:
            RecruiterInteraction.objects.create(
                recruiter=recruiter, candidate=candidate, kind="status_change",
                happened_on=timezone.localdate(),
                note=f"Cleared stage {previous.status}. {previous.reason} {previous.note}",
            )
        CandidateStatus.objects.filter(recruiter=recruiter, candidate=candidate).delete()
        return Response(status=204)
    value = request.data.get("status")
    if value not in CandidateStatus.Status.values:
        return Response({"detail": "Choose a valid recruiting stage."}, status=400)
    reason, note = request.data.get("reason", ""), request.data.get("note", "")
    if (not isinstance(reason, str) or not isinstance(note, str)
            or len(reason) > 180 or len(note) > 6000):
        return Response(
            {"detail": "Use a reason up to 180 and a note up to 6,000 characters."}, status=400
        )
    from .models import RecruiterInteraction

    previous = CandidateStatus.objects.filter(recruiter=recruiter, candidate=candidate).first()
    if previous:
        RecruiterInteraction.objects.create(
            recruiter=recruiter, candidate=candidate, kind="status_change",
            happened_on=previous.updated_at.date(),
            note=f"Previous stage {previous.status}. {previous.reason} {previous.note}",
        )
    item, _ = CandidateStatus.objects.update_or_create(
        recruiter=recruiter,
        candidate=candidate,
        defaults={
            "status": value,
            "reason": reason,
            "note": note,
        },
    )
    from .models import RecruiterInteraction

    RecruiterInteraction.objects.create(
        recruiter=recruiter, candidate=candidate,
        kind="contact" if value == CandidateStatus.Status.CONTACTED else "status_change",
        happened_on=timezone.localdate(),
        note=f"Recorded stage {value}. {item.reason} {item.note}",
    )
    return Response(
        {
            "candidate": candidate.id,
            "status": item.status,
            "reason": item.reason,
            "note": item.note,
        }
    )


@api_view(["POST"])
@permission_classes([IsRecruiter])
def candidate_compare(request):
    ids = request.data.get("candidate_ids", [])
    if not isinstance(ids, list) or not 2 <= len(ids) <= 4:
        return Response({"detail": "Choose between 2 and 4 candidates."}, status=400)
    candidates = CandidateProfile.objects.filter(id__in=ids).prefetch_related(
        "work_experiences", "resumes"
    )
    candidates = [
        candidate
        for candidate in candidates
        if _recruiter_can_access_candidate(request.user.recruiter_profile, candidate)
    ]
    return Response(
        CandidateProfileSerializer(candidates, many=True, context={"request": request}).data
    )


@api_view(["GET"])
@permission_classes([IsRecruiter])
def notifications(request):
    recruiter = request.user.recruiter_profile
    items = [
        item
        for item in recruiter.notifications.select_related("candidate")[:100]
        if _recruiter_can_access_candidate(recruiter, item.candidate)
    ][:50]
    return Response(NotificationSerializer(items, many=True).data)


@api_view(["POST"])
@permission_classes([IsRecruiter])
def notification_read(request, notification_id):
    updated = request.user.recruiter_profile.notifications.filter(pk=notification_id).update(
        is_read=True
    )
    return Response(status=204 if updated else 404)


@api_view(["POST"])
@permission_classes([IsCandidate])
@transaction.atomic
def resume_candidate_visibility(request):
    """Explicit preference change, never an inferred sharing/legal acceptance."""
    profile = CandidateProfile.objects.select_for_update().get(user=request.user)
    visibility = request.data.get("visibility")
    if request.data.get("confirmed") is not True or visibility not in {
        CandidateProfile.Visibility.APPROVED_RECRUITERS,
        CandidateProfile.Visibility.MATCHING_ROLES,
    }:
        return Response({"detail": "Confirm who may discover your profile."}, status=400)
    if profile.profile_status != CandidateProfile.ProfileStatus.SUBMITTED:
        return Response({"detail": "Submit your profile before resuming visibility."}, status=409)
    profile.visibility = visibility
    preferences = dict(profile.career_preferences)
    if preferences.get("availability") == "Not looking right now":
        preferences["availability"] = "Open to the right opportunity"
    profile.career_preferences = preferences
    profile.save(update_fields=["visibility", "career_preferences", "profile_updated_at"])
    # Do not invent, renew or broaden submission/recruiter-sharing consent.
    return Response(CandidateProfileSerializer(profile, context={"request": request}).data)
