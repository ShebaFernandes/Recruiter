"""Deduplicated candidate acknowledgement emails, separate from recruiter alerts."""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import models, transaction
from django.db.models import Q
from django.db.models.signals import pre_delete
from django.dispatch import receiver
from django.utils import timezone

logger = logging.getLogger(__name__)


class CandidateSubmissionReceipt(models.Model):
    event_key = models.CharField(max_length=180, unique=True)
    candidate = models.ForeignKey(
        "talent.CandidateProfile", null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    opportunity_application = models.ForeignKey(
        "talent.OpportunityApplication",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="+",
    )
    career_application = models.ForeignKey(
        "talent.CareerApplication",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="+",
    )
    recipient = models.EmailField()
    name = models.CharField(max_length=180, blank=True)
    position = models.CharField(max_length=400, blank=True)
    state = models.CharField(max_length=20, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)


def receipt_message(name, position=""):
    greeting = name.strip().split()[0] if name.strip() else "Candidate"
    opening = (
        f"Thank you for your interest in the {position} role. We have received your "
        "application and resume."
        if position
        else "Thank you for sharing your resume with ENTER. Your profile has been received."
    )
    return (
        f"Dear {greeting},\n\n{opening}\n\n"
        "We will review your experience and skills against the requirements of "
        "this and other live opportunities. If your profile matches a suitable position, "
        "our team will contact you about the next steps.\n\n"
        "If there is no suitable match at this time, we may retain your details for future "
        "opportunities in accordance with your preferences and our Privacy Policy. "
        "You can update your profile and preferences through your ENTER account.\n\n"
        "Thank you for your interest.\n\nWarm regards,\nThe ENTER Team"
    )


def deliver_receipt(pk):
    # Claim before SMTP: concurrent requests cannot deliver the same receipt twice.
    # Ambiguous SMTP failures remain held for manual review, never auto-retried.
    claimed = CandidateSubmissionReceipt.objects.filter(pk=pk, state="pending").update(
        state="sending"
    )
    if not claimed:
        return
    receipt = CandidateSubmissionReceipt.objects.get(pk=pk)
    try:
        subject = (
            f"Application received — {receipt.position}"
            if receipt.position
            else "Your resume has been received — ENTER"
        )
        sent = send_mail(
            subject,
            receipt_message(receipt.name, receipt.position),
            settings.DEFAULT_FROM_EMAIL,
            [receipt.recipient],
        )
        if sent != 1:
            raise RuntimeError("Email backend did not confirm acceptance")
    except Exception:
        CandidateSubmissionReceipt.objects.filter(pk=pk).update(state="held")
        logger.warning("Candidate receipt %s held for delivery review", pk)
        return
    CandidateSubmissionReceipt.objects.filter(pk=pk).update(state="sent", sent_at=timezone.now())


def acknowledge(event_key, recipient, name, position=""):
    if not recipient:
        return
    from .models import CandidateProfile, CareerApplication, OpportunityApplication

    owner = CandidateProfile.objects.filter(user__email__iexact=recipient).first()
    application = career = None
    parts = event_key.split(":")
    if len(parts) > 1 and parts[1].isdigit():
        if parts[0] == "profile":
            owner = CandidateProfile.objects.filter(pk=int(parts[1])).first()
        elif parts[0] == "opportunity":
            application = (
                OpportunityApplication.objects.select_related("candidate")
                .filter(pk=int(parts[1]))
                .first()
            )
            if application:
                owner = application.candidate
        elif parts[0] == "career":
            career = CareerApplication.objects.filter(pk=int(parts[1])).first()
    receipt, _ = CandidateSubmissionReceipt.objects.get_or_create(
        event_key=event_key,
        defaults={
            "recipient": recipient,
            "name": name,
            "position": position,
            "candidate": owner,
            "opportunity_application": application,
            "career_application": career,
        },
    )
    transaction.on_commit(lambda: deliver_receipt(receipt.pk))


@receiver(pre_delete, sender="talent.CandidateProfile")
def erase_candidate_receipts(sender, instance, **kwargs):
    """Remove generated mail PII with the account, including former addresses."""
    from .models import OpportunityApplication

    events = [
        f"opportunity:{pk}"
        for pk in OpportunityApplication.objects.filter(candidate=instance).values_list(
            "pk", flat=True
        )
    ]
    query = Q(event_key__startswith=f"profile:{instance.pk}:") | Q(event_key__in=events)
    if instance.user_id:
        query |= Q(recipient__iexact=instance.user.email)
    CandidateSubmissionReceipt.objects.filter(query).delete()


@receiver(pre_delete, sender="talent.CareerApplication")
def erase_career_receipt(sender, instance, **kwargs):
    CandidateSubmissionReceipt.objects.filter(event_key=f"career:{instance.pk}").delete()


@receiver(pre_delete, sender="talent.OpportunityApplication")
def erase_opportunity_receipt(sender, instance, **kwargs):
    CandidateSubmissionReceipt.objects.filter(event_key=f"opportunity:{instance.pk}").delete()
