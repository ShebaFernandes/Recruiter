"""Render a synthetic matching-job email without creating or updating database records."""

import uuid
from pathlib import Path
from types import SimpleNamespace

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from talent.role_alert_delivery import active_catalog, digest_message, matches_for_email


class Command(BaseCommand):
    help = "Render a synthetic local email preview only; never sends mail or changes records."

    def add_arguments(self, parser):
        parser.add_argument("--output", required=True)

    def handle(self, *args, **options):
        if settings.APP_ENV != "local":
            raise CommandError("Synthetic previews are local only.")
        profile = SimpleNamespace(
            full_name="Sheba",
            skills=["Golang", "Python"],
            total_experience="5",
            career_preferences={},
            work_preferences=[],
            user=SimpleNamespace(email="sheba@enterrecruitment.com"),
        )
        watch = SimpleNamespace(pk=0, candidate=profile, unsubscribe_key=uuid.uuid4())
        delivery = SimpleNamespace(kind="initial", message_key=uuid.uuid4())
        roles = [role for role in active_catalog().values() if matches_for_email(role, profile)]
        if not roles:
            raise CommandError("No current catalog roles match the synthetic preview profile.")
        message = digest_message(delivery, watch, roles)
        message.subject = "ENTER — matching-job email test"
        message.body = (
            "LOCAL SMTP TEST: synthetic CV details; no candidate records changed. "
            "The unsubscribe link is a preview; opt-out is verified in local tests.\n\n"
            + message.body
        )
        html = (
            "<p><strong>LOCAL SMTP TEST:</strong> Synthetic CV details; no candidate "
            "records changed. The unsubscribe link is a preview only.</p>"
            + message.alternatives[0].content
        )
        message.alternatives.clear()
        message.attach_alternative(html, "text/html")
        output = Path(options["output"]).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(message.message().as_bytes())
        self.stdout.write(f"Rendered one synthetic initial digest with {len(roles)} current roles.")
