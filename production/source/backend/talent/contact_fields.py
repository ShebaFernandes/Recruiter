"""Shared public-form validation; phone values use ten national digits."""
import re

from rest_framework import serializers


def normalize_phone(value):
    value = str(value).strip()
    if not re.fullmatch(r"[+0-9 ().-]+", value):
        raise serializers.ValidationError("Enter a valid 10-digit phone number.")
    digits = re.sub(r"\D", "", value)
    if "+" in value:
        if not value.startswith("+91") or value.count("+") != 1 or len(digits) != 12:
            raise serializers.ValidationError("Enter a valid 10-digit phone number.")
        digits = digits[2:]
    if len(digits) != 10:
        raise serializers.ValidationError("Enter a valid 10-digit phone number.")
    return digits


class PhoneField(serializers.CharField):
    def __init__(self, **kwargs):
        super().__init__(max_length=40, **kwargs)

    def to_internal_value(self, data):
        return normalize_phone(super().to_internal_value(data))


class LPAField(serializers.DecimalField):
    def __init__(self, **kwargs):
        super().__init__(max_digits=7, decimal_places=2, min_value=0, **kwargs)

    def run_validation(self, data=serializers.empty):
        value = super().run_validation(data)
        # CareerApplication keeps its existing string column, storing numeric LPA.
        text = format(value, "f")
        return text.rstrip("0").rstrip(".") if "." in text else text


def display_lpa(value):
    if value is None or value == "":
        return "—"
    text = str(value).strip()
    if re.fullmatch(r"\d+(?:\.\d+)?", text):
        text = text.rstrip("0").rstrip(".") if "." in text else text
        return f"{text} LPA"
    # Preserve historical free-text compensation without guessing its units.
    return text
