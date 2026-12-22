"""Read-only deployment and monitoring gate; emits no identity or secret data."""

import json

from django.core.management.base import BaseCommand, CommandError

from talent.signup_readiness import signup_release_evidence


class Command(BaseCommand):
    help = "Require approved Google signup readiness without creating accounts or evidence."

    def handle(self, *args, **options):
        evidence = signup_release_evidence()
        if evidence is None:
            raise CommandError("google_signup_unavailable")
        self.stdout.write(json.dumps({"google_signup_ready": True, "read_only": True,
                                      **evidence}))
