"""Shared P0 necessary-evidence vetoes, not an expertise or verification score."""

import re

from .engineering_source_context import PERSONAL_WORK, ownership_conflict

PERSONAL_DESIGN = re.compile(
    r"\bI (?:personally )?(?:designed|defined|specified|chose|decided|versioned)\b|"
    r"\bI authored (?:the )?(?:(?:HTTP|REST|gRPC|API|resource) )?"
    r"(?:contracts|interface specification)\b"
    r"(?:\s+and\s+(?:I\s+)?|\s*,\s*)"
    r"(?:chose|selected|selecting|defined|defining|specified|specifying|decided)\b",
    re.I,
)


def unsupported_backend_reason(row, source):
    key, quote = row.get("signal_key", ""), row.get("quote", "")
    # Negated actions cannot supply positive evidence. Do not erase the original.
    positive = re.sub(
        r"\b(?:did not|do not|never|have not|was not|not|no)\b[^.!?\n;]*", "", quote, flags=re.I
    )
    personal = bool(PERSONAL_WORK.search(positive))
    if key in {"universal-ownership-depth", "backend-backend-system-ownership"}:
        personal |= bool(re.search(r"\bI (?:own|owned)\b", positive, re.I))
    if ownership_conflict(row, source):
        return "conflicting_ownership_requires_reconciliation"
    if (
        (
            key.startswith("backend-")
            or key
            in {
                "universal-domain-depth",
                "universal-ownership-depth",
                "universal-failure-recovery",
                "universal-technical-depth-vs-exposure",
                "universal-architecture-decisions",
                "universal-performance-optimisation",
                "universal-measurable-impact",
            }
        )
        and re.search(r"\b(?:our|the) (?:company|team|group)|\bwe\b", positive, re.I)
        and not personal
    ):
        return "company_or_team_context_without_personal_work"
    if (
        key == "universal-production-depth"
        and re.search(
            r"\bI (?:only )?(?:supported|assisted|helped|observed|attended)\b", positive, re.I
        )
        and not personal
    ):
        return "clarify_personal_production_engineering_activity"
    if key == "universal-repeatability-of-achievement" and not re.search(
        r"(?:across|in|for|on) (?:both|multiple|several|two|three|different) "
        r"(?:projects|systems|products|companies|services)|"
        r"(?:second|another|subsequent) (?:project|system|product|company|service)",
        positive,
        re.I,
    ):
        return "clarify_achievement_across_distinct_projects"
    if key == "universal-production-depth":
        maturity = maturity_evidence(quote)
        if not maturity or maturity[0] == "staging":
            return "clarify_affirmative_system_maturity"
    if key == "universal-architecture-decisions" and not PERSONAL_DESIGN.search(positive):
        return "clarify_personal_architecture_decision"
    if key == "universal-trade-off-reasoning" and not re.search(
        r"chose|selected|trade.?off|rather than|instead|versus|\bvs\b",
        positive,
        re.I,
    ):
        return "responsibility_is_not_tradeoff_reasoning"
    if key == "universal-performance-optimisation" and not re.search(
        r"profil|optimi[sz]|reduc|improv|faster|fell|tuned|saved",
        positive,
        re.I,
    ):
        return "load_measurement_without_optimisation_work"
    if key == "universal-evidence-freshness" and (
        not re.search(r"\b(?:19|20)\d{2}\b", positive)
        or re.search(r"\b(?:19|20)\d{2}\s*[-–—]\s*(?:20\d{2}|present)", positive, re.I)
    ):
        return "clarify_capability_demonstration_date"
    if key == "backend-api-architecture":
        if not PERSONAL_DESIGN.search(positive) or not re.search(
            r"contract|version|backward|compatib|resource|REST|gRPC|GraphQL|interface|API",
            positive,
            re.I,
        ):
            return "api_implementation_does_not_establish_architecture"
    if key == "backend-database-optimisation" and not re.search(
        r"profil|query tun|optimi[sz]|slow quer|bottleneck|sequential scan|execution plan|"
        r"\bEXPLAIN\b|reduc|improv|connection pool",
        positive,
        re.I,
    ):
        return "schema_creation_does_not_establish_optimisation"
    if key == "universal-failure-recovery":
        if not personal or not re.search(
            r"\bI (?:personally )?(?:restored|recovered|traced|identified|diagnosed|replaced|"
            r"resolved|fixed|investigated|validated|tested|used)\b",
            positive,
            re.I,
        ):
            return "clarify_personal_recovery_actions"
    if key == "universal-domain-depth" and not personal:
        return "domain_context_without_personal_engineering"
    if key == "universal-builder-vs-maintainer" and not re.search(
        r"built|created|maintained|operated|refactor|migrat|evolved|from scratch",
        positive,
        re.I,
    ):
        return "clarify_building_or_maintenance_activity"
    if key == "universal-customer-facing-engineering" and not re.search(
        r"(?:with|for|to) (?:a |the |our )?customers?|customer.{0,30}(?:integration|implementation|"
        r"discovery|issue|support)|client.{0,20}integration",
        positive,
        re.I,
    ):
        return "clarify_direct_customer_engineering_work"
    if key == "universal-stage-of-build" and not re.search(
        r"join|early employee|founding engineer|stage at",
        positive,
        re.I,
    ):
        return "system_maturity_is_not_joining_stage"
    if key == "universal-measurable-impact" and not re.search(
        r"reduc|improv|increas|decreas|saved|\bcut\b|fell|rose|from.{0,40}\bto\b|"
        r"revenue|conversion|retention|cost saving",
        positive,
        re.I,
    ):
        return "workload_measurement_is_not_impact"
    if (
        key in {"backend-system-scale", "universal-scale-built"}
        and re.search(
            r"(?:against|offered|submitted|generated)\s+[\d,]+|[\d,]+\s+generated (?:jobs|tasks)",
            positive,
            re.I,
        )
        and not re.search(
            r"(?:completed|processed|succeeded|successful).{0,30}\d|"
            r"\d[\d,]*.{0,20}(?:completed|successfully processed)",
            positive,
            re.I,
        )
    ):
        return "clarify_successfully_completed_test_workload"
    return None


EXPLICIT_TEST_WORK = re.compile(
    r"\bI (?:personally )?(?:wrote|added|implemented|ran|executed) "
    r"(?:(?:the|a|an|automated|new|unit|integration|regression|contract|end-to-end) )*"
    r"(?:tests?|assertions?)\b(?!\s+(?:plan|proposal|strategy))",
    re.I,
)


def maturity_evidence(text):
    """Return one explicit maturity and its exact wording; conflicting tiers stay unknown."""
    positive = re.sub(
        r"\b(?:not|never|no|without)\b[^,;.!?\n]*\b(?:production|prototype|pilot|staging)\b",
        "",
        text,
        flags=re.I,
    )
    positive = re.sub(
        r"[^,;.!?\n]*\b(?:planned|proposed|will|would|intend)\b[^,;.!?\n]*",
        "",
        positive,
        flags=re.I,
    )
    positive = re.sub(r"\bunless\b[^,;.!?\n]*", "", positive, flags=re.I)
    low = re.search(r"\b(?:prototype|POC|proof.of.concept)\b", positive, re.I)
    staging = re.search(r"\bstaging\b|\bpre[- ]production\b", positive, re.I)
    production_text = re.sub(
        r"\b(?:non|pre)[- ]production\b|\bproduction[- ]like\b",
        "",
        positive,
        flags=re.I,
    )
    production = re.search(
        r"\blarge.scale production\b|\bproduction at scale\b|\bproduction\b|"
        r"\blive.{0,35}(?:service|customers?|requests?|traffic)\b",
        production_text,
        re.I,
    )
    pilot = re.search(r"\bpilot\b", positive, re.I)
    if production and (low or staging or pilot):
        return None
    if production:
        return (
            "large_scale"
            if re.search(r"large.scale|at scale", production[0], re.I)
            else "production",
            production[0],
        )
    if pilot:
        return ("pilot", pilot[0]) if not (low or staging) else None
    if low:
        return "prototype", low[0]
    if staging:
        return "staging", staging[0]
    return None
