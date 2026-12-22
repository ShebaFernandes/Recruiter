"""Approval-bound Google signup. All release gates default to closed."""

import hashlib
import json
import secrets
import uuid
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import ValidationError

from . import google_oauth as google
from . import legal
from .models import (
    CandidateProfile,
    ExternalIdentity,
    GoogleOAuthTransaction,
    GoogleSignupEvidence,
    LegalAcceptance,
    PublishedSignupDocument,
    UserRole,
)

NOTICE_VERSION = "enter-google-signup-notice-draft-02"
MECHANISM = "enter-google-signup-button-draft-02"
METHOD = "notice_bound_google_button_v1"
NOTICE = (
    "For new accounts, selecting “Continue with Google” means you agree to ENTER’s Terms, "
    "declare that you are at least 18, and select India as your registration country. "
    "These are your declarations; Google sign-in does not verify your age or registration "
    "country for ENTER. Read our Privacy Policy."
)


SHORT_NOTICE = ""
SHORT_NOTICE_VERSION = "enter-signup-no-notice-local-v2"
SHORT_MECHANISM = "enter-signup-terms-only-local-v1"


NO_NOTICE_MECHANISM = "enter-google-signup-no-notice-production-v1"


def no_declarations():
    return settings.CANDIDATE_SIMPLE_SIGNUP_ENABLED or settings.GOOGLE_SIGNUP_NO_NOTICE_ENABLED


def notice_text():
    return SHORT_NOTICE if no_declarations() else NOTICE


def notice_version():
    if settings.GOOGLE_SIGNUP_NO_NOTICE_ENABLED:
        return "enter-google-signup-no-notice-production-v1"
    return SHORT_NOTICE_VERSION if settings.CANDIDATE_SIMPLE_SIGNUP_ENABLED else NOTICE_VERSION


def action_method(provider="google"):
    if settings.GOOGLE_SIGNUP_NO_NOTICE_ENABLED:
        return "google_signup_no_notice_v1"
    if settings.CANDIDATE_SIMPLE_SIGNUP_ENABLED:
        return "signup_button_" + provider + "_no_notice_v2"
    return METHOD


def local_terms_only_release():
    # Record direct user authorization honestly; do not relabel it as a CEO decision.
    if not settings.DEBUG or settings.APP_ENV not in {"local", "test"}:
        raise SignupUnavailable()
    raw = Path(settings.GOOGLE_SIGNUP_APPROVAL_FILE).read_bytes()
    if hashlib.sha256(raw).hexdigest() != settings.GOOGLE_SIGNUP_APPROVAL_SHA256:
        raise SignupUnavailable()
    record = json.loads(raw)
    received = parse_datetime(record.get("authorization_recorded_at", ""))
    if (
        record.get("record_type") != "direct_user_local_terms_only_authorization"
        or record.get("decision") != "approved"
        or record.get("release_scope") != "isolated_local_testing_only"
        or record.get("mechanism_id") != SHORT_MECHANISM
        or record.get("notice_sha256") != sha(SHORT_NOTICE)
        or not record.get("written_authorization")
        or not received
        or timezone.is_naive(received)
        or received > timezone.now()
        or settings.CANDIDATE_REGISTRATION_COUNTRIES
        or not legal.published()
    ):
        raise SignupUnavailable()
    docs = legal.documents()
    if any(
        record.get("documents", {}).get(p)
        != {
            "version": docs[p]["version"],
            "sha256": docs[p]["sha256"],
        }
        for p in ["terms", "privacy", "submission"]
    ):
        raise SignupUnavailable()
    return {
        "approval_sha256": settings.GOOGLE_SIGNUP_APPROVAL_SHA256,
        "notice_sha256": sha(SHORT_NOTICE),
        "documents": docs,
    }


class SignupUnavailable(Exception):
    """Configuration and audit details are never included in public error bodies."""


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def registered_production_approval(raw, approval):
    """Only exact, recorded production decisions may authorize a release."""
    if settings.APP_ENV != "production":
        return
    source = settings.BASE_DIR.parent
    registry = json.loads((source / "deploy/APPROVAL_REGISTRY.json").read_bytes())
    if registry.get("schema") != 1:
        raise SignupUnavailable()
    if approval.get("record_type") == "approved_google_candidate_registration_release":
        evidence = {}
        for name in ("management_decision", "amendment_evidence"):
            relative = Path(approval.get(f"{name}_path", ""))
            path = (source / relative).resolve()
            if relative.is_absolute() or not path.is_relative_to(source.resolve()):
                raise SignupUnavailable()
            raw_evidence = path.read_bytes()
            if hashlib.sha256(raw_evidence).hexdigest() != approval.get(f"{name}_sha256"):
                raise SignupUnavailable()
            evidence[name] = json.loads(raw_evidence)
        management = evidence["management_decision"]
        amendment = evidence["amendment_evidence"]
        if (
            management.get("decision") != "approved"
            or any(management.get("documents", {}).get(p)
                   != approval.get("documents", {}).get(p)
                   for p in ("privacy", "terms", "age", "submission"))
            or management.get("review_manifest_sha256") != approval.get("review_package_sha256")
            or amendment.get("record_type") != "user_supplied_whatsapp_amendment_evidence"
            or amendment.get("original_review_manifest_sha256")
            != approval.get("review_package_sha256")
            or "without requiring a separate written legal opinion" not in
            amendment.get("question_text", "")
            or "subject to applicable legal requirements" not in
            amendment.get("question_text", "")
            or amendment.get("reply_text") != "Okay"
        ):
            raise SignupUnavailable()
    digest = hashlib.sha256(raw).hexdigest()
    entries = registry.get("approved", {}).get("google_candidate_registration", [])
    for entry in entries:
        relative = Path(entry.get("approval_file", ""))
        path = (source / relative).resolve()
        if (
            relative.is_absolute()
            or not path.is_relative_to(source.resolve())
            or entry.get("scope") != "production new Google candidate registration only"
            or entry.get("approval_file_sha256") != digest
            or entry.get("reviewer_name") != approval.get("reviewer_name")
            or entry.get("reviewer_role") != approval.get("reviewer_role")
            or entry.get("approved_at") != approval.get("approved_at")
            or entry.get("mechanism_id") != approval.get("mechanism_id")
            or entry.get("documents") != approval.get("documents")
        ):
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest() == digest:
            return
    raise SignupUnavailable()


def release():
    if not settings.GOOGLE_SIGNUP_AUTOCREATE_ENABLED:
        raise SignupUnavailable()
    try:
        if settings.CANDIDATE_SIMPLE_SIGNUP_ENABLED:
            return local_terms_only_release()
        if not legal.published() or not settings.GOOGLE_SIGNUP_APPROVAL_SHA256:
            raise SignupUnavailable()
        raw = Path(settings.GOOGLE_SIGNUP_APPROVAL_FILE).read_bytes()
        if hashlib.sha256(raw).hexdigest() != settings.GOOGLE_SIGNUP_APPROVAL_SHA256:
            raise SignupUnavailable()
        approval = json.loads(raw)
        registered_production_approval(raw, approval)
        required = [
            "reviewer_name",
            "reviewer_role",
            "decision_reference",
            "approved_at",
            "review_package_sha256",
        ]
        if any(not isinstance(approval.get(k), str) or not approval[k].strip() for k in required):
            raise SignupUnavailable()
        scope = approval.get("release_scope")
        if scope not in {None, "local_testing_and_staging_validation"}:
            raise SignupUnavailable()
        if scope and settings.APP_ENV not in {"local", "test", "staging"}:
            raise SignupUnavailable()
        if approval.get("effective_date") and (
            approval["effective_date"] != settings.LEGAL_EFFECTIVE_DATE
        ):
            raise SignupUnavailable()
        approved_at = parse_datetime(approval["approved_at"])
        if (
            approval.get("decision") != "approved"
            or approval.get("mechanism_id") != (
                NO_NOTICE_MECHANISM if settings.GOOGLE_SIGNUP_NO_NOTICE_ENABLED else MECHANISM
            )
            or approval.get("notice_sha256") != sha(notice_text())
            or not approved_at
            or timezone.is_naive(approved_at)
            or approved_at > timezone.now()
            or approval.get("conditions") != "none"
        ):
            raise SignupUnavailable()
        # Pin the exact review package; a later policy needs its own reviewed package.
        source = settings.BASE_DIR.parent.resolve()
        relative_review = Path(approval.get(
            "review_package_path", "review/google-single-button/review-manifest.json"
        ))
        review = (source / relative_review).resolve()
        if relative_review.is_absolute() or not review.is_relative_to(source):
            raise SignupUnavailable()
        if hashlib.sha256(review.read_bytes()).hexdigest() != approval["review_package_sha256"]:
            raise SignupUnavailable()
        manifest = json.loads(review.read_bytes())
        for filename, digest in manifest["draft_files"].items():
            draft = (review.parent / filename).resolve()
            if (not draft.is_relative_to(source) or
                    hashlib.sha256(draft.read_bytes()).hexdigest() != digest):
                raise SignupUnavailable()
        docs = legal.documents()
        if manifest.get("schema") == 2 and (
            manifest.get("privacy") != {
                "version": docs["privacy"]["version"], "sha256": docs["privacy"]["sha256"]
            }
            or manifest.get("terms") != {
                "version": docs["terms"]["version"], "sha256": docs["terms"]["sha256"]
            }
            or manifest.get("resume_processing") != {
                "version": docs["resume_processing"]["version"],
                "sha256": docs["resume_processing"]["sha256"],
            }
            or manifest.get("mechanism_id") != approval.get("mechanism_id")
            or manifest.get("notice_sha256") != approval.get("notice_sha256")
        ):
            raise SignupUnavailable()
        if any(
            approval.get("documents", {}).get(p)
            != {
                "version": docs[p]["version"],
                "sha256": docs[p]["sha256"],
            }
            for p in ["terms", "privacy", "age", "submission"]
        ):
            raise SignupUnavailable()
        return {
            "approval_sha256": settings.GOOGLE_SIGNUP_APPROVAL_SHA256,
            "notice_sha256": sha(notice_text()),
            "documents": docs,
        }
    except SignupUnavailable:
        raise
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        OverflowError,
        ValidationError,
    ):
        raise SignupUnavailable() from None


def public_document(doc, purpose):
    snapshot, _ = PublishedSignupDocument.objects.get_or_create(
        purpose=purpose,
        version=doc["version"],
        sha256=doc["sha256"],
        defaults={"text": doc["text"]},
    )
    if snapshot.text != doc["text"]:
        raise SignupUnavailable()
    return (
        "/api/v1/auth/google/documents/"
        + purpose
        + "/?"
        + urlencode(
            {
                "version": snapshot.version,
                "sha256": snapshot.sha256,
            }
        )
    )


def offer(request):
    current = release()
    browser = google.read_cookie(request, google.BROWSER_COOKIE)
    if not 40 <= len(browser) <= 128:
        browser = secrets.token_urlsafe(48)
    challenge = secrets.token_urlsafe(48)
    docs = current["documents"]
    # Only approved public text is archived. Candidate records and audit-person
    # information are never exposed by the document endpoint.
    links = {p: public_document(docs[p], p) for p in ["terms", "privacy"]}
    GoogleOAuthTransaction.objects.create(
        state_hash=google.digest(challenge),
        browser_hash=google.digest(browser),
        stage="notice",
        payload=current,
        expires_at=timezone.now() + timedelta(seconds=600),
    )
    return {
        "text": notice_text(),
        "version": notice_version(),
        "challenge": challenge,
        "terms_url": links["terms"],
        "privacy_url": links["privacy"],
    }, browser


def capture(request, provider="google"):
    raw = request.data.get("notice_challenge")
    if not raw:
        return None  # Existing linked candidates may still sign in without signup evidence.
    obj = google.take(request, raw, "notice")
    current = release()
    if obj.payload != current or request.data.get("notice_version") != notice_version():
        raise ValidationError("Signup wording changed. Review the notice and start again.")
    received = timezone.now()
    return {
        **current,
        "action_id": str(uuid.uuid4()),
        "received_at": received.isoformat(),
        "notice_version": notice_version(),
        "notice_text": notice_text(),
        "method": action_method(provider),
        "age_self_declared": not no_declarations(),
        "country_code": "" if no_declarations() else "IN",
    }


def validate_action(action, provider="google"):
    current = release()
    if not action or any(action.get(k) != current[k] for k in current):
        raise SignupUnavailable()
    received = parse_datetime(action.get("received_at", ""))
    if (
        not received
        or timezone.is_naive(received)
        or not timezone.now() - timedelta(minutes=10) <= received <= timezone.now()
        or action.get("notice_text") != notice_text()
        or action.get("notice_version") != notice_version()
        or action.get("method") != action_method(provider)
        or action.get("age_self_declared") is not (not no_declarations())
        or action.get("country_code") != ("" if no_declarations() else "IN")
    ):
        raise SignupUnavailable()
    return received


def register(identity, action, request):
    validate_action(action)
    if settings.CANDIDATE_REGISTRATION_PAUSED:
        raise SignupUnavailable()
    countries = settings.CANDIDATE_REGISTRATION_COUNTRIES
    if countries and "IN" not in countries:
        raise SignupUnavailable()
    # Apply the normal shared signup quota on the callback too.
    from .throttling import SignupRateThrottle

    throttle = SignupRateThrottle()
    if not throttle.allow_request(request, None):
        raise SignupUnavailable()
    try:
        with transaction.atomic():
            if google.matching_accounts(identity["email"]).exists():
                return None  # A password signup won a race: require explicit linking.
            user = User.objects.create_user(
                username=identity["email"],
                email=identity["email"],
                password=None,
                is_active=identity["authoritative"],
            )
            UserRole.objects.create(user=user, role="candidate")
            CandidateProfile.objects.create(
                user=user,
                email=identity["email"],
                full_name=identity["full_name"],
                registration_country_code=action["country_code"],
                email_verified_at=timezone.now() if identity["authoritative"] else None,
            )
            ExternalIdentity.objects.create(user=user, subject=identity["subject"])
            record_action(user, action)
            return user
    except IntegrityError:
        # Never merge users or replace an existing identity after a concurrency conflict.
        return None


def record_action(user, action, provider="google"):
    received = validate_action(action, provider)
    docs = action["documents"]
    accepted = {}
    for purpose in legal.signup_purposes():
        doc = docs[purpose]
        accepted[purpose] = LegalAcceptance.objects.create(
            user=user,
            subject_user_id=user.pk,
            subject_joined_at=user.date_joined,
            purpose=purpose,
            version=doc["version"],
            document_text=doc["text"],
            document_sha256=doc["sha256"],
            unpublished=False,
            accepted_at=received,
        )
    GoogleSignupEvidence.objects.create(
        action_id=action["action_id"],
        terms_acceptance=accepted.get("terms"),
        subject_user=user,
        age_acceptance=accepted.get("age"),
        method=action["method"],
        received_at=received,
        account_created_at=user.date_joined,
        notice_version=action["notice_version"],
        notice_text=action["notice_text"],
        notice_sha256=sha(action["notice_text"]) if action["notice_text"] else "",
        privacy_version=docs["privacy"]["version"],
        privacy_text=docs["privacy"]["text"],
        privacy_sha256=docs["privacy"]["sha256"],
        country_code=action["country_code"],
        age_self_declared=action["age_self_declared"],
        approval_sha256=action["approval_sha256"],
    )
