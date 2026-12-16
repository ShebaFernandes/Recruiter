"""Internal bounded, rules-only file preview. No persistence and no external AI."""

import hashlib
import json
import time

from django.core.management.base import BaseCommand

from talent.models import CandidateProfile, CareerApplication
from talent.resume_fields import rules_fields
from talent.resume_processing import get_resume_scanner
from talent.services import parse_resume


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("owner_kind", choices=["candidateprofile", "careerapplication"])
        parser.add_argument("owner_id", type=int)

    def handle(self, *args, **options):
        started = time.monotonic()
        result = {"status": "preview_failed", "assessments": {}}
        try:
            model = (
                CandidateProfile
                if options["owner_kind"] == "candidateprofile"
                else CareerApplication
            )
            owner = model.objects.get(pk=options["owner_id"])
            relation = owner.resumes if model is CandidateProfile else owner.resume_versions
            resume = relation.order_by("-version", "-pk").first()
            if resume and resume.scan_status == "infected":
                result["status"] = "security_blocked"
            else:
                file = (
                    resume.file if resume else owner.resume if model is CareerApplication else None
                )
                name = resume.original_name if resume else owner.original_filename if file else ""
                if file:
                    with file.open("rb") as source:
                        if not resume or resume.scan_status != "clean":
                            get_resume_scanner().scan(source)
                        fields = rules_fields(parse_resume(source, name))
                        source.seek(0)
                        hasher = hashlib.sha256()
                        while chunk := source.read(65536):
                            hasher.update(chunk)
                    result = {
                        "status": "previewed",
                        "resume_version": resume.version if resume else 1,
                        "file_sha256": hasher.hexdigest(),
                        "assessments": {
                            key: quality["status"] for key, quality in fields["assessments"].items()
                        },
                        "counts": {
                            "skills": len(fields["skills"]),
                            "education": len(fields["education"]),
                        },
                        "maximum_ai_requests": 2
                        * any(q["status"] == "review" for q in fields["assessments"].values()),
                    }
                else:
                    result["status"] = "no_file"
        except Exception:
            pass  # No storage/provider/parser messages or document content in output.
        result["seconds"] = round(time.monotonic() - started, 3)
        self.stdout.write(json.dumps(result))
