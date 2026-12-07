from django.core.management.base import BaseCommand, CommandError

from talent.engineering_extraction import enqueue_resume
from talent.models import Resume


class Command(BaseCommand):
    help = "Explicitly enqueue one completed resume; never performs a bulk backfill."

    def add_arguments(self, parser):
        parser.add_argument("resume_id", type=int)

    def handle(self, *args, **options):
        try:
            resume = Resume.objects.get(pk=options["resume_id"])
        except Resume.DoesNotExist as error:
            raise CommandError("Resume not found.") from error
        job = enqueue_resume(resume)
        if job is None:
            raise CommandError("Extraction disabled, or resume is not completed and clean.")
        self.stdout.write(f"Engineering job {job.pk}: {job.state}")
