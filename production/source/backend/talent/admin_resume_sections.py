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
    "education & credentials",
    "education & certificates",
    "education & certification",
    "education and training",
    "education & achievements",
    "certifications & education",
    "certifications and education",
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
    "declaration",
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
        line = re.sub(r"[ \t]+", " ", raw.replace("\u200b", "")).strip()
        line = re.sub(r"(?i)^education\s*\((.+)\)$", r"Education: \1", line)
        line = re.sub(
            r"(?i)^(work experience|professional experience)\s*"
            r"\(\d+(?:\.\d+)?\s*years?\):?$", r"\1", line,
        )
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


def _academic_rows(lines):
    rows = _education_rows("", ["Education", *lines, "Skills"])
    return [row for row in rows if ACADEMIC.search(row) and not ACTION.search(row)]


def education_values(text):
    # When a heading shares a line with another column, parse the columns
    # independently so a nearby job description cannot become a degree.
    views = [[], []]
    split_heading = False
    for raw in text.splitlines():
        cells = re.split(r" {8,}|\t+", raw.strip())
        if len(cells) == 2:
            for index, cell in enumerate(cells):
                views[index].append(cell)
                key = re.sub(r"\s+", " ", cell).strip().casefold().rstrip(":")
                split_heading |= key in EDUCATION
        else:
            views[0].append(raw)
            views[1].append("")
    if split_heading:
        rows = []
        for view in views:
            rows.extend(_academic_rows(sections("\n".join(view), EDUCATION)))
        return list(dict.fromkeys(rows))[:8]
    return _academic_rows(sections(text, EDUCATION))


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


def layout_current_role(text):
    """Recover an explicit two-column employer/location then title/date header."""
    # Preserve column gaps until after separating cells. Bullet-attached body prose is
    # discarded, not used as employer/title evidence.
    normalized = []
    for raw in text.splitlines():
        line = raw.strip()
        cells = re.split(r" {8,}|\t+", line)
        if len(cells) == 2:
            left, right = cells
            left = left.lstrip("•◦- ").strip()
            right = right.split("◦", 1)[0].strip()
            normalized.append((left, right))
        else:
            normalized.append((line, ""))
    # Section membership is checked independently with the same heading boundaries.
    active_lines = sections(text, EXPERIENCE)
    candidates = set()
    dates = 0
    for index, (role, date) in enumerate(normalized):
        collapsed = re.sub(r"\s+", " ", role + " " + date).strip()
        if not any(x.startswith(collapsed) for x in active_lines if x):
            continue
        match = DATE_RANGE_PATTERN.fullmatch(re.sub(r"\s+", " ", date))
        if not match or not OPEN_END_RE.fullmatch(match['end']):
            continue
        dates += 1
        if not index:
            continue
        company, location = normalized[index - 1]
        clean_role = re.sub(r"\s+", " ", role)
        valid_role = _concise_role(clean_role) == clean_role or bool(
            re.fullmatch(r"(?i)SDE[ -]?(?:[1-4]|I{1,3}|IV)", clean_role)
        )
        if (
            valid_role and location and len(location) < 65
            and _plausible_employer_line(company)
            and not _concise_role(company)
            and not MODE.fullmatch(company) and not ACTION.search(company)
            and not ACADEMIC.search(company)
            and not re.search(r"https?://|@|\d{4}", company + location)
        ):
            candidates.add((company, clean_role))
    # Count all current date ranges in the section, including competing layouts.
    current_count = sum(
        bool(OPEN_END_RE.fullmatch(m['end']))
        for line in active_lines for m in DATE_RANGE_PATTERN.finditer(line)
    )
    return next(iter(candidates)) if dates == current_count == len(candidates) == 1 else None


def delimited_current_role(text):
    """Handle explicit role | company | location | current-date headers."""
    lines = sections(text, EXPERIENCE)
    ongoing = [(i, m) for i, line in enumerate(lines)
               for m in DATE_RANGE_PATTERN.finditer(line)
               if OPEN_END_RE.fullmatch(m['end'])]
    if len(ongoing) != 1:
        return None
    index, match = ongoing[0]
    header = lines[index][:match.start()].strip(' |–—-')
    parts = [x.strip() for x in re.split(r'\s*\|\s*|\s+[–—-]\s+', header) if x.strip()]
    found = set()

    def add(company, role):
        if (_plausible_employer_line(company) and not _concise_role(company)
                and not MODE.fullmatch(company) and not ACADEMIC.search(company)
                and not ACTION.search(company) and not re.search(r'https?://|@', company)
                and _concise_role(role) == role and not ACTION.search(role)):
            found.add((company, role))

    if len(parts) in (2, 3):
        # Optional final cell is a location; never use it as the employer.
        if len(parts) == 2 or (len(parts[2]) < 65 and not _concise_role(parts[2])):
            add(parts[0], parts[1])
            add(parts[1], parts[0])
    if len(parts) in (1, 2):
        # Company [| location] | dates, with the title on an adjacent line.
        if len(parts) == 1 or (len(parts[1]) < 65 and not _concise_role(parts[1])):
            for nearby in (index - 1, index + 1):
                if 0 <= nearby < len(lines) and lines[nearby]:
                    add(parts[0], lines[nearby])
    return next(iter(found)) if len(found) == 1 else None
