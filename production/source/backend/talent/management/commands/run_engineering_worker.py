import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from talent.engineering_extraction import process_next_job


class Command(BaseCommand):
    help = "Process durable local engineering evidence jobs without external AI calls."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, **options):
        while True:
            close_old_connections()
            processed = process_next_job()
            from talent.engineering_ai import process_next_ai_job
            processed = process_next_ai_job() or processed
            if options["once"]:
                break
            if not processed:
                time.sleep(2)
