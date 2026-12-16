"""Normalize parser artifacts that PostgreSQL text/JSON cannot represent.

Original uploaded documents are untouched. Keep word boundaries for embedded NULs
and mark invalid surrogate codepoints instead of allowing a whole upload to fail.
"""

import re

INVALID = re.compile("[\x00\ud800-\udfff]")


def database_safe_extraction(value):
    if isinstance(value, str):
        return INVALID.sub(lambda match: " " if match[0] == "\x00" else "\ufffd", value)
    if isinstance(value, dict):
        return {
            database_safe_extraction(key): database_safe_extraction(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [database_safe_extraction(item) for item in value]
    return value
