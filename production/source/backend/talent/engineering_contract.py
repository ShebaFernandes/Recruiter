"""Provider-independent publication contract. Proposals never establish verification.

Necessary-evidence rules are conservative vetoes, not a semantic truth oracle.
The existing assertion schema remains canonical; normalized envelopes are diagnostics.
"""

import hashlib
import json
import re
from copy import deepcopy

from .capability_guard import guard_capabilities
from .engineering_source_context import prepare_evidence_windows
from .intelligence_catalog import catalog_rows
from .ownership_guard import guard_findings

CONTRACT_VERSION = "engineering-evidence-v1"
VALIDATION_POLICY_VERSION = "backend-p0-v7"


def catalog_digest(catalog=None):
    catalog = catalog if catalog is not None else {r["key"]: r["label"] for r in catalog_rows()}
    return hashlib.sha256(json.dumps(catalog, sort_keys=True).encode()).hexdigest()


def validate_semantics(payload, source):
    contextual, review = prepare_evidence_windows(payload, source)
    guarded, ownership_review = guard_findings(contextual, source)
    review.extend(ownership_review)
    guarded, capability_review = guard_capabilities(guarded, source)
    review.extend(capability_review)
    for row in guarded["findings"]:
        details = row.get("details", {})
        detail_requirements = {
            "production_depth": (
                r"production|pilot|\bpoc\b|prototype|staging|"
                r"live.{0,35}(?:service|customer|request|traffic)|paying customers"
            ),
            "architecture_decision": r"design|architect|chose|decid|trade.?off",
            "ownership": r"\bown(?:ed|ership)?\b|responsib|accountab|technical direction",
            "constraint": r"budget|deadline|limited|constraint|under.{0,20}(?:cost|time|resource)",
        }
        for field, pattern in detail_requirements.items():
            fact = details.get(field)
            invalid = fact and fact["value"] and not re.search(pattern, fact["value"], re.I)
            if field == "production_depth" and fact and fact["value"]:
                from .backend_evidence_guard import maturity_evidence

                value_stage = maturity_evidence(fact["value"])
                source_stage = maturity_evidence(fact["quote"])
                invalid = (
                    not value_stage
                    or not source_stage
                    or (
                        value_stage[0] != source_stage[0]
                        and not (
                            value_stage[0] == "production" and source_stage[0] == "large_scale"
                        )
                    )
                )
            if invalid:
                details.pop(field)
                review.append(
                    {
                        "reason": "unsupported_detail_semantics",
                        "field": field,
                        "finding": deepcopy(row),
                    }
                )
        date = details.get("demonstrated_date")
        # An employment interval cannot date a particular accomplishment.
        if date and re.search(
            r"\b(?:19|20)\d{2}\s*(?:[-–—]|to)\s*(?:(?:19|20)\d{2}|present|current)",
            date["quote"],
            re.I,
        ):
            details.pop("demonstrated_date")
            review.append(
                {
                    "reason": "employment_interval_is_not_achievement_date",
                    "field": "demonstrated_date",
                    "finding": deepcopy(row),
                }
            )
    return guarded, review


def normalized_finding(row, source_reference):
    """Expose requested contract fields without duplicating persistent assertion models."""
    details = row.get("details", {})
    value = lambda key: details.get(key, {}).get("value", "")  # noqa: E731
    contribution = value("personal_contribution")
    return {
        "capability_id": row["signal_key"],
        "engineering_conclusion": row["finding"],
        "evidence_quote": row["quote"],
        "source_reference": source_reference,
        "contribution_type": "individual"
        if re.search(r"\bI\b|personally", contribution)
        else "team"
        if re.search(r"\bwe\b|team", contribution, re.I)
        else "unknown",
        "ownership_level": value("ownership") or "unknown",
        "project_reference": row["project_name"] or None,
        "employment_reference": value("employment_company") or None,
        "date_evidence": details.get("demonstrated_date"),
        "confidence": None,
        "uncertainty_reason": "AI proposal; capability and personal scope require assessment.",
    }
