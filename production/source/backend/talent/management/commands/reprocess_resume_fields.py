"""Controlled dry-run/review queueing; never exports resume text or sends AI in dry-run."""

import json
import time
from collections import Counter

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from talent.models import CandidateProfile, CareerApplication, ResumeExtractionRun
from talent.resume_field_jobs import enqueue_reprocess, rollback_run
from talent.resume_fields import VERSION, rules_fields


class Command(BaseCommand):
    help = "Inspect or queue bounded resume field recovery. Dry-run is the default."

    def add_arguments(self, parser):
        parser.add_argument("--target", choices=["candidates", "careers", "both"], default="both")
        parser.add_argument(
            "--mode", choices=["dry-run", "missing-only", "full-review"], default="dry-run"
        )
        parser.add_argument("--limit", type=int, default=20)
        parser.add_argument("--batch-size", type=int, default=10)
        parser.add_argument("--after-id", type=int, default=0)
        parser.add_argument("--owner-id", type=int)
        parser.add_argument("--expected-version", type=int)
        parser.add_argument("--retry-failed", action="store_true")
        parser.add_argument("--rollback-run", type=int)
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--stored-only", action="store_true")
        parser.add_argument("--max-seconds", type=int, default=120)

    def handle(self, *args, **options):
        if not (1 <= options["limit"] <= 1000 and 1 <= options["batch_size"] <= 50):
            raise CommandError("Use limit 1–1000 and batch size 1–50.")
        write = options["mode"] != "dry-run" or options["rollback_run"]
        if write and not options["apply"]:
            raise CommandError("Writes require explicit --apply.")
        if write and settings.APP_ENV == "production":
            raise CommandError("Production reprocessing is not enabled by this local release.")
        if write and not settings.RESUME_HYBRID_ENABLED:
            raise CommandError("The shared extraction feature is disabled.")
        if options["rollback_run"]:
            try:
                run = ResumeExtractionRun.objects.get(pk=options["rollback_run"])
            except ResumeExtractionRun.DoesNotExist as error:
                raise CommandError("Unknown extraction run.") from error
            self.stdout.write(json.dumps({"restored_fields": rollback_run(run)}))
            return
        counts = Counter()
        started = time.monotonic()
        if not 1 <= options["max_seconds"] <= 3600:
            raise CommandError("Use max-seconds 1–3600.")
        models = (
            [CandidateProfile]
            if options["target"] == "candidates"
            else [CareerApplication]
            if options["target"] == "careers"
            else [CandidateProfile, CareerApplication]
        )
        for model in models:
            query = model.objects.filter(pk__gt=options["after_id"]).order_by("pk")
            if options["owner_id"]:
                query = query.filter(pk=options["owner_id"])
            for owner in query.iterator(chunk_size=options["batch_size"]):
                if (
                    counts["examined"] >= options["limit"]
                    or time.monotonic() - started >= options["max_seconds"]
                ):
                    break
                counts["examined"] += 1
                relation = owner.resumes if model is CandidateProfile else owner.resume_versions
                resume = relation.order_by("-version", "-pk").first()
                if not write and not options["stored_only"]:
                    from talent.worker_runtime import preview_fields

                    preview = preview_fields(
                        model._meta.model_name,
                        owner.pk,
                        timeout=max(1, options["max_seconds"] - (time.monotonic() - started)),
                    )
                    counts[preview["status"]] += 1
                    for field, status in preview.get("assessments", {}).items():
                        counts[field + "_" + status] += 1
                    counts["maximum_ai_requests"] += preview.get("maximum_ai_requests", 2)
                elif not write:
                    if resume and resume.extracted_data.get("raw_text"):
                        proposed = rules_fields(resume.extracted_data)
                        for field, quality in proposed["assessments"].items():
                            counts[field + "_" + quality["status"]] += 1
                        counts["maximum_ai_requests"] += 2 * any(
                            q["status"] == "review" for q in proposed["assessments"].values()
                        )
                    else:
                        counts["needs_file_preview"] += 1
                        counts["maximum_ai_requests"] += 2
                else:
                    mode = "missing" if options["mode"] == "missing-only" else "review"
                    result = enqueue_reprocess(
                        owner,
                        mode=mode,
                        expected_version=options["expected_version"],
                        retry_failed=options["retry_failed"],
                        admit_if_idle=True,
                    )
                    counts[result] += 1
                    if result == "worker_backlog":
                        self.stdout.write(json.dumps({"paused": "worker_backlog",
                                                      "counts": dict(counts)}))
                        return
                if counts["examined"] % options["batch_size"] == 0:
                    self.stdout.write(
                        json.dumps(
                            {
                                "progress": dict(counts),
                                "target": model._meta.model_name,
                                "after_id": owner.pk,
                            }
                        )
                    )
        per_request = (
            settings.RESUME_AI_MAX_INPUT_TOKENS * settings.RESUME_AI_INPUT_USD_PER_MILLION
            + settings.RESUME_AI_MAX_OUTPUT_TOKENS * settings.RESUME_AI_OUTPUT_USD_PER_MILLION
        ) / 1000000
        self.stdout.write(
            json.dumps(
                {
                    "mode": options["mode"],
                    "parser_version": VERSION,
                    "counts": dict(counts),
                    "maximum_estimated_ai_usd": str(per_request * counts["maximum_ai_requests"]),
                    "estimation": "Upper bound using configured token ceilings; no "
                    "API calls in dry-run.",
                }
            )
        )
