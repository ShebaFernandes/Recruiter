"""Conservative local-output veto, not a competence classifier.

Check original source context so trimming 'did not' off a quote cannot turn a denial
into a positive assertion. Ambiguous cases require review and establish no capability.
"""

import re
from copy import deepcopy

from .engineering_source_context import PERSONAL_WORK, ownership_conflict

DENIAL = re.compile(
    r"\b(?:did\s+not|didn't|do\s+not|don't|have\s+not|haven't|had\s+not|hadn't|"
    r"was\s+not|wasn't|were\s+not|weren't|never|not)\s+"
    r"(?:(?:personally|directly|actually|individually|ever)\s+){0,3}"
    r"(?:build|built|own|owned|design|designed|implement|implemented|operate|operated|"
    r"lead|led|manage|managed|deploy|deployed|train|trained|fine-tune|fine-tuned|"
    r"responsible|involved|contribute|contributed)\b|"
    r"\bno\s+(?:personal\s+|individual\s+)?(?:ownership|responsibility|involvement)\b|"
    r"\bnot\s+(?:an?|the)\s+(?:owner|architect|lead)\b|"
    r"\b(?:did\s+not|didn't)\s+have\s+(?:any\s+)?ownership\b",
    re.I,
)
LIMITED = re.compile(
    r"\b(?:I\s+)?only\s+(?:reviewed?\s+(?:the\s+)?documentation|observed|shadowed)\b|"
    r"\b(?:ownership|responsibility)\s+(?:was|remained)\s+with\s+(?:another|the\s+team)",
    re.I,
)
BOUNDARY = re.compile(r"[.!?\n]|\b(?:but|however|whereas)\b", re.I)
OWNERSHIP = re.compile(
    r"ownership|0-to-1|leadership|builder|^universal-architecture-decisions$", re.I
)


def guard_findings(data, source):
    result = deepcopy(data)
    accepted, review = [], []
    for row in result.get("findings", []):
        quote = row.get("quote", "")
        if not quote or quote not in source:
            # Existing source validator handles fabricated quotes.
            accepted.append(row)
            continue
        contexts = []
        for match in re.finditer(re.escape(quote), source):
            start, end = match.span()
            left = max((m.end() for m in BOUNDARY.finditer(source, 0, start)), default=0)
            right = (
                end
                if quote.rstrip().endswith((".", "!", "?", "\n"))
                else next((m.start() for m in BOUNDARY.finditer(source, end)), len(source))
            )
            contexts.append(source[left:right])
        key = row.get("signal_key", "")
        denied = False
        for context in contexts:
            for denial in DENIAL.finditer(context.replace("’", "'")):
                wording = denial.group().lower()
                if re.search(r"train|fine-tun", wording):
                    denied |= bool(re.search(r"training|fine-tun", key))
                elif re.search(r"own|responsib|lead|manage", wording):
                    denied |= bool(OWNERSHIP.search(key))
                else:
                    denied = True
        if (
            key == "universal-ownership-depth"
            and row.get("finding") == quote
            and PERSONAL_WORK.search(
                re.sub(r"\b(?:did not|do not|never)\b[^.!?\n;]*", "", quote, flags=re.I)
            )
        ):
            denied = False  # Contribution level only; the original denial remains visible.
        if denied and key == "universal-production-depth":
            from .backend_evidence_guard import maturity_evidence

            maturity = maturity_evidence(quote)
            denials = [d.group() for context in contexts for d in DENIAL.finditer(context)]
            if (
                maturity
                and maturity[0] == "prototype"
                and denials
                and all(re.search(r"deploy", d, re.I) for d in denials)
            ):
                # A prototype explicitly not deployed still establishes prototype maturity.
                denied = False
        limited = any(LIMITED.search(context) for context in contexts)
        exposure_only = any(
            re.search(r"\bI only (?:observed|shadowed|reviewed.{0,25}documentation)", context, re.I)
            for context in contexts
        ) and not re.search(
            r"\bI (?:personally )?(?:built|implemented|designed|operated|debugged|deployed)\b",
            quote,
            re.I,
        )
        if ownership_conflict(row, source):
            review.append(
                {"reason": "conflicting_ownership_requires_reconciliation", "finding": row}
            )
        elif denied or exposure_only or (limited and OWNERSHIP.search(row.get("signal_key", ""))):
            review.append({"reason": "denied_or_ambiguous_contribution", "finding": row})
        else:
            accepted.append(row)
    result["findings"] = accepted
    return result, review
