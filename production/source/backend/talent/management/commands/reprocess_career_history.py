"""Rebuild latest clean resume career evidence without replacing candidate-owned history."""

from collections import Counter
from copy import deepcopy

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from talent.candidate_experience import name_tokens, resume_identity_issue
from talent.employment_reconciliation import reconcile_employment, trusted_rows
from talent.models import CandidateProfile, Resume
from talent.resume_processing import _employment_outcome
from talent.services import parse_resume

VERSION = "career-single-column-v2"
KEYS = (
    "work_experiences",
    "_employment_parse",
    "_employment_outcome",
    "_document_layout",
    "_evidence_views",
    "_layout_routing",
    "_layout_review_required",
    "_layout_review_reason",
)


class Command(BaseCommand):
    help = "Reprocess affected latest clean career histories locally; dry run unless --apply."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--limit", type=int, default=500)

    def handle(self, *args, **options):
        counts = Counter()
        for profile in CandidateProfile.objects.order_by("pk").iterator():
            resume = profile.resumes.first()
            if not resume or resume.scan_status != "clean":
                continue
            original = resume.extracted_data or {}
            outcome = original.get("_employment_outcome") or {}
            if outcome.get("status") not in {None, "review_required"}:
                continue
            if original.get("_career_reprocess_version") == VERSION:
                continue
            if resume.processing_status not in {"completed", "failed"}:
                continue
            if counts["examined"] >= options["limit"]:
                break
            counts["examined"] += 1
            try:
                with resume.file.open("rb") as source:
                    parsed = parse_resume(source, resume.original_name)
            except FileNotFoundError:
                counts["missing_file"] += 1
                continue
            except Exception:
                counts["parse_or_storage_error"] += 1
                continue
            probe = deepcopy(original)
            if parsed.get("full_name"):
                probe["full_name"] = parsed["full_name"]
            resume.extracted_data = probe
            if resume_identity_issue(resume, profile) or (
                name_tokens(parsed.get("full_name", ""))
                and name_tokens(profile.full_name)
                and name_tokens(parsed["full_name"]) != name_tokens(profile.full_name)
            ):
                counts["identity_review"] += 1
                continue
            parsed_outcome = _employment_outcome(parsed)
            rows = trusted_rows(parsed)
            if not rows or parsed_outcome["status"] not in {"verified_fallback", "verified_ai"}:
                counts["no_supported_roles"] += 1
                continue
            counts["supported_resumes"] += 1
            if not options["apply"]:
                continue
            with transaction.atomic():
                current = Resume.objects.select_for_update().get(pk=resume.pk)
                candidate = CandidateProfile.objects.select_for_update().get(pk=profile.pk)
                if candidate.resumes.first().pk != current.pk or (
                    current.processing_status not in {"completed", "failed"}
                ):
                    counts["changed_during_run"] += 1
                    continue
                previous = current.extracted_data or {}
                conflicts = reconcile_employment(candidate, rows, complete=False)
                merged = deepcopy(previous)
                history = merged.setdefault("_career_reprocess_history", [])
                history.append(
                    {
                        "at": timezone.now().isoformat(),
                        "version": VERSION,
                        "previous": {
                            key: previous.get(key) for key in KEYS if key != "_evidence_views"
                        },
                    }
                )
                for key in KEYS:
                    merged.pop(key, None)
                    if key in parsed:
                        merged[key] = parsed[key]
                merged["_employment_outcome"] = parsed_outcome
                merged["_employment_outcome"].update(
                    saved_role_count=candidate.work_experiences.count(),
                    profile_state="pending_candidate_review" if conflicts else "applied",
                    stale_profile_preserved=bool(conflicts),
                )
                if conflicts:
                    merged.setdefault("_pending_fields", {})["work_experiences"] = conflicts
                    merged["_needs_review"] = True
                    counts["conflicts_preserved"] += 1
                merged["_career_reprocess_version"] = VERSION
                current.extracted_data = merged
                current.save(update_fields=["extracted_data"])
                counts["updated"] += 1
                if current.processing_status == "failed":
                    # This command repairs career evidence only, not the full upload state.
                    counts["full_resume_retry_still_needed"] += 1
            if counts["updated"] % 25 == 0:
                self.stdout.write(f"Updated {counts['updated']} career histories", ending="\n")
        self.stdout.write(str(dict(counts)))
