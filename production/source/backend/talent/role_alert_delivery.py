"""Opted-in job digests with a permanent per-candidate/job delivery ledger."""

import smtplib
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.core import signing
from django.core.mail import EmailMultiAlternatives, get_connection
from django.db import transaction
from django.template.defaultfilters import escape
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from . import candidate_discovery
from .discovery_models import CandidateJobEmail, CandidateRoleAlert, CandidateRoleWatch
from .models import OpportunityApplication

MAX_ATTEMPTS = 3
UNSUBSCRIBE_SALT = "candidate-job-email-unsubscribe-v1"


def active_catalog():
    now = timezone.now()
    result = {}
    for role in candidate_discovery.catalog():
        if (
            role.get("active") is False
            or role.get("published") is False
            or role.get("confidential") is True
            or role.get("closed") is True
        ):
            continue
        if role.get("expires_at"):
            try:
                expires = parse_datetime(role["expires_at"])
            except (ValueError, TypeError):
                continue
            if expires is None:
                continue
            if timezone.is_naive(expires):
                expires = timezone.make_aware(expires)
            if expires <= now:
                continue
        result[role["id"]] = role
    return result


def eligible_profile(profile):
    # Recruiter visibility and career availability do not grant or revoke email
    # consent. Only the independent watch toggle controls this subscription.
    if (
        not profile.user_id
        or not profile.user.is_active
        or not profile.user.email
        or not profile.email_verified_at
    ):
        return False
    resume = profile.resumes.first()
    return bool(
        resume and resume.processing_status == "completed" and resume.scan_status == "clean"
    )


def matches_for_email(role, profile):
    # Reuse the extraction-backed profile and the existing matcher, with a stricter
    # email gate: actual skill evidence AND a known, compatible experience range.
    candidate_id = getattr(profile, "pk", None)
    if (
        candidate_id
        and OpportunityApplication.objects.filter(
            candidate_id=candidate_id, opportunity_id=role["id"]
        ).exists()
    ):
        return False
    match = candidate_discovery.match_role(role, profile)
    if (
        str(profile.total_experience) in ("0", "0.0")
        and getattr(profile, "experience_provenance", "unknown") == "unknown"
    ):
        return False
    return match["skills_match"] and match["experience_match"] is True


def unsubscribe_token(watch):
    return signing.dumps(
        {"watch": watch.pk, "key": str(watch.unsubscribe_key)}, salt=UNSUBSCRIBE_SALT, compress=True
    )


def unsubscribe_url(watch):
    return (
        f"{settings.FRONTEND_URL.rstrip('/')}/api/v1/candidate/job-alerts/unsubscribe/?"
        + urlencode({"token": unsubscribe_token(watch)})
    )


def cancel_watch(watch):
    """Caller holds the watch row lock, the same lock held during SMTP transfer."""
    watch.enabled = False
    watch.save(update_fields=["enabled", "updated_at"])
    CandidateJobEmail.objects.filter(
        candidate=watch.candidate, state__in=["pending", "retry"]
    ).update(state="cancelled")
    CandidateRoleAlert.objects.filter(
        candidate=watch.candidate, email_state__in=["pending", "retry"]
    ).update(email_state="cancelled")


def enqueue_matches(watch, roles, kind):
    """Caller holds watch lock. Unsent cancellations may resume; sent/held never repeat."""
    if not eligible_profile(watch.candidate):
        return None
    selected = []
    for role in roles:
        if not matches_for_email(role, watch.candidate):
            continue
        alert, created = CandidateRoleAlert.objects.get_or_create(
            candidate=watch.candidate,
            opportunity_id=role["id"],
            defaults={"title": role["title"], "email_state": "pending"},
        )
        if (
            created
            or alert.email_state == "cancelled"
            or (kind == "initial" and alert.email_state in ("legacy", "failed"))
        ):
            selected.append(alert)
    if not selected:
        return None
    delivery = CandidateJobEmail.objects.create(candidate=watch.candidate, kind=kind)
    for alert in selected:
        alert.delivery = delivery
        alert.email_state = "pending"
        alert.save(update_fields=["delivery", "email_state"])
    return delivery


def scan_publications():
    active = active_catalog()
    for pk in CandidateRoleWatch.objects.filter(enabled=True).values_list("pk", flat=True):
        with transaction.atomic():
            watch = (
                CandidateRoleWatch.objects.select_for_update(of=("self",))
                .select_related("candidate__user")
                .get(pk=pk)
            )
            if not watch.enabled or not eligible_profile(watch.candidate):
                continue
            seen = set(watch.seen_ids)
            if not active.keys() - seen:
                continue
            enqueue_matches(watch, [role for key, role in active.items() if key not in seen], "new")
            watch.seen_ids = sorted(seen | active.keys())
            watch.save(update_fields=["seen_ids", "updated_at"])


def digest_message(delivery, watch, roles, connection=None):
    name = watch.candidate.full_name.strip().split()
    name = name[0] if name else "Candidate"
    subject = "New opportunities that match your experience | ENTER"
    intro = (
        "Here are current opportunities that may fit your skills and experience."
        if delivery.kind == "initial"
        else "New opportunities may fit your skills and experience."
    )
    plain = [f"Dear {name},", "", "Your next opportunity could be here.", "", intro, ""]
    html = [
        f"<p>Dear {escape(name)},</p><h1>Your next opportunity could be here.</h1>"
        f"<p>{intro}</p><ul>"
    ]
    for role in roles:
        url = f"{settings.FRONTEND_URL.rstrip('/')}/opportunities/{role['id']}?apply=1"
        reason = "; ".join(candidate_discovery.match_role(role, watch.candidate)["reasons"])
        metadata = " · ".join(
            str(role.get(key, "")) for key in ["location", "company", "mode"] if role.get(key)
        )
        plain += [role["title"], metadata, reason, f"View job & apply: {url}", ""]
        html.append(
            f"<li><strong>{escape(role['title'])}</strong><br>"
            f"{escape(metadata)}<br>{escape(reason)}<br>"
            f'<a href="{escape(url)}">View job &amp; apply</a></li>'
        )
    url = unsubscribe_url(watch)
    plain += [
        "Suggestions use your saved CV/profile skills and experience. "
        "Review each role before applying.",
        "",
        f"Unsubscribe from job alerts: {url}",
        "",
        "The ENTER Team",
    ]
    html += [
        "</ul><p>Suggestions use your saved CV/profile skills and experience. "
        "Review each role before applying.</p>",
        f'<p><a href="{escape(url)}">Unsubscribe from job alerts</a></p><p>The ENTER Team</p>',
    ]
    message = EmailMultiAlternatives(
        subject,
        "\n".join(plain),
        settings.DEFAULT_FROM_EMAIL,
        [watch.candidate.user.email],
        connection=connection,
        headers={
            "Message-ID": f"<enter-job-alert-{delivery.message_key}@enter.careers>",
            "List-Unsubscribe": f"<{url}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        },
    )
    message.attach_alternative("".join(html), "text/html")
    return message


def _finish(delivery, state, error="", retry=False):
    delivery.state = state
    delivery.last_error = error
    delivery.available_at = (
        timezone.now() + timedelta(minutes=2**delivery.attempts) if retry else None
    )
    if state == "sent":
        delivery.sent_at = timezone.now()
    delivery.save(update_fields=["state", "last_error", "available_at", "sent_at"])
    delivery.jobs.filter(email_state="sending").update(email_state=state, sent_at=delivery.sent_at)


def deliver_digest(pk, connection=None):
    # Commit a durable claim before any network work. A crash can never auto-replay it.
    row = CandidateJobEmail.objects.get(pk=pk)
    with transaction.atomic():
        watch = CandidateRoleWatch.objects.select_for_update().get(candidate_id=row.candidate_id)
        delivery = CandidateJobEmail.objects.select_for_update().get(pk=pk)
        if delivery.state not in ["pending", "retry"]:
            return
        if delivery.available_at and delivery.available_at > timezone.now():
            return
        if not watch.enabled:
            delivery.state = "cancelled"
            delivery.save(update_fields=["state"])
            delivery.jobs.update(email_state="cancelled")
            return
        delivery.state = "sending"
        delivery.attempts += 1
        delivery.save(update_fields=["state", "attempts"])
        delivery.jobs.update(email_state="sending")
    # Hold the watch lock through transfer. Once an unsubscribe response completes,
    # this worker cannot begin a future transfer for that candidate.
    with transaction.atomic():
        watch = (
            CandidateRoleWatch.objects.select_for_update(of=("self",))
            .select_related("candidate__user")
            .get(candidate_id=row.candidate_id)
        )
        delivery = CandidateJobEmail.objects.get(pk=pk)
        if not watch.enabled or not eligible_profile(watch.candidate):
            _finish(delivery, "cancelled")
            return
        active = active_catalog()
        eligible = []
        for alert in delivery.jobs.all():
            role = active.get(alert.opportunity_id)
            if role and matches_for_email(role, watch.candidate):
                eligible.append(role)
            else:
                alert.email_state = "cancelled"
                alert.save(update_fields=["email_state"])
        if not eligible:
            _finish(delivery, "cancelled")
            return
        backend = connection or get_connection()
        owned_connection = connection is None
        # Failures before send_message/SMTP DATA are safe to retry: no message was transferred.
        try:
            backend.open()
        except Exception as error:
            retry = delivery.attempts < MAX_ATTEMPTS
            _finish(delivery, "retry" if retry else "failed", type(error).__name__, retry)
            return
        try:
            sent = digest_message(delivery, watch, eligible, backend).send()
            if sent != 1:
                _finish(delivery, "held", "UnconfirmedAcceptance")
            else:
                _finish(delivery, "sent")
        except (
            smtplib.SMTPRecipientsRefused,
            smtplib.SMTPSenderRefused,
            smtplib.SMTPDataError,
        ) as error:
            # These explicit SMTP rejections guarantee non-acceptance for this one-recipient mail.
            retry = delivery.attempts < MAX_ATTEMPTS
            _finish(delivery, "retry" if retry else "failed", type(error).__name__, retry)
        except Exception as error:
            # Network loss after DATA may have accepted the mail. Never auto-retry.
            _finish(delivery, "held", type(error).__name__)
        finally:
            if owned_connection:
                try:
                    backend.close()
                except Exception:
                    pass  # QUIT failure cannot undo a confirmed acceptance.


def deliver_alert(pk, connection=None):
    """Compatibility entry point; legacy rows are intentionally never auto-sent."""
    alert = CandidateRoleAlert.objects.get(pk=pk)
    if alert.delivery_id:
        deliver_digest(alert.delivery_id, connection)


def process_alerts(connection=None):
    scan_publications()
    for pk in CandidateJobEmail.objects.filter(state__in=["pending", "retry"]).values_list(
        "pk", flat=True
    ):
        deliver_digest(pk, connection)
