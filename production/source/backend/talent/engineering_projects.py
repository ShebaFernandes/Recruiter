"""Bounded, resumable project extraction through the existing AI accounting boundary."""

import hashlib
import json
import re
import time

from django.conf import settings
from django.core.exceptions import ValidationError


class ExtractionLimit(Exception):
    pass


SECTION_POLICY_VERSION = "metadata-only-v1"
# Deliberately narrow: unfamiliar titles or any extra prose still go to extraction.
# Do not treat absence of action keywords as evidence that a section is unimportant.
ROLE_HEADER = re.compile(
    r"Role:\s*(?:(?:Junior|Senior|Staff|Principal|Lead)\s+)?"
    r"(?:Backend|Frontend|Front End|Mobile|Software|Full Stack|Platform|"
    r"AI/ML|AI_ML|Machine Learning|Data Science|Data_Science|DevOps|DevOps_SRE|SRE)"
    r"\s+(?:Engineer|Developer)",
    re.I,
)


def metadata_only_section(text):
    """Recognize only explicit, known role metadata and the synthetic heading.

    Project/employer context, skills, dates, metrics, denials and any unknown line
    are never skipped. Original sections and source text are not changed.
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return bool(lines) and all(
        line == "SYNTHETIC EVALUATION ONLY" or ROLE_HEADER.fullmatch(line)
        for line in lines
    )


def _save_checkpoint(job, checkpoint):
    from .models import EngineeringExtractionJob

    updated = EngineeringExtractionJob.objects.filter(
        pk=job.pk, lease_token=job.lease_token, state="processing"
    ).update(checkpoint=checkpoint)
    if not updated:
        raise ValidationError("Extraction lease changed.")
    job.checkpoint = checkpoint


def project_sections(text, max_chars=3000, max_sections=12):
    """Prefer explicit project boundaries; split oversized regions without dropping text."""
    boundaries = [0]
    offset = 0
    previous_start, previous_line = 0, ""
    for line in text.splitlines(keepends=True):
        title = line.strip()
        explicit = re.match(r"(?i)^project\s*:", title)
        heading = (
            len(title) < 180
            and (" | " in title or " — " in title)
            and not re.match(
                r"(?i)^(skills|languages|ai / ml|frameworks|databases|llm apis):", title
            )
        )
        if offset and (explicit or heading):
            start = (
                previous_start
                if explicit and re.match(r"(?i)^\s*(?:Employer|Company)\s*:", previous_line)
                else offset
            )
            if start > boundaries[-1]:
                boundaries.append(start)
        previous_start, previous_line = offset, line
        offset += len(line)
    boundaries.append(len(text))
    sections = []
    for a, b in zip(boundaries[:-1], boundaries[1:], strict=True):
        region = text[a:b]
        while region:
            end = min(len(region), max_chars)
            if end < len(region):
                newline = region.rfind("\n", 0, end)
                if newline > 0:
                    end = newline + 1
            sections.append(region[:end])
            region = region[end:]
    if len(sections) > max_sections:
        raise ExtractionLimit("project_limit")
    return sections or [text]


def extract_projects(job, resume, provider):
    from . import engineering_ai as ai
    from .resume_processing import _record_ai_attempt, _reserve_ai_attempt
    from .resume_understanding import interpretation_text

    text = interpretation_text(resume.extracted_data)
    source = resume.extracted_data.get("raw_text", "")
    if resume.extracted_data.get("_text_truncated"):
        raise ExtractionLimit("input_limit")
    sections = project_sections(text)
    catalog = ai.signal_catalog()
    fingerprint = hashlib.sha256(
        json.dumps(
            {
                "text": text,
                "model": settings.RESUME_AI_MODEL,
                "provider": settings.RESUME_AI_PROVIDER,
                "version": ai.VERSION,
                "instructions": ai.SECTION_INSTRUCTIONS,
                "schema": ai.SCHEMA,
                "catalog": catalog,
                "section_policy": SECTION_POLICY_VERSION,
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()
    checkpoint = job.checkpoint or {
        "fingerprint": fingerprint,
        "sections": len(sections),
        "completed": [],
        "section_policy": SECTION_POLICY_VERSION,
    }
    if checkpoint.get("fingerprint") != fingerprint:
        raise ValidationError("Resume or extraction configuration changed.")
    for index in range(len(checkpoint["completed"]), len(sections)):
        # Re-read consent before every outbound call, not just at job startup.
        resume.refresh_from_db()
        if not ai.allowed(resume):
            raise ExtractionLimit("consent_revoked")
        if metadata_only_section(sections[index]):
            checkpoint["completed"].append({
                "index": index,
                "skipped_reason": "metadata_only",
                "grounded": {"findings": []},
            })
            _save_checkpoint(job, checkpoint)
            continue
        payload = {
            "document_text": sections[index],
            "signal_catalog": catalog,
            "section_index": index + 1,
            "section_count": len(sections),
        }
        instructions = ai.SECTION_INSTRUCTIONS
        serialized = json.dumps(payload, ensure_ascii=False)
        if len(serialized) + len(instructions) > settings.RESUME_AI_MAX_INPUT_CHARS:
            raise ExtractionLimit("input_limit")
        schema = ai.extraction_schema(catalog)
        # Sparse facts avoid spending output tokens on unsupported empty attributes.
        schema["properties"]["findings"]["items"]["properties"]["details"]["required"] = []
        usage = _reserve_ai_attempt(
            job,
            len((serialized + instructions + json.dumps(schema)).encode()) + 1024,
            engineering=True,
        )
        if not usage:
            raise ExtractionLimit("budget_or_attempt_limit")
        response = None
        started = time.monotonic()
        try:
            response = provider.generate(instructions, payload, schema, "engineering_achievements")
            grounding_review = []
            grounded = ai.ground_proposal(response.data, sections[index], review=grounding_review)
            ai.validate_proposal(grounded, sections[index])
            grounded = ai.ground_proposal(grounded, source, review=grounding_review)
            ai.validate_proposal(grounded, source)
        except Exception as error:
            _record_ai_attempt(
                usage,
                response,
                "engineering_extraction_failed",
                int((time.monotonic() - started) * 1000),
                error=error,
            )
            raise
        _record_ai_attempt(usage, response, None, int((time.monotonic() - started) * 1000))
        checkpoint["completed"].append({"index": index, "raw": response.data, "grounded": grounded})
        if grounding_review:
            checkpoint.setdefault("review", []).extend(grounding_review)
        diagnostics = getattr(provider, "last_ownership_review", [])
        if isinstance(diagnostics, list) and diagnostics:
            checkpoint.setdefault("review", []).extend(diagnostics)
        _save_checkpoint(job, checkpoint)
    proposal = {
        "findings": [
            row for part in checkpoint["completed"] for row in part["grounded"]["findings"]
        ]
    }
    ai.validate_proposal(proposal, source)
    return proposal
