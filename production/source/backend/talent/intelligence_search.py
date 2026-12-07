"""Explicit, editable evidence search; unknown requirements never silently pass."""

import re
from datetime import date
from decimal import Decimal

from rest_framework import serializers

from .intelligence_filters import ExtraConditions, evaluate_extra
from .models import EngineeringSignal
from .prompt_conditions import AnyRequirement, Condition, Preference, apply_conditions


class Conditions(ExtraConditions):
    required_any = AnyRequirement(many=True, default=list, max_length=20)
    preferences = Preference(many=True, default=list, max_length=20)
    excluded = Condition(many=True, default=list, max_length=20)
    problem_query = serializers.CharField(max_length=4000, allow_blank=True, default="")
    domain = serializers.ChoiceField(
        choices=["", "backend", "frontend", "mobile", "ai_ml", "data_science", "devops_sre"],
        default="",
    )
    min_experience = serializers.DecimalField(
        max_digits=4, decimal_places=1, min_value=0, allow_null=True, default=None
    )
    max_experience = serializers.DecimalField(
        max_digits=4, decimal_places=1, min_value=0, allow_null=True, default=None
    )
    location = serializers.CharField(required=False, allow_blank=True, default="")
    signals = serializers.ListField(child=serializers.SlugField(), default=list, max_length=30)
    min_events_per_day = serializers.DecimalField(
        max_digits=24, decimal_places=6, min_value=0, allow_null=True, default=None
    )
    recent_months = serializers.IntegerField(
        min_value=1, max_value=120, allow_null=True, default=None
    )
    preferred = serializers.CharField(allow_blank=True, default="")
    alternative = serializers.CharField(allow_blank=True, default="")

    def validate(self, attrs):
        if (
            attrs["min_experience"] is not None
            and attrs["max_experience"] is not None
            and attrs["min_experience"] > attrs["max_experience"]
        ):
            raise serializers.ValidationError("Minimum experience must not exceed maximum.")
        if set(attrs["signals"]) - set(EngineeringSignal.objects.values_list("key", flat=True)):
            raise serializers.ValidationError("Unknown engineering signal.")
        return super().validate(attrs)


def interpret(query):
    text = query.lower()
    criteria = {
        "domain": "",
        "min_experience": None,
        "max_experience": None,
        "location": "",
        "signals": [],
        "min_events_per_day": None,
        "recent_months": None,
        "preferred": "",
        "alternative": "",
    }
    for domain, pattern in [
        ("backend", r"backend"),
        ("frontend", r"frontend"),
        ("mobile", r"mobile|android|ios"),
        ("ai_ml", r"\bai\b|machine learning"),
        ("data_science", r"data scien"),
        ("devops_sre", r"devops|sre"),
    ]:
        if re.search(pattern, text):
            criteria["domain"] = domain
            break
    years = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)\s*(?:years?|yrs?)", text)
    if years:
        criteria["min_experience"], criteria["max_experience"] = years.groups()
    for term, key in [
        ("distributed systems", "backend-distributed-systems"),
        ("from scratch", "universal-0-to-1-builder"),
        ("0→1", "universal-0-to-1-builder"),
        ("architecture decisions", "universal-architecture-decisions"),
        ("kafka", "backend-event-driven-architecture"),
    ]:
        if term in text and key not in criteria["signals"]:
            criteria["signals"].append(key)
    for signal in EngineeringSignal.objects.all():
        if signal.label.lower() in text and signal.key not in criteria["signals"]:
            criteria["signals"].append(signal.key)
    scale = re.search(
        r"(\d+(?:\.\d+)?)\s*(million|m|k|thousand)?\s*events?\s*(?:/|per\s*)day", text
    )
    if scale:
        criteria["min_events_per_day"] = str(
            Decimal(scale[1])
            * {"m": 1000000, "million": 1000000, "k": 1000, "thousand": 1000, None: 1}[scale[2]]
        )
    if "recent" in text:
        criteria["recent_months"] = 24
    preferred = re.search(r"\b(java|go|python|typescript|react)\s+preferred", text)
    alternative = re.search(r"\b(java|go|python|typescript|react)\s+acceptable", text)
    criteria["preferred"] = preferred[1] if preferred else ""
    criteria["alternative"] = alternative[1] if alternative else ""
    years_single = re.search(
        r"(?:at least |minimum |over |)(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\b", text
    )
    if years_single and not years and not re.match(r"\s+using\b", text[years_single.end() :]):
        criteria["min_experience"] = years_single[1]
    notice = re.search(r"(\d+)\s*(?:days?|day)\s*(?:notice|availability)", text)
    if not notice:
        notice = re.search(r"notice(?: period)?(?: of| within|:)?\s+(\d+)\s*days?", text)
    if notice:
        criteria["notice_period_days"] = int(notice[1])
    if "immediate joiner" in text:
        criteria["notice_period_days"] = 0
    salary = re.search(
        r"(?:under|below|up to|max(?:imum)?)\s*(?:₹|rs\.?\s*)?(\d+(?:\.\d+)?)\s*lpa", text
    )
    if salary:
        criteria["max_salary_lpa"] = salary[1]
    for city in ["bengaluru", "bangalore", "hyderabad", "pune", "mumbai", "delhi", "chennai"]:
        if re.search(r"\bin\s+" + city + r"\b", text):
            criteria["location"] = "Bengaluru" if city == "bangalore" else city.title()
    for preference, pattern in [
        ("Remote", r"\bremote\b"),
        ("Hybrid", r"\bhybrid\b"),
        ("On-site", r"\bwfo\b|on.site"),
    ]:
        if re.search(pattern, text):
            criteria["work_preference"] = preference
    if re.search(r"personally|individual contribution", text):
        criteria["personal_only"] = True
    if re.search(r"\bproduct (?:company|companies)\b", text):
        criteria["company_type"] = "product"
    elif re.search(r"\bservices (?:company|companies)\b", text):
        criteria["company_type"] = "services"
    industry = re.search(r"\bindustry:\s*([^,;.]+)", query, re.I)
    if industry:
        criteria["industry"] = industry[1].strip()[:180]
    skill_years = re.findall(
        r"(?:at least )?(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s+using\s+([\w+#.]+)", text
    )
    if skill_years:
        criteria["skill_evidence"] = [
            {"name": name, "min_years": years, "recent_months": None, "stack_role": ""}
            for years, name in skill_years
        ]
    stage = re.search(r"joined at (idea|mvp|pre-pmf|growth|mature)\b", text)
    if stage:
        criteria["signal_conditions"] = [
            {
                "signal": "universal-stage-of-build",
                "detail": "joined_stage",
                "value": stage[1],
                "operator": "exact",
            }
        ]
    criteria["problem_query"] = query
    return criteria


def evaluate(candidate, criteria, today=None, recruiter=None):
    today = today or date.today()
    assertions = getattr(candidate, "search_assertions", None)
    if assertions is None:
        assertions = list(
            candidate.engineering_assertions.select_related(
                "signal", "project__employment", "extraction_job"
            ).prefetch_related(
                "evidence__source", "measurements"
            )
        )
    from .assertion_eligibility import historical_withholding_reason

    assertions = [a for a in assertions if not historical_withholding_reason(a)]
    # Preserve the complete eligible cache for later searches on the same instance.
    candidate.search_assertions = assertions
    # An explicit project scope applies to all engineering conditions and ranking.
    # Unknown links remain unknown; other projects must never lend numeric/ownership credit.
    if criteria.get("project"):
        project = criteria["project"].casefold()
        assertions = [a for a in assertions if a.project and project in a.project.name.casefold()]
    extra = evaluate_extra(candidate, criteria, assertions, recruiter=recruiter)
    if extra is None:
        return None
    mandatory_missing = apply_conditions(candidate, assertions, criteria)
    if mandatory_missing is None:
        return None
    missing, reasons = extra
    missing.extend(mandatory_missing)
    if candidate.known_total_experience is None and (
        criteria["min_experience"] is not None or criteria["max_experience"] is not None
    ):
        missing.append("Total experience: Not Established")
    matched = []
    if criteria["location"]:
        if not candidate.location:
            missing.append("Location unknown")
        elif candidate.location.casefold() != criteria["location"].casefold():
            return None
    if criteria["domain"] and not any(
        a.signal.domain == criteria["domain"] and a.status not in {"not_established", "disputed"}
        for a in assertions
    ):
        missing.append("Requested domain: Not Established")
    for key in criteria["signals"]:
        found = [a for a in assertions if a.signal.key == key]
        matched.extend(found)
        if not any(a.status not in {"not_established", "disputed"} for a in found):
            missing.append(EngineeringSignal.objects.get(key=key).label + ": Not Established")
    if not criteria["signals"]:
        matched = [
            a
            for a in assertions
            if not criteria["domain"] or a.signal.domain in {"universal", criteria["domain"]}
        ]
    condition_keys = {c["signal"] for c in criteria.get("signal_conditions", [])} | {
        c["signal"] for c in criteria.get("numeric_filters", []) if c.get("signal")
    }
    matched.extend(a for a in assertions if a.signal.key in condition_keys and a not in matched)
    if any(a.status in {"unverified", "not_established"} for a in matched):
        missing.append("Relevant candidate claims require assessment")
    if criteria["min_events_per_day"] is not None:
        from .evidence_measurements import grounded_measurement

        measurements = [
            (a, m)
            for a in assertions
            for m in a.measurements.all()
            if m.unit == "events"
            and m.period == "day"
            and a.status not in {"disputed", "not_established"}
            and grounded_measurement(a, m)
        ]
        if not measurements:
            missing.append("Events/day threshold requires verification")
        elif not any(m.value >= criteria["min_events_per_day"] for a, m in measurements):
            return None
        else:
            for a, m in measurements:
                if m.value >= criteria["min_events_per_day"]:
                    reasons.append(
                        f"{m.value.normalize():f} events/day — {a.status}; "
                        f"attribution: {a.attribution}"
                    )
                    if a.attribution != "individual" or a.status == "unverified":
                        missing.append("Scale attribution or claim requires verification")
                    if a not in matched:
                        matched.append(a)
    if criteria["recent_months"]:
        from .evidence_dates import is_recent

        relevant = [a for a in matched if a.status not in {"disputed", "not_established"}]
        dates = [is_recent(a, criteria["recent_months"], today) for a in relevant]
        if not any(value is True for value in dates):
            if dates and all(value is False for value in dates):
                return None
            missing.append("Recent relevant work not established")
    for technology in [criteria["preferred"], criteria["alternative"]]:
        if technology:
            found = [
                a
                for a in assertions
                if re.search(r"\b" + re.escape(technology) + r"\b", a.finding, re.I)
            ]
            reasons.append(
                f"{technology}: "
                + ("mentioned in evidence findings" if found else "Not Established")
            )
    disputed = any(a.status == "disputed" for a in matched)
    if disputed:
        missing.append("Conflicting evidence needs review")
    strength = {
        "verified": 4,
        "recruiter_assessed": 3,
        "supported": 2,
        "unverified": 1,
        "disputed": 0,
        "not_established": 0,
    }
    from .candidate_intelligence import skill_claim_data

    return {
        "skill_claims": skill_claim_data(candidate) if criteria.get("skill_evidence") else [],
        "candidate": {
            "id": candidate.pk,
            "name": candidate.full_name,
            "headline": candidate.headline,
            "current_company": candidate.current_company,
            "notice_period_days": candidate.notice_period_days,
            "expected_salary_lpa": candidate.expected_salary_lpa,
            "skills": candidate.skills,
            "experience": (
                str(candidate.known_total_experience)
                if candidate.known_total_experience is not None
                else None
            ),
            "location": candidate.location,
        },
        "reasons": reasons,
        "missing": missing,
        "assertions": matched,
        "review_required": bool(missing),
        "ranking": {
            "version": "evidence-v1",
            "relevant_findings": len(matched),
            "evidence_strength": sum(strength[a.status] for a in matched),
            "individual_contributions": sum(a.attribution == "individual" for a in matched),
        },
    }
