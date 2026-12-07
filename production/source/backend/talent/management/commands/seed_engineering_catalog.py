from django.core.management.base import BaseCommand
from django.db import transaction

from talent.intelligence_catalog import catalog_rows
from talent.models import EngineeringSignal


class Command(BaseCommand):
    help = "Idempotently install the ENTER capability catalog; does not process resumes."

    @transaction.atomic
    def handle(self, *args, **options):
        for row in catalog_rows():
            key = row.pop("key")
            EngineeringSignal.objects.update_or_create(key=key, defaults=row)
        self.stdout.write(self.style.SUCCESS("Engineering catalog installed."))
