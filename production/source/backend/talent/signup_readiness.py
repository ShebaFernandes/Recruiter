"""Read-only availability contract for the approved production signup flow."""

from django.conf import settings
from rest_framework.exceptions import ValidationError

from . import google_signup


def signup_release_evidence():
    """Inspect the exact staged release without creating candidate evidence."""
    if not (
        settings.GOOGLE_OAUTH_ENABLED
        and settings.GOOGLE_SIGNUP_AUTOCREATE_ENABLED
        and settings.GOOGLE_OAUTH_CLIENT_ID
        and settings.GOOGLE_OAUTH_CLIENT_SECRET
        and settings.GOOGLE_OAUTH_REDIRECT_URI
    ):
        return None
    try:
        release = google_signup.release()
    except (google_signup.SignupUnavailable, ValidationError, OSError):
        return None
    privacy = release["documents"]["privacy"]
    terms = release["documents"]["terms"]
    return {
        "mechanism_id": (
            google_signup.NO_NOTICE_MECHANISM if settings.GOOGLE_SIGNUP_NO_NOTICE_ENABLED
            else google_signup.MECHANISM
        ),
        "notice_version": google_signup.notice_version(),
        "notice_sha256": release["notice_sha256"],
        "approval_sha256": release["approval_sha256"],
        "privacy_version": privacy["version"],
        "privacy_sha256": privacy["sha256"],
        "terms_version": terms["version"],
        "terms_sha256": terms["sha256"],
    }


def google_signup_ready():
    """Read-only operational signal; no OAuth challenge or candidate writes."""
    return signup_release_evidence() is not None
