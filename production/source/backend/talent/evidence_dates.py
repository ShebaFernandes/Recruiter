"""Conservative demonstration dates shared by search and ranking."""

from calendar import monthrange
from datetime import date


def demonstration_start(assertion, today):
    value = assertion.demonstrated_on
    precision = assertion.date_precision
    if not value or precision not in {"day", "month", "year"}:
        return None
    start = (date(value.year, 1, 1) if precision == "year" else
             date(value.year, value.month, 1) if precision == "month" else value)
    return start if start <= today else None


def months_ago(today, months):
    index = today.year * 12 + today.month - 1 - months
    year, month = index // 12, index % 12 + 1
    return date(year, month, min(today.day, monthrange(year, month)[1]))


def is_recent(assertion, months, today):
    start = demonstration_start(assertion, today)
    return None if start is None else start >= months_ago(today, months)
