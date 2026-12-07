"""Prepare explicit staff permission bundles; never grant staff access or assign users."""

from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction

GROUPS = {
    "ENTER Candidate Review": [
        "view_candidateprofile",
        "view_workexperience",
        "view_resume",
        "view_opportunityapplication",
    ],
    "ENTER Opportunity Review Editors": [
        "view_opportunityapplication",
        "change_opportunityapplication",
        "view_candidateprofile",
        "view_workexperience",
        "view_resume",
    ],
    "ENTER Company Review": [
        "view_hiringenquiry",
        "change_hiringenquiry",
        "view_employeetransitionenquiry",
        "change_employeetransitionenquiry",
    ],
    "ENTER Careers Review": ["view_careerapplication", "change_careerapplication"],
    "ENTER Private Candidate Files": ["view_resume", "download_candidate_resume"],
    "ENTER Private Company Files": [
        "view_hiringenquiry",
        "download_hiring_attachment",
        "view_employeetransitionenquiry",
        "download_employee_list",
    ],
    "ENTER Private Careers Files": ["view_careerapplication", "download_career_resume"],
    "ENTER Operations Review": [
        "view_resumeprocessingjob",
        "view_workerheartbeat",
        "view_enquirynotification",
        "view_deletionrequest",
        "view_filecleanupjob",
    ],
}


class Command(BaseCommand):
    help = "Preview explicit Admin groups; --apply creates them without assigning accounts."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        for name, codenames in GROUPS.items():
            permissions = Permission.objects.filter(
                content_type__app_label="talent",
                codename__in=codenames,
            )
            if permissions.count() != len(codenames):
                raise RuntimeError("Apply the Admin workspace migration before configuring groups.")
            if options["apply"]:
                group, _ = Group.objects.get_or_create(name=name)
                group.permissions.set(permissions)
            self.stdout.write(f"{'Configured' if options['apply'] else 'Preview'}: {name}")
        self.stdout.write("No user assignments or staff flags changed.")
