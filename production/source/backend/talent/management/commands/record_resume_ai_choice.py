"""Record a verified privacy request; never grants AI access or dispatches processing."""

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management.base import BaseCommand, CommandError

from talent.models import CandidateProfile, CareerApplication
from talent.resume_rights import record_restriction
from talent.staff_team import is_team_admin


class Command(BaseCommand):
    help = "Record a verified rules-only/refusal or withdrawal request without processing a resume."

    def add_arguments(self, parser):
        parser.add_argument("--actor-id", type=int, required=True)
        owner = parser.add_mutually_exclusive_group(required=True)
        owner.add_argument("--candidate-id", type=int)
        owner.add_argument("--career-application-id", type=int)
        parser.add_argument("--decision", choices=["refused", "withdrawn"], required=True)
        parser.add_argument("--request-reference", required=True)

    def handle(self, *args, **options):
        try:
            actor = get_user_model().objects.get(pk=options["actor_id"])
            if not is_team_admin(actor):
                raise CommandError(
                    "Only an authorised active team administrator may record this request."
                )
            owner = (
                {"candidate": CandidateProfile.objects.get(pk=options["candidate_id"])}
                if options["candidate_id"] is not None
                else {
                    "application": CareerApplication.objects.get(
                        pk=options["career_application_id"]
                    )
                }
            )
            evidence = record_restriction(
                actor=actor,
                kind=options["decision"],
                request_reference=options["request_reference"],
                **owner,
            )
        except (
            get_user_model().DoesNotExist,
            CandidateProfile.DoesNotExist,
            CareerApplication.DoesNotExist,
            PermissionDenied,
            ValidationError,
        ) as error:
            raise CommandError(
                "Request not recorded: verify the owner, decision and actor permissions."
            ) from error
        # No names, contact details, request contents, resume text or credentials in output.
        self.stdout.write(
            f"Recorded {options['decision']}; evidence ID {evidence.pk}. No processing queued."
        )
