"""Read-only, evidence-bound supplements for blank candidate admin columns."""

import re
from copy import deepcopy

from .admin_resume_sections import (
    delimited_current_role,
    education_values,
    layout_current_role,
    multiline_current_role,
)
from .employment_reconciliation import trusted_rows
from .resume_field_quality import validate_resume_columns


def explicit_current_role(text):
    """Recover only a single-line employer/title with an explicit ongoing date range."""
    from .services import (
        DATE_RANGE_PATTERN,
        EXPERIENCE_HEADINGS,
        _concise_role,
        _plausible_employer_line,
        _section_lines,
    )

    lines = [
        "Experience" if line.strip().casefold() == "experiences" else line.strip()
        for line in text.splitlines()
    ]
    found = []
    for line in _section_lines(lines, EXPERIENCE_HEADINGS):
        matches = list(DATE_RANGE_PATTERN.finditer(line))
        if len(matches) != 1 or not re.search(r"(?i)\b(?:present|current|now)\b", matches[0][0]):
            continue
        header = re.sub(r"^\s*\d+[.)]\s*", "", line[: matches[0].start()]).strip(" |")
        parts = re.split(r"\s+[–—]\s+|\s*\|\s*|\s+at\s+", header)
        if len(parts) != 2:
            continue
        options = [
            (company.strip(), role.strip())
            for company, role in (parts, parts[::-1])
            if _plausible_employer_line(company.strip()) and _concise_role(role.strip())
        ]
        if len(options) == 1 and options[0] not in found:
            found.append(options[0])
    if len(found) == 1:
        return found[0]
    return (multiline_current_role(text) or layout_current_role(text)
            or delimited_current_role(text)) if not found else None


def resume_column_values(profile, resume):
    """Never replace saved answers or expose pending/rejected extraction proposals."""
    if (
        not resume
        or resume.candidate_id != profile.pk
        or resume.processing_status != "completed"
        or resume.scan_status != "clean"
    ):
        return {}
    if profile.current_company and profile.headline and profile.education:
        return {}
    data = resume.extracted_data
    if not isinstance(data, dict) or data.get("_identity_issue") or data.get("_blocked_proposals"):
        return {}
    blocked = set(data.get("_candidate_edited_fields") or [])
    blocked.update(data.get("_pending_fields") or {})
    blocked.update((data.get("_field_quality") or {}).get("rejected") or {})
    proposals = {}
    # Only an unambiguous, explicitly current and evidence-supported employment row.
    current = [
        row
        for row in trusted_rows(data)
        if row.get("is_current") is True
        and not row.get("end_date")
        and row.get("confidence_status") == "supported"
        and all(
            str(row[key]).casefold() in str(row["source_evidence"]).casefold()
            for key in ("company", "role")
        )
    ]
    if len(current) == 1:
        proposals.update(current_company=current[0]["company"], headline=current[0]["role"])
    elif not current and not data.get("work_experiences") and isinstance(data.get("raw_text"), str):
        role = explicit_current_role(data["raw_text"])
        if role:
            proposals.update(current_company=role[0], headline=role[1])
    # Reuse existing section parsing on saved text; no external provider or file read.
    if not profile.education and "education" not in blocked:
        education = data.get("education")
        if isinstance(education, list) and education:
            proposals["education"] = deepcopy(education)
        elif isinstance(data.get("raw_text"), str):
            proposals["education"] = education_values(data["raw_text"])
    # Never attach a title from a different employer to a saved candidate answer.
    for field in ("current_company", "headline"):
        saved = getattr(profile, field)
        proposed = proposals.get(field)
        if saved and proposed and saved.strip().casefold() != proposed.strip().casefold():
            proposals.pop("current_company", None)
            proposals.pop("headline", None)
            break
    validate_resume_columns(proposals)
    return {
        field: value
        for field, value in proposals.items()
        if field in {"education", "current_company", "headline"}
        and field not in blocked
        and not getattr(profile, field)
        and value
    }


def ordered_skills(skills, strongest):
    """Keep every saved skill, placing authorized strongest skills first."""
    result, seen = [], set()
    for values in (strongest, skills):
        if not isinstance(values, list):
            continue
        for value in values:
            if not isinstance(value, str) or not value.strip():
                continue
            value = value.strip()
            if value.casefold() not in seen:
                result.append(value)
                seen.add(value.casefold())
    return result
