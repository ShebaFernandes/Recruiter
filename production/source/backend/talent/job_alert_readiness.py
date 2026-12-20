"""Fail-closed checks for real matching-job email delivery."""

from email.utils import parseaddr
from urllib.parse import urlparse

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import connection

from .candidate_discovery import source_catalog as catalog


def check_job_alerts(real_delivery=False):
    issues = []
    jobs = catalog()
    if not jobs or len({row["id"] for row in jobs}) != len(jobs):
        issues.append("The reviewed publication catalog is empty or has duplicate IDs.")
    tables = set(connection.introspection.table_names())
    required = {
        "talent_candidaterolewatch",
        "talent_candidaterolealert",
        "talent_candidatesubmissionreceipt",
        "talent_candidatejobemail",
    }
    if not required <= tables:
        issues.append("Apply candidate discovery and mail migrations before starting delivery.")
    if real_delivery:
        if not settings.CANDIDATE_JOB_EMAIL_ENABLED:
            issues.append("Explicitly enable CANDIDATE_JOB_EMAIL_ENABLED for real delivery.")
        if settings.EMAIL_BACKEND not in {
            "django.core.mail.backends.smtp.EmailBackend",
            "talent.gmail_smtp.EmailBackend",
        }:
            issues.append("Real delivery requires the SMTP email backend.")
        if not all([settings.EMAIL_HOST, settings.EMAIL_HOST_USER, settings.EMAIL_HOST_PASSWORD]):
            issues.append("SMTP host and authentication credentials must be configured.")
        if settings.EMAIL_USE_TLS == settings.EMAIL_USE_SSL:
            issues.append("Select exactly one SMTP encryption mode: TLS or SSL.")
        try:
            sender = parseaddr(settings.DEFAULT_FROM_EMAIL)[1]
            validate_email(sender)
            if (
                sender.endswith((".example", ".invalid"))
                or "\n" in settings.DEFAULT_FROM_EMAIL
                or "\r" in settings.DEFAULT_FROM_EMAIL
            ):
                raise ValidationError("Example sender")
        except ValidationError:
            issues.append("Configure a real, provider-verified DEFAULT_FROM_EMAIL address.")
        origin = urlparse(settings.FRONTEND_URL)
        if (
            origin.scheme != "https"
            or not origin.hostname
            or origin.hostname in ("localhost", "127.0.0.1", "::1")
            or origin.username
            or origin.password
            or origin.query
            or origin.fragment
            or origin.path not in ("", "/")
        ):
            issues.append("Real delivery requires the production HTTPS FRONTEND_URL.")
    return issues
