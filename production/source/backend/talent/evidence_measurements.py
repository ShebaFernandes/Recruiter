"""Shared numeric grounding: recorded values cannot outrun their original evidence."""
from .engineering_details import measurements


def grounded_measurement(assertion, measurement):
    if not measurement.original_text or not any(
        measurement.original_text in excerpt.quote
        and excerpt.quote in excerpt.source.original_text
        for excerpt in assertion.evidence.all()
    ):
        return False
    return any(
        row['value'] == measurement.value and row['unit'] == measurement.unit
        and row['period'] == measurement.period
        for row in measurements(measurement.original_text)
    )
