"""Read-only, private monitoring. Output counts, never identities or file names."""
import json
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from talent.models import DeletionRequest, FileCleanupJob


class Command(BaseCommand):
    help = "Report deletion backlog and failed version purges without mutating data."

    def handle(self, *args, **options):
        now = timezone.now()
        pending = DeletionRequest.objects.filter(
            account_deleted_at__isnull=False, storage_cleanup_verified_at=None,
        )
        report = {
            "pending_verification": pending.count(),
            "verification_overdue": pending.filter(active_deletion_target_at__lt=now).count(),
            "version_purges_pending": FileCleanupJob.objects.filter(purge_versions=True).count(),
            "version_purge_retries": FileCleanupJob.objects.filter(
                purge_versions=True, attempts__gt=0,
            ).count(),
            "version_purges_overdue": FileCleanupJob.objects.filter(
                purge_versions=True, created_at__lt=now - timedelta(hours=24),
            ).count(),
        }
        self.stdout.write(json.dumps(report))
        if report["verification_overdue"] or report["version_purges_overdue"]:
            raise CommandError("Deletion operations require attention; inspect counts above.")
