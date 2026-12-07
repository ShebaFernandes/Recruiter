"""Explicit local-only fictional evidence fixture. Never imports real candidate data."""

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from talent.intelligence_services import add_excerpt, create_assertion
from talent.models import (
    CandidateProfile,
    EngineeringMeasurement,
    EngineeringProject,
    EngineeringSignal,
    EngineeringSource,
    RecruiterProfile,
    UserRole,
)


class Command(BaseCommand):
    help = "Create a fictional local evidence profile and a local demo recruiter."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG or settings.APP_ENV != "local":
            raise CommandError("Demo data is restricted to local DEBUG mode.")
        call_command("seed_engineering_catalog")
        user, _ = User.objects.get_or_create(
            username="intelligence-demo@enter.local",
            defaults={"email": "intelligence-demo@enter.local"},
        )
        user.set_password("EnterLocalDemo2026!")
        user.save()
        UserRole.objects.update_or_create(user=user, defaults={"role": "recruiter"})
        RecruiterProfile.objects.update_or_create(user=user, defaults={"is_approved": True})
        owner, _ = User.objects.get_or_create(username="fictional-engineer@enter.local")
        candidate, _ = CandidateProfile.objects.update_or_create(
            user=owner,
            defaults={
                "full_name": "Rahul Sharma (fictional demo)",
                "headline": "Senior Backend Engineer",
                "location": "Bengaluru",
                "total_experience": 6,
                "visibility": "approved_recruiters",
                "profile_status": "submitted",
                "submission_consent_at": timezone.now(),
            },
        )
        if candidate.engineering_assertions.exists():
            self.stdout.write("Demo already exists.")
            return
        project = EngineeringProject.objects.create(
            candidate=candidate,
            name="Order processing platform — fictional",
            description="Synthetic example for testing evidence review; not a real candidate.",
        )
        source = EngineeringSource.objects.create(
            candidate=candidate,
            kind="candidate_claim",
            original_text="Built Kafka consumers with retries and idempotency. "
            "The team platform handled 4 million events per day.",
        )
        excerpt = add_excerpt(source, "Built Kafka consumers with retries and idempotency.")
        create_assertion(
            candidate=candidate,
            signal=EngineeringSignal.objects.get(key="backend-event-driven-architecture"),
            project=project,
            finding="Implemented Kafka consumers, retries and idempotency",
            origin="candidate_claim",
            evidence=[excerpt],
            needs_verification="Ask about ordering, duplicate events and failure recovery.",
        )
        scale = create_assertion(
            candidate=candidate,
            signal=EngineeringSignal.objects.get(key="backend-system-scale"),
            project=project,
            finding=(
                "Claims team platform scale of 4M events/day; individual scale ownership unknown"
            ),
            origin="candidate_claim",
            evidence=[add_excerpt(source, "The team platform handled 4 million events per day.")],
            attribution="team",
            needs_verification="Establish personal responsibility at this scale.",
        )
        EngineeringMeasurement.objects.create(
            assertion=scale,
            value=4000000,
            unit="events",
            period="day",
            context="Team platform",
            original_text="4 million events per day",
        )
        self.stdout.write("Fictional demo created. Login: intelligence-demo@enter.local")
