import uuid

from django.db import models


class CandidateRoleWatch(models.Model):
    candidate = models.OneToOneField("talent.CandidateProfile", on_delete=models.CASCADE)
    enabled = models.BooleanField(default=False)
    seen_ids = models.JSONField(default=list)
    updated_at = models.DateTimeField(auto_now=True)
    unsubscribe_key = models.UUIDField(default=uuid.uuid4, editable=False)


class CandidateJobEmail(models.Model):
    candidate = models.ForeignKey("talent.CandidateProfile", on_delete=models.CASCADE)
    kind = models.CharField(max_length=12, default="new")
    state = models.CharField(max_length=20, default="pending", db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    available_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=80, blank=True)
    message_key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)


class CandidateRoleAlert(models.Model):
    candidate = models.ForeignKey("talent.CandidateProfile", on_delete=models.CASCADE)
    opportunity_id = models.CharField(max_length=160)
    created_at = models.DateTimeField(auto_now_add=True)
    title = models.CharField(max_length=400, blank=True)
    delivery = models.ForeignKey(
        CandidateJobEmail, null=True, blank=True, on_delete=models.SET_NULL, related_name="jobs"
    )
    email_state = models.CharField(max_length=20, default="legacy")
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["candidate", "opportunity_id"], name="unique_candidate_role_alert"
            )
        ]
