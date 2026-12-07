"""Versioned ranking of recorded evidence, never an automated competence verdict."""

import re
from datetime import date

VERSION = "engineering-evidence-v4"
WEIGHTS = {
    "ownership": 20,
    "complexity": 15,
    "production": 15,
    "scale": 15,
    "recency": 10,
    "evidence_strength": 25,
}
STRENGTH = {"unverified": 1, "supported": 2, "recruiter_assessed": 3, "verified": 4}
RELIABILITY = {"unverified": 0.5, "supported": 0.7, "recruiter_assessed": 0.85, "verified": 1.0}
LABELS = {
    "ownership": "Ownership depth",
    "complexity": "Problem complexity evidence",
    "production": "Production depth",
    "scale": "Scale relevance",
    "recency": "Recency of relevant work",
    "evidence_strength": "Evidence strength",
}


def evidence_ok(assertion):
    return [
        e for e in assertion.evidence.all() if e.quote.strip() and e.quote in e.source.original_text
    ]


def fact(assertion, name):
    value = assertion.details.get(name, {})
    quote = value.get("quote", "")
    text = value.get("value", "")
    if not quote or not text or text not in quote:
        return ""
    return text if any(
        quote in e.quote and e.quote in e.source.original_text for e in assertion.evidence.all()
    ) else ""


def assessment_status(assertion):
    status = assertion.status
    from .intelligence_services import is_verification_evidence

    if status == "verified" and not any(
        is_verification_evidence(e) for e in evidence_ok(assertion)
    ):
        return "unverified"
    return status


def item(assertion, value, label, explanation):
    status = assessment_status(assertion)
    return {
        "value": value,
        "label": label,
        "explanation": explanation,
        "state": "claim" if status == "unverified" else "supported",
        "verification": status,
        "assertion_ids": [assertion.pk],
        "effective_value": round(value * RELIABILITY.get(status, 0), 4),
    }


def ownership(assertion):
    text = fact(assertion, "ownership")
    personal = fact(assertion, "personal_contribution")
    if not personal and any(
        assertion.personal_contribution in e.quote for e in evidence_ok(assertion)
    ):
        personal = assertion.personal_contribution
    if not text and not personal:
        return None
    lower = text.lower()
    if re.search(r"\b(?:not|never)\b", lower):
        return None
    if re.search(r"(?:owned|led|set).{0,30}(?:architecture|technical direction)", lower):
        value, label = 4, "Architecture or technical direction ownership claimed"
    elif re.search(r"(?:owned|led).{0,30}(?:system|service|platform|end.to.end)", lower):
        value, label = 3, "System or service ownership claimed"
    elif re.search(r"(?:owned|led).{0,30}(?:module|component|feature)", lower):
        value, label = 2, "Module or feature ownership claimed"
    else:
        value, label = 1, "Contribution recorded; ownership scope not established"
    result = item(
        assertion, value, label, (text or personal) + f" Attribution: {assertion.attribution}."
    )
    if assertion.attribution != "individual":
        result["effective_value"] = round(result["effective_value"] * 0.5, 4)
    return result


def complexity(assertion):
    problem = fact(assertion, "problem")
    if not problem:
        return None
    facets = [
        name
        for name in ["constraint", "tradeoff", "architecture_decision", "outcome"]
        if fact(assertion, name)
    ]
    value = min(4, 1 + len(facets))
    return item(
        assertion,
        value,
        "Problem and " + str(len(facets)) + " supporting dimensions recorded",
        problem
        + (
            " Supporting evidence: " + ", ".join(name.replace("_", " ") for name in facets) + "."
            if facets
            else ""
        )
        + " This describes the available complexity evidence, not a verified difficulty grade.",
    )


def production(assertion):
    text = fact(assertion, "production_depth")
    quote = assertion.details.get("production_depth", {}).get("quote", "")
    from .backend_evidence_guard import maturity_evidence

    maturity = maturity_evidence(text)
    context = maturity_evidence(quote)
    if (
        not maturity
        or not context
        or (
            maturity[0] != context[0]
            and not (maturity[0] == "production" and context[0] == "large_scale")
        )
        or maturity[0] == "staging"
    ):
        return None
    value, label = {
        "large_scale": (4, "Large-scale production stated"),
        "production": (3, "Production use stated"),
        "pilot": (2, "Pilot stated"),
        "prototype": (1, "POC or prototype stated"),
    }[maturity[0]]
    return item(assertion, value, label, text)


def recency(assertion, today):
    from .evidence_dates import demonstration_start, is_recent

    demonstrated = assertion.demonstrated_on
    if demonstration_start(assertion, today) is None:
        return None
    value, label = (
        (4, "Within 12 months")
        if is_recent(assertion, 12, today)
        else (3, "Within 24 months")
        if is_recent(assertion, 24, today)
        else (2, "Within 48 months")
        if is_recent(assertion, 48, today)
        else (1, "More than 48 months ago")
    )
    return item(
        assertion,
        value,
        label,
        f"Demonstrated {demonstrated.isoformat()} ({assertion.date_precision} precision); "
        "upload time is not used.",
    )


def scale(assertion, criteria):
    conditions = list(criteria.get("numeric_filters", []))
    if criteria.get("min_events_per_day") is not None:
        conditions.append(
            {
                "unit": "events",
                "period": "day",
                "minimum": criteria["min_events_per_day"],
                "maximum": None,
                "signal": "",
                "context": "",
            }
        )
    from .evidence_measurements import grounded_measurement

    eligible = []
    for measurement in assertion.measurements.all():
        if not grounded_measurement(assertion, measurement):
            continue
        if not conditions and measurement.unit in {
            "events",
            "requests",
            "transactions",
            "users",
            "records",
            "tokens",
            "images",
            "gpus",
            "nodes",
            "services",
            "GB",
            "TB",
        }:
            eligible.append((measurement, 2))
        for condition in conditions:
            if measurement.unit != condition["unit"] or measurement.period != condition["period"]:
                continue
            if condition.get("signal") and assertion.signal.key != condition["signal"]:
                continue
            if (
                condition.get("context")
                and condition["context"].casefold() not in measurement.context.casefold()
            ):
                continue
            if condition["minimum"] is not None and measurement.value < condition["minimum"]:
                continue
            if condition["maximum"] is not None and measurement.value > condition["maximum"]:
                continue
            eligible.append((measurement, 4))
    if not eligible:
        return None
    measurement, value = max(eligible, key=lambda pair: pair[1])
    return item(
        assertion,
        value,
        "Meets a requested measurement" if value == 4 else "Quantified scale recorded",
        f"{measurement.value.normalize():f} {measurement.unit}"
        + (f"/{measurement.period}" if measurement.period else "")
        + f". Attribution: {assertion.attribution}. Without a requested threshold, "
        "larger numbers receive no extra weight.",
    )


def rank_result(row, criteria, today=None):
    today = today or date.today()
    relevant = list(row.get("semantic_matches") or row["assertions"])
    # Supporting records may contribute only through an established shared project.
    projects = {
        a.project_id
        for a in relevant
        if a.project_id and "project context not established" not in a.project.name.lower()
    }
    for assertion in row["assertions"]:
        if assertion.project_id in projects and assertion not in relevant:
            relevant.append(assertion)
    from .engineering_context import CONTEXTUAL_SIGNALS

    # Context is excluded before deduplication so it cannot suppress technical evidence.
    relevant_for_credit = [a for a in relevant
                           if a.status not in {"disputed", "not_established"}
                           and a.signal.key not in CONTEXTUAL_SIGNALS]
    # Identical text supporting multiple signals or resume versions gets no volume bonus.
    unique = {}
    for assertion in relevant_for_credit:
        if not evidence_ok(assertion):
            continue
        identity = (
            assertion.finding.casefold(),
            tuple(sorted(e.quote.casefold() for e in evidence_ok(assertion))),
        )
        previous = unique.get(identity)
        if previous is None or STRENGTH.get(assessment_status(assertion), 0) > STRENGTH.get(
            assessment_status(previous), 0
        ):
            unique[identity] = assertion
    from .engineering_context import CONTEXTUAL_SIGNALS

    eligible = [a for a in unique.values()
                if a.status not in {"disputed", "not_established"}
                and a.signal.key not in CONTEXTUAL_SIGNALS]
    factors = {}
    for key in WEIGHTS:
        options = []
        for assertion in eligible:
            if key == "evidence_strength":
                status = assessment_status(assertion)
                result = item(
                    assertion,
                    STRENGTH.get(status, 0),
                    status.replace("_", " ").title(),
                    (
                        "Based on recorded verification status and source traceability, "
                        "not AI confidence."
                    ),
                )
                result["effective_value"] = result["value"]
            elif key == "scale":
                result = scale(assertion, criteria)
            elif key == "recency":
                result = recency(assertion, today)
            else:
                result = globals()[key](assertion)
            if result:
                options.append(result)
        best = max(
            options, key=lambda option: (option["effective_value"], option["value"]), default=None
        )
        factors[key] = (
            {**best, "name": LABELS[key], "weight": WEIGHTS[key]}
            if best
            else {
                "name": LABELS[key],
                "weight": WEIGHTS[key],
                "value": None,
                "effective_value": None,
                "label": "Not Established",
                "state": "not_established",
                "explanation": "No usable relevant evidence recorded.",
                "assertion_ids": [],
                "verification": None,
            }
        )
    available = sum(f["weight"] for f in factors.values() if f["value"] is not None)
    ordering_value = (
        sum(f["effective_value"] * f["weight"] for f in factors.values() if f["value"] is not None)
        / available
        if available
        else 0
    )
    row["ranking"].update(
        version=VERSION,
        factors=factors,
        known_factors=sum(f["value"] is not None for f in factors.values()),
        total_factors=len(WEIGHTS),
        explanation=(
            "Ranks the quality of available relevant evidence. Unknown factors are "
            "excluded from the weighted average; disputed findings add no ranking support."
        ),
    )
    if any(a.status == "disputed" for a in relevant):
        row["review_required"] = True
        if "Conflicting evidence needs review" not in row["missing"]:
            row["missing"].append("Conflicting evidence needs review")
    if any(a.status == "verified" and assessment_status(a) != "verified" for a in relevant):
        row["review_required"] = True
        row["missing"].append("Verified status needs linked assessment or independent evidence")
    from .prompt_conditions import preference_ranking

    preference = (
        preference_ranking(row["_candidate_object"], relevant, criteria)
        if "_candidate_object" in row
        else {"bonus": 0, "groups": [], "explanation": "No preference context supplied."}
    )
    row["ranking"]["preferences"] = preference
    from .role_relevance import explain_role

    row["ranking"].update(explain_role(row, criteria))
    # Internal ordering value is deliberately not a match percentage in the API.
    role = row["ranking"]["role_relevance"]
    transfer = row["ranking"]["technical_transferability"]
    return (
        role["ordering_value"],
        round(ordering_value + preference["bonus"], 6),
        available,
        transfer["ordering_value"],
        row["ranking"].get("semantic_similarity", 0),
        -row["candidate"]["id"],
    )
