"""Read-only current-policy checks for unassessed historical AI interpretations.

Original assertions, sources, corrections and human assessments are never rewritten.
A withheld interpretation is unknown, not evidence of missing competence.
"""

from .engineering_contract import VALIDATION_POLICY_VERSION, validate_semantics


def historical_withholding_reason(assertion):
    if assertion.origin != "ai_inference" or assertion.status != "unverified":
        return None
    job = assertion.extraction_job
    if job is None or not job.extractor_version.startswith("ai"):
        return None
    if job.checkpoint.get("validation_policy_version") == VALIDATION_POLICY_VERSION:
        return None
    # Re-check only an exact original claim, not a convenient unrelated excerpt.
    sources = [
        e.source
        for e in assertion.evidence.all()
        if assertion.finding in e.quote
        and e.source.kind == "candidate_claim"
        and assertion.finding in e.source.original_text
    ]
    if not sources:
        return "historical_ai_source_requires_review"
    row = dict(
        signal_key=assertion.signal.key,
        quote=assertion.finding,
        finding=assertion.finding,
        origin="ai_inference",
        details={},
        project_name="",
        project_quote="",
    )
    # Every matching source must support the interpretation; do not cherry-pick context.
    for source in sources:
        accepted, review = validate_semantics({"findings": [row]}, source.original_text)
        if not accepted["findings"]:
            return review[0]["reason"] if review else "historical_ai_requires_review"
    return None
