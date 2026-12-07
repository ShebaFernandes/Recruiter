from django.core.management.base import BaseCommand

from talent.admin_access import configure_application_review_group


class Command(BaseCommand):
    help = "Configure application-view permissions only; does not create or enroll staff."

    def handle(self, *args, **options):
        configure_application_review_group()
        self.stdout.write("Application reviewer group configured with view permission only.")
