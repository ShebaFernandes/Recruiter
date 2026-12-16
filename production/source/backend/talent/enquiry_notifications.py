"""Deliver internal enquiry alerts without delaying or losing form submissions."""

import logging
import os
import socket
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from .models import EnquiryNotification

logger = logging.getLogger(__name__)
CLAIM_SECONDS = 120
MAX_ATTEMPTS = 8
NON_DELIVERING_BACKENDS = {
    "django.core.mail.backends.locmem.EmailBackend",
    "django.core.mail.backends.console.EmailBackend",
    "django.core.mail.backends.filebased.EmailBackend",
    "django.core.mail.backends.dummy.EmailBackend",
}


DETAIL_LABELS = {
    "role": "Role",
    "team_focus": "Team focus",
    "role_title": "Leadership role",
    "location": "Location",
    "location_mode": "Location / work mode",
    "headcount": "Headcount",
    "departments": "Departments",
    "deadline": "Hiring deadline",
    "phone": "Phone number",
    "self_description": "Contact role",
    "how_soon": "Hiring timeline",
    "how_soon_details": "Timeline details",
    "founder_role": "Contact role",
    "website": "Company website",
    "product": "Product / business",
    "categories": "Hiring requirements",
    "people_count": "People required",
    "cash_range": "Cash compensation",
    "equity_range": "Equity range",
    "start_month": "Start month",
    "outcome": "Expected outcome",
    "confidential": "Confidential search",
    "compensation": "Compensation",
}


def _line(label, value):
    if value in (None, "", []):
        return []
    if isinstance(value, bool):
        value = "Yes" if value else "No"
    elif isinstance(value, list):
        value = ", ".join(str(item) for item in value)
    # User-entered multiline text stays inside its labelled field in the plain-text email.
    text = str(value).replace("\r", "").replace("\n", "\n  ")
    return [f"{label}: {text}"]


def _message(notification):
    if notification.hiring_enquiry_id:
        enquiry = notification.hiring_enquiry
        subject = f"New {enquiry.get_kind_display()} request #{enquiry.pk}"
        path = reverse("admin:talent_hiringenquiry_change", args=[enquiry.pk])
        label = "Hiring enquiries"
        details = [f"Form: {enquiry.get_kind_display()}"]
        for key, field_label in DETAIL_LABELS.items():
            details.extend(_line(field_label, enquiry.details.get(key)))
        details.extend(_line("Message / additional information", enquiry.notes))
        attachment_count = enquiry.attachments.count()
        if attachment_count:
            details.append(f"Uploaded JDs: {attachment_count} (attached to this email)")
    elif notification.transition_enquiry_id:
        enquiry = notification.transition_enquiry
        subject = f"New employee transition request #{enquiry.pk}"
        path = reverse("admin:talent_employeetransitionenquiry_change", args=[enquiry.pk])
        label = "Employee transition enquiries"
        details = ["Form: Support impacted employees"]
        for field_label, value in [
            ("Contact role", enquiry.role),
            ("Phone number", enquiry.phone),
            ("People impacted", enquiry.people_impacted),
            ("Last working day", enquiry.last_working_day),
            ("Preferred contact method", enquiry.get_reach_method_display()),
            ("Message / situation", enquiry.situation),
        ]:
            details.extend(_line(field_label, value))
        if enquiry.employee_list:
            details.append("Employee list: uploaded (view securely in Admin)")
    else:
        return _career_application_message(notification.career_application)

    # Normal production Admin is on the public website origin; do not use the old :8443 link.
    origin = (
        settings.FRONTEND_URL
        if settings.APP_ENV == "production"
        else settings.PRIVATE_ADMIN_ORIGIN or "http://127.0.0.1:8010"
    )
    location = (
        f"{origin.rstrip('/')}{path}" if origin else f"Django admin → {label} → #{enquiry.pk}"
    )
    lines = [
        "A new request is waiting for review.",
        "",
        *details[:1],
        f"Reference: #{enquiry.pk}",
        f"Company: {enquiry.company}",
        f"Contact name: {enquiry.full_name}",
        f"Work email: {enquiry.work_email}",
        f"Submitted: {timezone.localtime(enquiry.created_at).isoformat()}",
        *details[1:],
        "",
        f"Open it in admin: {location}",
        (
            "Uploaded JDs are attached; you can also view or download them in Admin."
            if notification.hiring_enquiry_id
            else "Uploaded file contents are available only to authorized staff in Admin."
        ),
    ]
    return subject, "\n".join(lines) + "\n"


def _career_application_message(application):
    subject = f"New career application #{application.pk}"
    path = reverse("admin:talent_careerapplication_change", args=[application.pk])
    origin = (
        settings.FRONTEND_URL
        if settings.APP_ENV == "production"
        else settings.PRIVATE_ADMIN_ORIGIN or "http://127.0.0.1:8010"
    )
    location = (
        f"{origin.rstrip('/')}{path}"
        if origin
        else f"Django admin → Career applications → #{application.pk}"
    )
    details = []
    details.extend(_line("Position", application.position))
    lines = [
        "A new career application is waiting for review.",
        "",
        f"Reference: #{application.pk}",
        f"Applicant name: {application.name}",
        f"Email: {application.email}",
        f"Phone: {application.phone}",
        f"LinkedIn: {application.linkedin}",
        *details,
        f"Submitted: {timezone.localtime(application.created_at).isoformat()}",
        "",
        f"Open it in admin: {location}",
        "The motivation statement and resume are available only to authorized staff in Admin.",
    ]
    return subject, "\n".join(lines) + "\n"


def _failure_code(exc, phase):
    """Return a bounded diagnostic code; never log exception text or submitted content."""
    if phase == "message":
        return (
            "message_attribute_error" if isinstance(exc, AttributeError) else "message_build_error"
        )
    if phase == "attachment":
        return (
            "attachment_attribute_error"
            if isinstance(exc, AttributeError)
            else "attachment_read_error"
        )
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "email_timeout"
    if isinstance(exc, ConnectionError):
        return "email_connection_error"
    if isinstance(exc, AttributeError):
        return "email_backend_attribute_error"
    if isinstance(exc, RuntimeError):
        return "email_backend_rejected"
    return "email_backend_error"


def process_pending_notifications(limit=20, *, allow_local_backend=False):
    """Claim, send, and retry pending alerts. Returns (sent, failed)."""
    if not settings.ENQUIRY_NOTIFICATION_EMAILS:
        return 0, 0
    if settings.EMAIL_BACKEND in NON_DELIVERING_BACKENDS and not allow_local_backend:
        return 0, 0

    # Historical alerts stay held until their delivery is separately approved.
    raw_hold_ids = os.environ.get("ENQUIRY_NOTIFICATION_HOLD_IDS", "")
    tokens = [item.strip() for item in raw_hold_ids.split(",") if item.strip()]
    if any(not item.isascii() or not item.isdecimal() or int(item) < 1 for item in tokens):
        raise ValueError("Invalid notification hold configuration; delivery stopped")
    held_ids = {int(item) for item in tokens}

    sent_count = failed_count = 0
    for _ in range(limit):
        now = timezone.now()
        with transaction.atomic():
            notification = (
                EnquiryNotification.objects.select_for_update(skip_locked=True)
                .filter(sent_at__isnull=True, held=False, available_at__lte=now)
                .exclude(pk__in=held_ids)
                .filter(attempts__lt=MAX_ATTEMPTS)
                .filter(Q(locked_until__isnull=True) | Q(locked_until__lte=now))
                .order_by("available_at", "pk")
                .first()
            )
            if notification is None:
                break
            notification.locked_until = now + timedelta(seconds=CLAIM_SECONDS)
            notification.save(update_fields=["locked_until"])

        phase = "message"
        try:
            subject, body = _message(notification)
            phase = "email_backend"
            message = EmailMessage(
                subject,
                body,
                settings.DEFAULT_FROM_EMAIL,
                settings.ENQUIRY_NOTIFICATION_EMAILS,
            )
            # Stable identity helps downstream mail systems recognize a resend after an
            # acknowledgement loss. The database claim still prevents concurrent sends.
            domain = settings.DEFAULT_FROM_EMAIL.rsplit("@", 1)[-1]
            message.extra_headers["Message-ID"] = f"<enquiry-{notification.pk}@{domain}>"
            if notification.hiring_enquiry_id:
                phase = "attachment"
                for attachment in notification.hiring_enquiry.attachments.all():
                    with attachment.file.open("rb") as uploaded:
                        message.attach(attachment.original_filename, uploaded.read())
                phase = "email_backend"
            delivered = message.send(fail_silently=False)
            if delivered != 1:
                raise RuntimeError("Email backend did not accept the notification")
        except Exception as exc:
            notification.attempts += 1
            notification.available_at = timezone.now() + timedelta(
                seconds=min(30 * 2 ** min(notification.attempts, 7), 3600)
            )
            notification.locked_until = None
            code = _failure_code(exc, phase)
            notification.last_error_code = code
            notification.save(
                update_fields=[
                    "attempts",
                    "available_at",
                    "locked_until",
                    "last_error_code",
                ]
            )
            logger.warning(
                "enquiry_notification_failed notification_id=%s phase=%s category=%s attempt=%s",
                notification.pk,
                phase,
                code,
                notification.attempts,
            )
            failed_count += 1
        else:
            notification.sent_at = timezone.now()
            notification.locked_until = None
            notification.last_error_code = ""
            notification.save(update_fields=["sent_at", "locked_until", "last_error_code"])
            sent_count += 1
    return sent_count, failed_count
