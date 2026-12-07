"""Source-backed achievement attributes and numeric measurements."""

import re
from calendar import month_abbr, month_name
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError

FIELDS = [
    "problem",
    "personal_contribution",
    "ownership",
    "production_depth",
    "architecture_decision",
    "tradeoff",
    "constraint",
    "outcome",
    "demonstrated_date",
    "technologies",
    "employment_company",
    "joined_stage",
    "leadership_scope",
    "domain_context",
    "career_progression",
    "tenure_context",
]
DETAIL_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        key: {
            "type": "object",
            "additionalProperties": False,
            "properties": {"value": {"type": "string"}, "quote": {"type": "string"}},
            "required": ["value", "quote"],
        }
        for key in FIELDS
    },
    "required": FIELDS,
}


def parse_demonstrated_date(value):
    """Normalize explicit source dates while preserving their original quoted wording."""
    if re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", value):
        try:
            parsed = date.fromisoformat(value + {4: "-01-01", 7: "-01", 10: ""}[len(value)])
        except ValueError as error:
            raise ValidationError("Invalid demonstration date.") from error
        return parsed, {4: "year", 7: "month", 10: "day"}[len(value)]
    months = {name.casefold(): index for index, name in enumerate(month_name) if name}
    months.update({name.casefold(): index for index, name in enumerate(month_abbr) if name})
    months["sept"] = 9
    match = re.fullmatch(r"([A-Za-z]+)\.? (\d{4})", value)
    if match and match[1].casefold() in months:
        try:
            return date(int(match[2]), months[match[1].casefold()], 1), "month"
        except ValueError as error:
            raise ValidationError("Invalid demonstration date.") from error
    raise ValidationError("Use an explicit source date or leave the date unknown.")


def validate_details(details, text):
    if not isinstance(details, dict) or set(details) - set(FIELDS):
        raise ValidationError("Invalid achievement details.")
    for key, fact in details.items():
        if not isinstance(fact, dict) or set(fact) != {"value", "quote"}:
            raise ValidationError("Invalid achievement fact.")
        value, quote = fact["value"], fact["quote"]
        if not isinstance(value, str) or not isinstance(quote, str):
            raise ValidationError("Invalid achievement types.")
        if not value and not quote:
            continue
        if not value.strip() or len(value) > 2000 or not quote.strip() or len(quote) > 4000:
            raise ValidationError("Invalid achievement length.")
        if quote not in text or value not in quote:
            raise ValidationError("Achievement value and quote must be present in the source.")
        if key == "joined_stage" and not re.search(r"\bjoin(?:ed|ing)?\b|started at", quote, re.I):
            raise ValidationError("Joining stage requires explicit joining context.")
        if key == "demonstrated_date":
            parsed, _ = parse_demonstrated_date(value)
            if parsed > date.today():
                raise ValidationError("Future dates cannot establish demonstrated experience.")
    return details


def assertion_fields(details):
    result = {"details": details}
    contribution = details.get("personal_contribution", {}).get("value", "")
    result["personal_contribution"] = contribution
    # Individual ownership must be explicit, never inferred from a company outcome.
    result["attribution"] = (
        "individual"
        if re.search(r"\b(?:I|personally)\b", contribution)
        else "team"
        if re.search(r"\b(?:team|we)\b", contribution, re.I)
        else "unknown"
    )
    value = details.get("demonstrated_date", {}).get("value", "")
    if value:
        result["demonstrated_on"], result["date_precision"] = parse_demonstrated_date(value)
    return result


def measurements(quote):
    pattern = re.compile(
        r"(?<![\w.,+\-])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*"
        r"(million|billion|thousand|m|k)?\s*"
        r"(events?|requests?|transactions?|users?|records?|tokens?|images?|gpus?|nodes?|services?|samples?|parameters?|minutes?|hours?|usd|ms|milliseconds?|gb|tb|%)"
        r"\s*(?:(?:/|per\s*)(day|second|sec|month|hour|week|year))?(?![a-z])",
        re.I,
    )
    aliases = {
        "ms": "milliseconds",
        "millisecond": "milliseconds",
        "gb": "GB",
        "tb": "TB",
        "%": "percent",
        "usd": "USD",
    }
    for match in pattern.finditer(quote):
        raw_unit = match[3].lower()
        unit = aliases.get(raw_unit, raw_unit if raw_unit.endswith("s") else raw_unit + "s")
        factor = {
            None: 1,
            "k": 1000,
            "thousand": 1000,
            "m": 1000000,
            "million": 1000000,
            "billion": 1000000000,
        }[match[2].lower() if match[2] else None]
        yield {
            "value": Decimal(match[1].replace(",", "")) * factor,
            "unit": unit,
            "period": "second"
            if match[4] and match[4].lower() in {"sec", "second"}
            else (match[4] or "").lower(),
            "original_text": match[0],
            "context": quote,
        }
