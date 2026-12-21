"""Private, resumable sheet-import receipts; no application or profile overwrite path."""

import uuid

from django.conf import settings
from django.db import models


class CandidateImportBatch(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    source = models.CharField(max_length=16, default="sheet")
    spreadsheet_id = models.CharField(max_length=200)
    sheet_id = models.BigIntegerField()
    sheet_title = models.CharField(max_length=200)
    headers = models.JSONField(default=list)
    mapping = models.JSONField(default=dict)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class CandidateImportRow(models.Model):
    batch = models.ForeignKey(CandidateImportBatch, on_delete=models.CASCADE, related_name="rows")
    row_number = models.PositiveIntegerField()
    values = models.JSONField(default=list)
    links = models.JSONField(default=dict)
    uploaded_file = models.FileField(
        max_length=512, blank=True, upload_to="candidate-import-previews/"
    )
    original_name = models.CharField(max_length=255, blank=True)
    file_sha256 = models.CharField(max_length=64, blank=True)
    file_size = models.PositiveIntegerField(default=0)
    upload_note = models.CharField(max_length=255, blank=True)
    email = models.CharField(max_length=254, blank=True)
    state = models.CharField(max_length=20, default="pending")
    detail = models.CharField(max_length=255, blank=True)
    candidate = models.ForeignKey(
        "talent.CandidateProfile",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="sheet_imports",
    )
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["batch", "row_number"],
                name="candidate_import_batch_row_unique",
            )
        ]


from django.db.models.signals import post_delete  # noqa: E402
from django.dispatch import receiver  # noqa: E402


@receiver(post_delete, sender=CandidateImportRow)
def cleanup_import_upload(sender, instance, **kwargs):
    if instance.uploaded_file:
        from .storage_cleanup import schedule_cleanup

        schedule_cleanup(instance.uploaded_file.name)
