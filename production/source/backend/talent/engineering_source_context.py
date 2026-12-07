"""Bounded source context. Never search another project for positive evidence."""

import re
from copy import deepcopy

PERSONAL_WORK = re.compile(
    r"\bI (?:personally )?(?:implemented|built|designed|chose|defined|specified|created|"
    r"introduced|added|profiled|tuned|optimized|optimised|ran|measured|conducted|traced|"
    r"identified|diagnosed|debugged|replaced|restored|recovered|resolved|fixed|deployed|"
    r"operated|wrote|configured|integrated|reduced|investigated|used|tested|validated)\b|"
    r"\bI [^.!?\n;]{0,80}\band (?:implemented|built|designed|profiled|introduced|added)\b",
    re.I,
)


def paragraph_for_quote(quote, source):
    """Unique occurrence only; repeated evidence requires explicit project attribution."""
    start = source.find(quote)
    if start < 0 or source.find(quote, start + 1) >= 0:
        return quote
    left = source.rfind("\n\n", 0, start) + 2
    if left == 1:
        left = 0
    right = source.find("\n\n", start + len(quote))
    paragraph = source[left : right if right >= 0 else len(source)]
    return paragraph if len(paragraph) <= 2000 else quote


def prepare_evidence_windows(payload, source):
    """Resolve one adjacent antecedent only when the quote explicitly refers back.

    Keep the model's original quote in diagnostics and proposal; the accepted quote
    becomes a contiguous original-source span. Never repair a non-exact quotation.
    """
    result, review = deepcopy(payload), []
    for row in result.get("findings", []):
        quote = row.get("quote", "")
        if not quote or quote not in source or source.count(quote) != 1:
            continue
        if not re.match(
            r"(?:Under the same|Under identical|As a result|This change|These changes)\b",
            quote,
            re.I,
        ):
            continue
        paragraph = paragraph_for_quote(quote, source)
        if paragraph == quote:
            continue
        start = paragraph.find(quote)
        prefix = paragraph[:start].rstrip()
        # Only the immediately preceding sentence, with explicit individual work.
        sentences = list(re.finditer(r"[^.!?\n]+[.!?]?", prefix))
        if not sentences:
            continue
        previous = sentences[-1].group().strip()
        if not PERSONAL_WORK.search(previous) or re.search(
            r"\b(?:did not|never|another project|different project)\b", previous, re.I
        ):
            continue
        # Derive the exact span from source, preserving whitespace and punctuation.
        begin = source.rfind(previous, 0, source.find(quote))
        if begin < 0:
            continue
        expanded = source[begin : source.find(quote) + len(quote)]
        if len(expanded) > 1000 or "\n\n" in expanded:
            continue
        row["quote"] = expanded
        review.append(
            {
                "reason": "bounded_adjacent_source_context",
                "original_quote": quote,
                "context_quote": expanded,
                "finding": deepcopy(row),
            }
        )
    return result, review


def ownership_conflict(row, source):
    """Flag explicit incompatible ownership in the same bounded project paragraph.

    No assertion is marked false or disputed automatically. Conflicts are withheld
    for reconciliation, including possible chronology changes not established here.
    """
    if row.get("signal_key") not in {
        "universal-ownership-depth",
        "backend-backend-system-ownership",
    }:
        return False
    quote = row.get("quote", "")
    claim = re.search(
        r"\bI (?:own|owned) (?:the )?((?:(?:whole|entire|complete) )?"
        r"[\w-]*(?: [\w-]+){0,3} (?:backend|service|system)|(?:backend|service|system))\b",
        quote,
        re.I,
    )
    if not claim:
        return False
    target = re.sub(r"\b(?:whole|entire|complete)\s+", "", claim[1], flags=re.I).strip()
    context = paragraph_for_quote(quote, source)
    # A named system can be reconciled across paragraphs without borrowing positive
    # evidence. Generic "backend" claims remain local to avoid unrelated projects.
    if len(target.split()) > 1 and len(source) <= 50000:
        context = source
    denial = re.search(
        r"\bI (?:did not|do not|never) (?:own|owned) (?:the )?"
        r"(?:(?:whole|entire|complete) )?" + re.escape(target) + r"\b",
        context,
        re.I,
    )
    stem = re.sub(r"\s+(?:backend|service|system)$", "", target, flags=re.I)
    other_owner = re.search(
        re.escape(stem) + r"(?: backend| service| system| architecture)[^.!?\n]{0,160}"
        r"(?:belonged to|remained with|was owned by|were owned by) "
        r"(?:another|the platform|a separate) team",
        context,
        re.I,
    )
    return bool(denial or other_owner)


PROJECT_HEADING = re.compile(r"(?im)^[ \t]*Project\s*[:—-]\s*[^\n]+")
EMPLOYER_HEADING = re.compile(r"(?im)^[ \t]*(?:Employer|Company)\s*:\s*[^\n]+")


def supported_project_context(row, source):
    """Require an exact, unique project header belonging to this achievement's region.

    A valid quote in another project is not provenance. Repeated achievement text,
    generic headings across split sections and uncertain relationships stay unknown.
    """
    name, context, quote = (row.get(k, "") for k in ("project_name", "project_quote", "quote"))
    if not name and not context:
        return True
    if not all(isinstance(v, str) and v.strip() for v in (name, context, quote)):
        return False
    if (
        len(name) > 240
        or len(context) > 4000
        or name not in context
        or source.count(context) != 1
        or source.count(quote) != 1
    ):
        return False
    start, header_start = source.index(quote), source.index(context)
    header_end = header_start + len(context)
    headings = list(PROJECT_HEADING.finditer(source, 0, start + 1))
    if headings:
        current = headings[-1]
        if (
            name not in current.group().strip()
            or current.group().strip() not in context
            or header_start > current.start()
            or header_end > start
        ):
            return False
        if any(
            not re.match(r"(?i)^(?:Project\s*[:—-]|Employer\s*:|Company\s*:)", line.strip())
            for line in context.splitlines()
            if line.strip()
        ):
            return False
        # An intervening employer starts a different region unless included in the header.
        return not EMPLOYER_HEADING.search(source, header_end, start)
    # Preserve the established plain-name header format, but only immediately adjacent.
    return (
        header_end <= start
        and not source[header_end:start].strip()
        and len(context.splitlines()) == 1
        and not re.search(r"\b(?:I|we)\b", context, re.I)
    )


def supported_employment_context(company, quote):
    """Client/vendor mentions cannot supply an employment relationship."""
    return bool(
        company
        and not re.search(r"\b(?:client|customer|vendor|partner)\b", quote, re.I)
        and re.search(
            r"(?:\bat\s+|(?:Employer|Company)\s*:\s*)" + re.escape(company) + r"(?!\w)", quote, re.I
        )
    )
