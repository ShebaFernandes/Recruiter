"""Fail-closed local recovery quarantine; never unblocks traffic or removes S3 data."""


from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from talent.account_recovery import load_deletion_ledger
from talent.legal import reconcile_deleted_subjects


class Command(BaseCommand):
    help = "Quarantine previously deleted users in a LOCAL ISOLATED restore from a private ledger."

    def add_arguments(self, parser):
        parser.add_argument("manifest")
        parser.add_argument("--sha256", required=True)
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--erase-active-data", action="store_true")

    def handle(self, *args, **options):
        db = settings.DATABASES["default"]
        if (
            not (settings.ACCOUNT_RECOVERY_QUARANTINE
                 or (settings.DEBUG and settings.APP_ENV in {"test", "local"}))
            or not str(db["NAME"]).startswith("enter_restore_")
            or (not settings.ACCOUNT_RECOVERY_QUARANTINE
                and db.get("HOST") not in {"127.0.0.1", "localhost"})
        ):
            raise CommandError(
                "Requires local isolated enter_restore_* database; live use refused."
            )
        if options["erase_active_data"] and not options["apply"]:
            raise CommandError("Erasure requires --apply on an isolated recovery database.")
        if options["apply"]:
            with connection.cursor() as cursor:
                cursor.execute("SELECT current_database()")
                if cursor.fetchone()[0] != db["NAME"]:
                    raise CommandError("Actual database differs from isolated target.")
            # Commit quarantine BEFORE validating the ledger: invalid evidence never leaves
            # restored identities active. This command never re-enables any account.
            quarantine_restore()
        entries = load_deletion_ledger(options["manifest"], options["sha256"])
        if not options["apply"]:
            self.stdout.write(f"Dry run: {len(entries)} deletion entries. No changes.")
            return
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database()")
            if cursor.fetchone()[0] != db["NAME"]:
                raise CommandError(
                    "Actual database differs from isolated target; refusing changes."
                )
        count = reconcile_deleted_subjects(entries)
        if options["erase_active_data"]:
            from django.contrib.auth.models import User

            # Exact identity generation, never email: fresh registrations must survive.
            with transaction.atomic():
                for item in entries:
                    User.objects.filter(
                        pk=item["subject_user_id"], date_joined=item["subject_joined_at"],
                    ).delete()
        self.stdout.write(
            f"Ledger reconciliation succeeded for {count} deleted identities. "
            "ALL restored accounts remain disabled and HTTP access remains blocked; "
            "permanent erasure and object-version reconciliation require separate review."
        )


@transaction.atomic
def quarantine_restore():
    from django.contrib.auth.models import User
    from django.contrib.sessions.models import Session
    from rest_framework.authtoken.models import Token

    from talent.models import AccountActionToken, AccountRecoveryGuard, CandidateProfile

    AccountRecoveryGuard.objects.update_or_create(pk=1, defaults={"quarantined": True})
    User.objects.update(is_active=False)
    Token.objects.all().delete()
    AccountActionToken.objects.all().delete()
    Session.objects.all().delete()
    CandidateProfile.objects.update(
        profile_status=CandidateProfile.ProfileStatus.DRAFT,
        visibility=CandidateProfile.Visibility.NOT_LOOKING,
        submission_consent_at=None,
        submission_consent_version="",
    )
