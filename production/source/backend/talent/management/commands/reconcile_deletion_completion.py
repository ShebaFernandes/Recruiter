from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from talent import legal
from talent.models import DeletionRequest


class Command(BaseCommand):
    help = "Verify deletion file cleanup; never delete accounts or storage objects."

    def add_arguments(self, parser):
        parser.add_argument(
            "--record", action="store_true", help="Record verified timestamps only.",
        )

    def handle(self, *args, **options):
        record = options["record"] or (
            settings.DEBUG and settings.APP_ENV in {"local", "test"}
        )
        verified = pending = failed = 0
        for row in DeletionRequest.objects.filter(
            account_deleted_at__isnull=False,
            storage_cleanup_verified_at=None,
        ).iterator():
            try:
                if legal.verify_active_file_cleanup(row, record=record):
                    verified += 1
                else:
                    pending += 1
            except Exception:
                # Storage exceptions may contain private object keys. Report counts only.
                failed += 1
        self.stdout.write(
            f"Verified: {verified}; pending: {pending}; failed: {failed}. "
            "Scope follows each request: legacy current objects or explicit all-version cleanup; "
            "backup erasure is not claimed. "
            f"Business calendar: {'configured' if settings.LEGAL_BUSINESS_HOLIDAYS else 'missing'}."
        )
        if pending or failed:
            raise CommandError(
                "Deletion completion remains unverified; no additional data deleted."
            )
