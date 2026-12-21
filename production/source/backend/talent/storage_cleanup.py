"""Transactional deletion outbox. Failed private-object deletions remain retryable."""
import logging
import uuid
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from storages.backends.s3 import S3Storage
from storages.utils import clean_name

from .account_recovery import recovery_quarantined
from .models import (
    CandidateImportRow,
    CandidatePhoto,
    CareerApplication,
    EmployeeTransitionEnquiry,
    FileCleanupJob,
    HiringEnquiryAttachment,
    Resume,
)

logger = logging.getLogger(__name__)


def schedule_cleanup(name, *, purge_versions=False):
    if name:
        defaults = {"available_at": timezone.now()}
        if purge_versions:
            defaults["purge_versions"] = True
        FileCleanupJob.objects.update_or_create(
            name=name, defaults=defaults,
        )


def _s3_target(storage, name):
    if not isinstance(storage, S3Storage):
        return None
    # Use the storage backend's own normalization, including its location prefix.
    key = storage._normalize_name(clean_name(name))
    return storage.connection.meta.client, storage.bucket_name, key


def _versions(client, bucket, key):
    for page in client.get_paginator("list_object_versions").paginate(Bucket=bucket, Prefix=key):
        for row in page.get("Versions", []) + page.get("DeleteMarkers", []):
            # Prefix is not an exact-key filter. Never delete another object's history.
            if row["Key"] == key:
                yield {"Key": key, "VersionId": row["VersionId"]}


def private_file_absent(name, *, include_versions=False):
    if include_versions and (target := _s3_target(default_storage, name)):
        client, bucket, key = target
        if next(_versions(client, bucket, key), None) is not None:
            return False
    return not default_storage.exists(name)


def erase_private_file(name, *, purge_versions=False):
    if recovery_quarantined():
        raise ImproperlyConfigured("Recovery quarantine forbids private storage mutation")
    target = _s3_target(default_storage, name) if purge_versions else None
    if target:
        client, bucket, key = target
        # Enumerate before mutating so pagination cannot skip entries as pages change.
        versions = list(_versions(client, bucket, key))
        for start in range(0, len(versions), 1000):
            result = client.delete_objects(
                Bucket=bucket, Delete={"Objects": versions[start:start + 1000], "Quiet": True},
            )
            if result.get("Errors"):
                # AccessDenied/ObjectLock/partial failures must remain pending, never complete.
                raise OSError("Private object version cleanup incomplete")
        if not versions and default_storage.exists(name):
            default_storage.delete(name)
    else:
        default_storage.delete(name)
    if not private_file_absent(name, include_versions=purge_versions):
        raise OSError("Private object cleanup could not be verified")


def store_private_upload(content, prefix, filename):
    """Journal the random key BEFORE storage I/O, outside the profile transaction.

    A crash after upload or a later DB rollback leaves a durable cleanup job.
    Live references protect successful uploads when the job is examined.
    """
    name = f"{prefix}/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"
    FileCleanupJob.objects.create(
        name=name, available_at=timezone.now() + timedelta(days=1),
    )
    saved = default_storage.save(name, content)
    if saved != name:
        # UUID paths should never collide; retain any unexpected backend-renamed key too.
        FileCleanupJob.objects.get_or_create(
            name=saved, defaults={"available_at": timezone.now() + timedelta(days=1)},
        )
    return saved


def drain_cleanup(limit=20):
    if recovery_quarantined():
        raise ImproperlyConfigured("Recovery quarantine forbids private storage mutation")
    completed = 0
    for _ in range(limit):
        with transaction.atomic():
            job = (FileCleanupJob.objects.select_for_update(skip_locked=True)
                   .filter(available_at__lte=timezone.now()).order_by("available_at").first())
            if not job:
                break
            # Upload previews are private, temporary references. Imported Resume rows
            # below always protect the permanent original, regardless of preview expiry.
            staged = CandidateImportRow.objects.filter(uploaded_file=job.name).select_related("batch").first()
            if staged and not Resume.objects.filter(file=job.name).exists():
                expires = staged.batch.created_at + timedelta(days=7)
                busy = (staged.state == "processing" and staged.started_at
                        and staged.started_at > timezone.now() - timedelta(minutes=10))
                if expires > timezone.now() or busy:
                    job.available_at = max(expires, timezone.now() + timedelta(minutes=10))
                    job.save(update_fields=["available_at"])
                    continue
                CandidateImportRow.objects.filter(pk=staged.pk).update(
                    uploaded_file="", state="failed",
                    detail="Upload preview expired. Upload the resume again.",
                )
            # Never remove an object still referenced by a live record.
            if (CareerApplication.objects.filter(resume=job.name).exists()
                    or Resume.objects.filter(file=job.name).exists()
                    or CandidatePhoto.objects.filter(file=job.name).exists()
                    or EmployeeTransitionEnquiry.objects.filter(employee_list=job.name).exists()
                    or HiringEnquiryAttachment.objects.filter(file=job.name).exists()):
                job.delete()
                continue
            try:
                # Delete is idempotent for both S3 and local storage.
                erase_private_file(job.name, purge_versions=job.purge_versions)
            except Exception:
                job.attempts += 1
                job.available_at = timezone.now() + timedelta(
                    seconds=min(30 * 2 ** min(job.attempts, 10), 86400)
                )
                job.save(update_fields=["attempts", "available_at"])
                logger.warning("private_file_cleanup_failed job_id=%s", job.pk)
            else:
                job.delete()
                completed += 1
    return completed


def verify_pending_deletions(limit=5):
    from . import legal
    from .models import DeletionRequest

    if recovery_quarantined():
        return
    for deletion in DeletionRequest.objects.filter(
        account_deleted_at__isnull=False, storage_cleanup_verified_at=None,
    ).order_by(
        F("storage_verification_attempted_at").asc(nulls_first=True), "requested_at",
    )[:limit]:
        deletion.storage_verification_attempted_at = timezone.now()
        deletion.save(update_fields=["storage_verification_attempted_at"])
        try:
            legal.verify_active_file_cleanup(deletion)
        except Exception:
            logger.warning("account_deletion_verification_failed request_id=%s", deletion.pk)
