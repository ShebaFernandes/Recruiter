"""Guarded application of privately reviewed, blank-only audit corrections.

This is an operations helper, not an import/reprocessing endpoint. It never clears
answers, calls model save hooks, changes resumes, or creates notifications.
"""

import hashlib
import json
import re

from django.contrib.admin.models import LogEntry
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction

from .admin_resume_columns import resume_column_values
from .models import CandidateProfile, Resume
from .resume_field_quality import ACADEMIC, ACTION, EMAIL, URL

ALLOWED_FIELDS = {"current_company", "headline", "education"}


def row_digest(row):
    return hashlib.sha256(
        json.dumps(row, sort_keys=True, cls=DjangoJSONEncoder).encode()
    ).hexdigest()


def normalized(value):
    return re.sub(r"\s+", " ", value).strip().casefold()


def protected_fields(profile, resumes):
    protected = set()
    for resume in resumes:
        data = resume.extracted_data or {}
        protected.update(data.get("_candidate_edited_fields") or [])
        protected.update(data.get("_pending_fields") or {})
        protected.update((data.get("_field_quality") or {}).get("rejected") or {})
    aliases = {
        field.name: {
            field.name.casefold(),
            str(field.verbose_name).casefold(),
            field.name.replace("_", " "),
        }
        for field in CandidateProfile._meta.fields
    }
    for message in LogEntry.objects.filter(
        content_type__app_label="talent",
        content_type__model="candidateprofile",
        object_id=str(profile.pk),
        action_flag=2,
    ).values_list("change_message", flat=True):
        try:
            entries = json.loads(message)
            if not isinstance(entries, list):
                raise ValueError("Opaque change history")
            for entry in entries:
                changed = {str(v).casefold() for v in entry.get("changed", {}).get("fields", [])}
                for field, names in aliases.items():
                    if changed & names:
                        protected.add(field)
        except (TypeError, ValueError, AttributeError):
            protected.update(ALLOWED_FIELDS)
    if "work_experiences" in protected:
        protected.update({"current_company", "headline"})
    return protected


def source_supported(field, value, text):
    values = value if isinstance(value, list) else [value]
    if not values or not isinstance(text, str):
        return False
    for item in values:
        if not isinstance(item, str) or not item.strip():
            return False
        if normalized(item) not in normalized(text) or URL.search(item) or EMAIL.search(item):
            return False
        if field == "education" and not ACADEMIC.search(item):
            return False
        if field != "education" and (
            len(item) > 100 or ACTION.match(item) or re.match(r"^[•●–*]", item.strip())
        ):
            return False
    return True


@transaction.atomic
def apply_reviewed_blanks(plan, *, apply=False):
    """Recheck every receipt under row locks; leave stale/protected rows untouched."""
    if not isinstance(plan, list) or len(plan) > 100:
        raise ValueError("Expected at most 100 privately reviewed field corrections")
    keys = [(item["candidate_id"], item["field"]) for item in plan]
    if len(keys) != len(set(keys)) or any(field not in ALLOWED_FIELDS for _, field in keys):
        raise ValueError("Duplicate or unsupported correction field")
    approved, skipped = [], []
    for candidate_id in sorted({pk for pk, _ in keys}):
        profile = CandidateProfile.objects.select_for_update().filter(pk=candidate_id).first()
        items = [item for item in plan if item["candidate_id"] == candidate_id]
        if not profile:
            skipped.extend(
                {
                    "candidate_id": candidate_id,
                    "field": i["field"],
                    "reason": "Profile no longer exists",
                }
                for i in items
            )
            continue
        profile_row = CandidateProfile.objects.filter(pk=candidate_id).values().get()
        resumes = list(
            Resume.objects.select_for_update()
            .filter(candidate_id=candidate_id)
            .order_by("-uploaded_at", "-pk")
        )
        latest = resumes[0] if resumes else None
        protected = protected_fields(profile, resumes)
        supplement = resume_column_values(profile, latest)
        for item in items:
            field = item["field"]
            reason = ""
            if row_digest(profile_row) != item["profile_digest"]:
                reason = "Profile changed after confirmation"
            elif getattr(profile, field) not in (None, "", []):
                reason = "A saved answer is present"
            elif field in protected:
                reason = "Edited, pending or rejected field is protected"
            elif not latest or latest.pk != item["resume_id"]:
                reason = "Latest resume changed"
            elif (
                row_digest(Resume.objects.filter(pk=latest.pk).values().get())
                != item["resume_digest"]
            ):
                reason = "Resume or extraction changed"
            elif supplement.get(field) != item["proposed"]:
                reason = "Current evidence-bound admin supplement disagrees"
            elif not source_supported(
                field, item["proposed"], latest.extracted_data.get("raw_text")
            ):
                reason = "Exact unambiguous text evidence is missing"
            if reason:
                skipped.append({"candidate_id": candidate_id, "field": field, "reason": reason})
            else:
                approved.append({**item, "before": profile_row[field]})
    # All locks and validations happen before the first write. QuerySet.update
    # deliberately preserves candidate timestamps, consent, save hooks and mail.
    if apply:
        for candidate_id in sorted({item["candidate_id"] for item in approved}):
            updates = {
                item["field"]: item["proposed"]
                for item in approved
                if item["candidate_id"] == candidate_id
            }
            assert CandidateProfile.objects.filter(pk=candidate_id).update(**updates) == 1
    return {
        "applied": apply,
        "approved": approved,
        "skipped": skipped,
        "fields": len(approved),
        "profiles": len({i["candidate_id"] for i in approved}),
    }
