"""Persistent recovery traffic/storage gate. Never authorizes a live data cleanup."""
import hashlib
import json
import stat
from pathlib import Path

from django.conf import settings
from django.core.management.base import CommandError
from django.utils import timezone
from django.utils.dateparse import parse_datetime


def recovery_quarantined():
    if (settings.ACCOUNT_RECOVERY_QUARANTINE
            or str(settings.DATABASES['default']['NAME']).startswith('enter_restore_')):
        return True
    from .models import AccountRecoveryGuard

    return AccountRecoveryGuard.objects.filter(pk=1, quarantined=True).exists()


def load_deletion_ledger(manifest, checksum):
    path = Path(manifest)
    if path.is_symlink() or not path.is_file() or stat.S_IMODE(path.stat().st_mode) != 0o600:
        raise CommandError("Ledger must be a regular private 0600 file, not a symlink.")
    try:
        raw = path.read_bytes()
    except OSError:
        raise CommandError(
            "Cannot read private deletion ledger; recovery remains blocked."
        ) from None
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise CommandError("Independently recorded ledger checksum mismatch.")
    try:
        entries = json.loads(raw)
        if not isinstance(entries, list):
            raise ValueError
        for item in entries:
            if (
                set(item) != {"subject_user_id", "subject_joined_at"}
                or type(item["subject_user_id"]) is not int
                or not isinstance(item["subject_joined_at"], str)
            ):
                raise ValueError
            stamp = parse_datetime(item["subject_joined_at"])
            if item["subject_user_id"] < 1 or stamp is None or timezone.is_naive(stamp):
                raise ValueError
    except (ValueError, TypeError):
        raise CommandError("Invalid deletion ledger schema.") from None
    return entries
