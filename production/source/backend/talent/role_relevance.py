"""Explicit role and adjacent-capability explanations; no prestige or inferred competence."""

# Mechanism-level overlap is a review aid, never satisfaction of a required capability.
ADJACENT = {
    "backend-event-driven-architecture": {"devops_sre-observability"},
    "backend-reliability-resilience": {"devops_sre-production-reliability"},
    "devops_sre-production-reliability": {"backend-reliability-resilience"},
    "frontend-state-management": {"mobile-mobile-architecture"},
    "mobile-mobile-architecture": {"frontend-state-management"},
    "ai_ml-evaluation-ownership": {"data_science-model-evaluation"},
    "data_science-model-evaluation": {"ai_ml-evaluation-ownership"},
}


def explain_role(row, criteria):
    from .engineering_context import CONTEXTUAL_SIGNALS

    assertions = [
        a
        for a in row["assertions"]
        if a.status not in {"disputed", "not_established"}
        and any(e.quote and e.quote in e.source.original_text for e in a.evidence.all())
    ]
    requested = (
        set(criteria.get("signals", []))
        | {c["signal"] for c in criteria.get("signal_conditions", [])}
    ) - CONTEXTUAL_SIGNALS
    direct = [a for a in assertions if a.signal.key in requested]
    adjacent_keys = set().union(*(ADJACENT.get(key, set()) for key in requested))
    candidate = row.get("_candidate_object")
    adjacent = []
    if candidate and adjacent_keys:
        available = getattr(candidate, "search_assertions", None)
        if available is None:
            available = (
                candidate.engineering_assertions.select_related("signal")
                .prefetch_related("evidence__source")
                .filter(signal__key__in=adjacent_keys)
            )
        adjacent = [
            a
            for a in available
            if a.signal.key in adjacent_keys
            and (not criteria.get("project") or (
                a.project and criteria["project"].casefold() in a.project.name.casefold()
            ))
            and a.status not in {"disputed", "not_established"}
            and any(e.quote and e.quote in e.source.original_text for e in a.evidence.all())
        ]
    row["supporting_assertions"] = adjacent
    semantic = [
        a for a in row.get("semantic_matches", []) if a.signal.key not in CONTEXTUAL_SIGNALS
    ]
    return {
        "role_relevance": {
            "state": "recorded" if direct or semantic else "not_established",
            "ordering_value": round(
                len({a.signal.key for a in direct}) / len(requested)
                if requested
                else row.get("ranking", {}).get("semantic_similarity", 0),
                6,
            ),
            "assertion_ids": sorted({a.pk for a in [*direct, *semantic]}),
            "explanation": "Requested capabilities and related problem evidence; inspect sources. "
            "This is evidence relevance, not a calibrated role-fit verdict.",
        },
        "technical_transferability": {
            "state": "requires_review" if adjacent else "not_established",
            "ordering_value": len({a.signal.key for a in adjacent}),
            "assertion_ids": sorted({a.pk for a in adjacent}),
            "signals": sorted({a.signal.key for a in adjacent}),
            "explanation": "Adjacent mechanisms may transfer; recruiter assessment is required. "
            "Adjacent evidence never satisfies a hard required capability.",
        },
    }
