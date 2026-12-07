import hashlib
import json
import os

from django.core.management.base import BaseCommand, CommandError

from talent.models import DeletedAccountTombstone, DeletionRequest


class Command(BaseCommand):
    help = "Export minimal deletion ledger to a new private file; never print its contents."

    def add_arguments(self, parser):
        parser.add_argument("destination")

    def handle(self, *args, **options):
        identities = {
            (row.subject_user_id, row.subject_joined_at.isoformat())
            for row in DeletionRequest.objects.exclude(account_deleted_at=None)
        } | {
            (row.subject_user_id, row.subject_joined_at.isoformat())
            for row in DeletedAccountTombstone.objects.all()
        }
        entries = [
            {
                "subject_user_id": user_id,
                "subject_joined_at": joined_at,
            }
            for user_id, joined_at in sorted(identities)
        ]
        raw = json.dumps(entries, sort_keys=True).encode()
        try:
            fd = os.open(options["destination"], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except OSError as exc:
            raise CommandError(
                "Cannot create new private ledger; existing paths are not replaced."
            ) from exc
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        self.stdout.write(f"Entries: {len(entries)}; SHA256: {hashlib.sha256(raw).hexdigest()}")
