"""Conservative recovery from explicit resume sections, including split PDF lines."""

import re

from .resume_field_quality import ACADEMIC, ACTION, MODE
from .services import (
    DATE_RANGE_PATTERN,
    EDUCATION_HEADINGS,
    EXPERIENCE_HEADINGS,
    OPEN_END_RE,
    _concise_role,
    _education_rows,
    _heading_and_tail,
    _plausible_employer_line,
)

EDUCATION = EDUCATION_HEADINGS | {
    "academic qualifications",
    "educational qualifications",
    "education details",
    "educational background",
    "academic details",
    "academics",
    "education and certifications",
    "education & certifications",
    "education and awards",
    "education, certifications & training",
}
EXPERIENCE = EXPERIENCE_HEADINGS | {"experiences", "employment", "professional employment"}
STOP = {
    "achievements",
    "awards",
    "leadership and mentoring",
    "languages",
    "interests",
    "personal details",
    "references",
    "core competencies & tools",
    "speaking & recognition",
    "certifications & training",
    "technical expertise",
    "professional certifications",
}


def sections(text, wanted):
    """Never scan projects/summary for employment; stop at known section boundaries."""
    result, active = [], False
    for raw in text.splitlines():
        line = raw.strip()
        label = line.rstrip(":").strip().casefold()
        known, tail = _heading_and_tail(line)
        # Support heading:value and repeated sections without merging unrelated sections.
        prefix, sep, remainder = line.partition(":")
        key = prefix.strip().casefold() if sep else label
        if key in EDUCATION | EXPERIENCE | STOP or known:
            heading = key if key in EDUCATION | EXPERIENCE | STOP else known
            active = heading in wanted
            if active:
                value = remainder.strip() if sep else tail
                if value:
                    result.append(value)
            else:
                result.append("")  # prevents adjacent employment windows crossing sections
            continue
        if active and line:
            result.append(line)
    return result


def education_values(text):
    lines = sections(text, EDUCATION)
    # Reuse degree/institution pairing, but exclude unsupported prose and skills continuations.
    rows = _education_rows("", ["Education", *lines, "Skills"])
    return [row for row in rows if ACADEMIC.search(row) and not ACTION.search(row)]


def multiline_current_role(text):
    lines = sections(text, EXPERIENCE)
    found = set()
    current_dates = 0
    for index, line in enumerate(lines):
        matches = list(DATE_RANGE_PATTERN.finditer(line))
        if len(matches) != 1 or not OPEN_END_RE.fullmatch(matches[0]["end"]):
            continue
        current_dates += 1
        # A single explicit current date must sit inside a two/three-line header.
        options = set()
        for size in (2, 3):
            for start in range(max(0, index - size + 1), index + 1):
                window = lines[start : start + size]
                if len(window) != size or not all(window):
                    continue
                if sum(len(list(DATE_RANGE_PATTERN.finditer(x))) for x in window) != 1:
                    continue
                cells = []
                for value in window:
                    value = DATE_RANGE_PATTERN.sub("", value).strip(" |–—-")
                    if value:
                        cells.append(value)
                if len(cells) != 2:
                    continue
                for company, role in (cells, cells[::-1]):
                    if (
                        _plausible_employer_line(company)
                        and re.search(
                            r"(?i)\b(?:ltd|limited|inc|llc|corp|corporation|technologies|"
                            r"systems|labs|solutions|software|group|bank|consulting)\b",
                            company,
                        )
                        and not _concise_role(company)
                        and _concise_role(role) == role
                        and not MODE.fullmatch(company)
                        and not ACADEMIC.search(company)
                        and not ACTION.search(company)
                        and not re.search(r"https?://|@|\d{4}|[.!?]$", company)
                    ):
                        options.add((company, role))
        if len(options) != 1:
            return None
        found.update(options)
    # More than one current employment block requires review, even if some failed parsing.
    return next(iter(found)) if current_dates == 1 and len(found) == 1 else None
