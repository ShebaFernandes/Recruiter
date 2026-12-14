"""Validation shared by current-city fields, independent of work preferences."""
from rest_framework import serializers


def validate_current_location(value):
    value = value.strip()
    if not value or any(separator in value for separator in (",", ";", "\n", "\r")):
        raise serializers.ValidationError("Enter one current city.")
    return value
