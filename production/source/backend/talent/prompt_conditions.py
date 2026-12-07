"""Explicit hiring conditions shared by interpretation, filtering and preferences."""

import re
from decimal import Decimal, InvalidOperation

from rest_framework import serializers

from .models import EngineeringSignal

FIELDS = [
    "skill",
    "signal",
    "domain",
    "location",
    "work_preference",
    "role",
    "employment_type",
    "company",
    "education",
    "min_experience",
    "max_experience",
    "experience",
    "max_salary_lpa",
    "min_salary_lpa",
    "notice_period_days",
    "ownership",
    "production_depth",
    "evidence",
]
ALIASES = {
    "golang": "go",
    "nodejs": "node.js",
    "node": "node.js",
    "js": "javascript",
    "ts": "typescript",
    "postgres": "postgresql",
    "k8s": "kubernetes",
    "dotnet": ".net",
    "reactjs": "react",
}


def canonical(value):
    text = str(value).strip().casefold()
    return ALIASES.get(text, text)


class Condition(serializers.Serializer):
    field = serializers.ChoiceField(choices=FIELDS)
    value = serializers.JSONField()

    def validate(self, data):
        field, value = data["field"], data["value"]
        if field in {
            "min_experience",
            "max_experience",
            "max_salary_lpa",
            "min_salary_lpa",
            "notice_period_days",
        }:
            try:
                if isinstance(value, bool):
                    raise ValueError
                number = Decimal(str(value))
                if not number.is_finite() or number < 0 or number > 1000000:
                    raise ValueError
            except (ValueError, InvalidOperation, TypeError) as error:
                raise serializers.ValidationError(
                    "Enter a finite, nonnegative numeric condition."
                ) from error
            if field == "notice_period_days" and number != int(number):
                raise serializers.ValidationError("Notice period must use whole days.")
            data["value"] = str(number)
        elif field == "experience":
            match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)", str(value))
            if not match or Decimal(match[1]) > Decimal(match[2]):
                raise serializers.ValidationError("Use an experience range such as 5-8.")
            data["value"] = f"{match[1]}-{match[2]}"
        else:
            if not isinstance(value, str) or not value.strip() or len(value) > 240:
                raise serializers.ValidationError("Provide a condition value of 1–240 characters.")
            data["value"] = value.strip()
            if field == "domain" and value not in {
                "backend",
                "frontend",
                "mobile",
                "ai_ml",
                "data_science",
                "devops_sre",
            }:
                raise serializers.ValidationError("Unknown engineering domain.")
            if field == "signal" and not EngineeringSignal.objects.filter(key=value).exists():
                raise serializers.ValidationError("Unknown capability.")
            if field == "work_preference" and value not in {
                "Remote",
                "Hybrid",
                "On-site",
                "Flexible",
            }:
                raise serializers.ValidationError("Choose Remote, Hybrid, On-site or Flexible.")
        return data


class AnyRequirement(serializers.Serializer):
    options = Condition(many=True, min_length=1, max_length=10)
    label = serializers.CharField(
        max_length=300, allow_blank=True, default="Acceptable alternatives"
    )


class Preference(serializers.Serializer):
    preferred = Condition(allow_null=True, default=None)
    alternatives = Condition(many=True, max_length=10, default=list)
    label = serializers.CharField(max_length=300, allow_blank=True, default="Preference")

    def validate(self, data):
        if not data["preferred"] and not data["alternatives"]:
            raise serializers.ValidationError("Provide a preference or acceptable alternative.")
        if any(
            c["field"] in {"company", "education"}
            for c in ([data["preferred"]] if data["preferred"] else []) + data["alternatives"]
        ):
            raise serializers.ValidationError(
                (
                    "Company and education can be explicit constraints, "
                    "not competence-ranking preferences."
                )
            )
        return data


def match_condition(candidate, assertions, condition):
    """True = recorded match; False = established mismatch; None = unknown."""
    field, value = condition["field"], condition["value"]
    if field == "skill":
        wanted = canonical(value)
        if any(canonical(skill) == wanted for skill in candidate.skills):
            return True
        terms = {wanted} | {key for key, normalized in ALIASES.items() if normalized == wanted}
        for assertion in assertions:
            if assertion.status in {"disputed", "not_established"}:
                continue
            for excerpt in assertion.evidence.all():
                if excerpt.quote not in excerpt.source.original_text:
                    continue
                if any(
                    re.search(
                        r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", excerpt.quote, re.I
                    )
                    for term in terms
                ):
                    return True
        return None
    if field in {"signal", "domain"}:
        return (
            True
            if any(
                a.status not in {"disputed", "not_established"}
                and (a.signal.key == value if field == "signal" else a.signal.domain == value)
                for a in assertions
            )
            else None
        )
    if field in {"ownership", "production_depth"}:
        return (
            True
            if any(
                value.casefold() in a.details.get(field, {}).get("value", "").casefold()
                for a in assertions
                if a.status not in {"disputed", "not_established"}
            )
            else None
        )
    if field == "evidence":
        return (
            True
            if any(
                value.casefold() in e.quote.casefold() and e.quote in e.source.original_text
                for a in assertions
                if a.status not in {"disputed", "not_established"}
                for e in a.evidence.all()
            )
            else None
        )
    numbers = {
        "min_experience": candidate.known_total_experience,
        "max_experience": candidate.known_total_experience,
        "experience": candidate.known_total_experience,
        "max_salary_lpa": candidate.expected_salary_lpa,
        "min_salary_lpa": candidate.expected_salary_lpa,
        "notice_period_days": candidate.notice_period_days,
    }
    if field in numbers:
        actual = numbers[field]
        if actual is None:
            return None
        if field == "experience":
            low, high = map(Decimal, value.split("-"))
            return low <= actual <= high
        return actual >= Decimal(value) if field.startswith("min_") else actual <= Decimal(value)
    actual = {
        "role": candidate.headline,
        "location": candidate.location,
        "company": candidate.current_company,
        "education": " | ".join(candidate.education),
        "employment_type": candidate.employment_type,
        "work_preference": " | ".join(candidate.work_preferences),
    }[field]
    return value.casefold() in actual.casefold() if actual else None


def apply_conditions(candidate, assertions, criteria):
    missing = []
    for group in criteria.get("required_any", []):
        matches = [match_condition(candidate, assertions, c) for c in group["options"]]
        if True in matches:
            continue
        if None in matches:
            missing.append(group["label"] + ": mandatory alternative requires verification")
        else:
            return None
    for condition in criteria.get("excluded", []):
        match = match_condition(candidate, assertions, condition)
        if match is True:
            return None
        if match is None:
            missing.append(
                f"Excluded {condition['field']} condition requires verification: "
                f"{condition['value']}"
            )
    return missing


def preference_ranking(candidate, assertions, criteria):
    groups = list(criteria.get("preferences", []))
    preferred = criteria.get("preferred", "").strip()
    alternative = criteria.get("alternative", "").strip()
    if (preferred or alternative) and not any(
        g["preferred"]
        and g["preferred"]["field"] == "skill"
        and canonical(g["preferred"]["value"]) == canonical(preferred)
        for g in groups
    ):
        groups.append(
            {
                "preferred": {"field": "skill", "value": preferred} if preferred else None,
                "alternatives": [
                    {"field": "skill", "value": value.strip()}
                    for value in alternative.split(",")
                    if value.strip()
                ],
                "label": "Technology preference",
            }
        )
    seen = set()
    explanations = []
    credits = []
    for group in groups:
        key = (str(group["preferred"]), tuple(sorted(str(c) for c in group["alternatives"])))
        if key in seen:
            continue
        seen.add(key)
        main = group["preferred"]
        if main and match_condition(candidate, assertions, main) is True:
            credits.append(1)
            explanations.append(
                {
                    "label": group["label"],
                    "result": "preferred",
                    "condition": main,
                    "explanation": f"Preferred {main['field']} recorded: {main['value']}",
                }
            )
        else:
            accepted = next(
                (
                    c
                    for c in group["alternatives"]
                    if match_condition(candidate, assertions, c) is True
                ),
                None,
            )
            credits.append(0.5 if accepted and main else 1 if accepted else 0)
            explanations.append(
                {
                    "label": group["label"],
                    "result": "acceptable" if accepted else "not_established",
                    "condition": accepted,
                    "explanation": f"Acceptable {accepted['field']} recorded: {accepted['value']}"
                    if accepted
                    else (
                        "Preference not established; this does not exclude the candidate "
                        "or establish lack of ability."
                    ),
                }
            )
    return {
        "bonus": round(0.25 * sum(credits) / len(credits), 6) if credits else 0,
        "groups": explanations,
        "explanation": (
            "Preferences provide a capped ordering adjustment after mandatory filters. "
            "They never change verification status."
        ),
    }
