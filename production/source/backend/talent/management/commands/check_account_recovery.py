"""Verify an isolated restored DB against an independently recorded current ledger."""
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from talent.account_recovery import load_deletion_ledger
from talent.models import AccountRecoveryGuard, DeletedAccountTombstone, FileCleanupJob


class Command(BaseCommand):
    help = 'Read-only recovery gate; explicit release changes only the persistent traffic lock.'

    def add_arguments(self, parser):
        parser.add_argument('manifest')
        parser.add_argument('--sha256', required=True)
        parser.add_argument('--release-quarantine', action='store_true')
        parser.add_argument('--confirm-offline-recovery', action='store_true')

    @transaction.atomic
    def handle(self, *args, **options):
        if (not settings.ACCOUNT_RECOVERY_QUARANTINE
                or not str(settings.DATABASES['default']['NAME']).startswith('enter_restore_')):
            raise CommandError('Requires explicit offline isolated recovery quarantine.')
        with connection.cursor() as cursor:
            cursor.execute('SELECT current_database()')
            if cursor.fetchone()[0] != settings.DATABASES['default']['NAME']:
                raise CommandError('Actual database differs from isolated recovery target.')
        entries = load_deletion_ledger(options['manifest'], options['sha256'])
        guard = AccountRecoveryGuard.objects.select_for_update().filter(pk=1).first()
        if not guard or not guard.quarantined:
            raise CommandError('Persistent recovery lock must be set before verification.')
        for entry in entries:
            if User.objects.filter(pk=entry['subject_user_id'],
                                   date_joined=entry['subject_joined_at']).exists():
                raise CommandError('Previously deleted identity remains in recovered active data.')
            if not DeletedAccountTombstone.objects.filter(**entry).exists():
                raise CommandError('Recovery tombstone missing; current ledger was not imported.')
        if FileCleanupJob.objects.exists():
            raise CommandError('Object cleanup reconciliation requires separate authorization.')
        if options['release_quarantine']:
            if not options['confirm_offline_recovery']:
                raise CommandError('Explicit offline recovery release confirmation required.')
            guard.quarantined = False
            guard.save(update_fields=['quarantined'])
        self.stdout.write(
            'Recovery deletion gate PASS. No accounts enabled; no storage objects changed. '
            'HTTP remains blocked while recovery environment/name is configured.'
        )
