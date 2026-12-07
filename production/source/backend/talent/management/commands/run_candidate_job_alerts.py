import time
from pathlib import Path

from django.conf import settings
from django.core.mail import get_connection
from django.core.management.base import BaseCommand, CommandError

from talent.job_alert_readiness import check_job_alerts
from talent.role_alert_delivery import process_alerts


class Command(BaseCommand):
    help = 'Check newly published roles and deliver opted-in candidate emails.'

    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true')
        parser.add_argument('--local-preview', action='store_true')

    def handle(self, *args, **options):
        connection = None
        if options['local_preview']:
            if settings.APP_ENV != 'local':
                raise CommandError('Local preview is allowed only in the local environment.')
            preview_path = Path('/tmp/enter-candidate-job-emails')
            if preview_path.is_symlink():
                raise CommandError('Unsafe local preview directory.')
            preview_path.mkdir(mode=0o700, parents=True, exist_ok=True)
            preview_path.chmod(0o700)
            connection = get_connection('django.core.mail.backends.filebased.EmailBackend',
                                        file_path='/tmp/enter-candidate-job-emails')
        issues = check_job_alerts(real_delivery=not options['local_preview'])
        if issues:
            raise CommandError(' '.join(issues))
        while True:
            process_alerts(connection)
            Path('/tmp/enter-job-alert-heartbeat').write_text(str(time.time()))
            if not options['loop']:
                break
            time.sleep(30)
