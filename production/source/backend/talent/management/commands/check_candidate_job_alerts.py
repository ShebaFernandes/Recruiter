import json
import time
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from talent.discovery_models import CandidateJobEmail, CandidateRoleAlert
from talent.job_alert_readiness import check_job_alerts


class Command(BaseCommand):
    help = "Read-only matching-job email configuration and queue readiness check; sends no email."

    def add_arguments(self, parser):
        parser.add_argument("--real-delivery", action="store_true")
        parser.add_argument("--worker", action="store_true")

    def handle(self, *args, **options):
        issues = check_job_alerts(real_delivery=options["real_delivery"])
        if options["worker"]:
            try:
                age = time.time() - float(Path("/tmp/enter-job-alert-heartbeat").read_text())
                if age > 120:
                    issues.append("Job-alert worker heartbeat is stale.")
            except (OSError, ValueError):
                issues.append("Job-alert worker heartbeat is unavailable.")
        if issues:
            raise CommandError(" ".join(issues))
        counts = {
            state: CandidateRoleAlert.objects.filter(email_state=state).count()
            for state in ("pending", "sending", "held", "sent", "cancelled", "legacy")
        }
        batches = {
            state: CandidateJobEmail.objects.filter(state=state).count()
            for state in ("pending", "retry", "sending", "held", "failed", "sent", "cancelled")
        }
        self.stdout.write(json.dumps({"ready": True, "queue": counts, "email_batches": batches}))
