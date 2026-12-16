"""Keep obvious cross-section extraction artifacts out of candidate columns.

This boundary runs after every parser/provider/cache path, before profile merge.
Rejected proposals remain private on the resume for review. It never invents a
replacement or modifies candidate-entered application answers.
"""
import re

URL = re.compile(
    r'(?:https?://|www\.|(?<!\w)//(?:github|linkedin)|'
    r'(?:github|linkedin)\.com/)\S*', re.I,
)
EMAIL = re.compile(r'\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b')
ACADEMIC = re.compile(
    r'\b(?:bachelor|master|degree|diploma|university|college|institute|polytechnic|'
    r'school|academy|CGPA|GPA|B\.?Tech|M\.?Tech|B\.?E\.?|B\.?Sc|M\.?Sc|'
    r'MBA|MCA|BCA|Ph\.?D|IIT|IIIT|NIT|BITS|IIM)\b', re.I,
)
ACTION = re.compile(
    r'\b(?:developed|designed|integrated|implemented|collaborated|led|built|delivered|'
    r'maintained|optimized|optimised|launched|owned|worked|assisted|redesigned)\b', re.I,
)
MODE = re.compile(
    r'^(?:remote|contract|hybrid|on[- ]?site|work from (?:home|office)|full[- ]?time|'
    r'part[- ]?time)(?:\s*[/|,–-]\s*(?:remote|contract|hybrid|on[- ]?site|'
    r'full[- ]?time|part[- ]?time))*$', re.I,
)
DEPARTMENT = re.compile(
    r'^(?:(?:frontend|backend|mobile|full[- ]?stack|software|platform|data)'
    r'(?:\s*(?:&|/|and)\s*)?\s*)+engineering$', re.I,
)


def _clean_values(values, *, education):
    if not isinstance(values, list):
        return [], [values]
    accepted, rejected = [], []
    skip_continuation = False
    for original in values:
        if not isinstance(original, str):
            rejected.append(original)
            continue
        value = EMAIL.sub('', URL.sub('', original)).strip()
        if not value or re.fullmatch(r'(?i)(?:https?:?|linkedin:?|github:?)', value):
            rejected.append(original)
            continue
        if education:
            action = next((match for match in ACTION.finditer(value)
                if not (match[0].casefold() == 'integrated' and ACADEMIC.search(value))
                and not (match[0].casefold() == 'built'
                         and re.match(r'(?i)built\s+environment', value[match.start():]))), None)
            academic = ACADEMIC.search(value)
            if action:
                if academic and academic.start() < action.start():
                    value = value[:action.start()].strip(' |·,;')
                else:
                    # A mixed work/education sentence is ambiguous, not a degree.
                    rejected.append(original)
                    skip_continuation = True
                    continue
                skip_continuation = True
            elif academic:
                skip_continuation = False
            elif skip_continuation:
                rejected.append(original)
                continue
            if re.search(r'(?i)r[ée]sum[ée].*\d\s*$', value):
                rejected.append(original)
                continue
        elif ACTION.match(value) or len(value) > 120:
            rejected.append(original)
            continue
        if value != original:
            rejected.append(original)
        if value and value not in accepted:
            accepted.append(value)
    return accepted, rejected


def validate_resume_columns(extracted):
    """Mutate parser proposals only; preserve raw evidence and annotate rejections."""
    rejected = {}
    for field in ('education', 'skills'):
        if field not in extracted:
            continue
        cleaned, removed = _clean_values(extracted[field], education=field == 'education')
        extracted[field] = cleaned
        if removed:
            rejected[field] = removed
    for field in ('current_company', 'headline'):
        value = extracted.get(field)
        if not value:
            continue
        invalid = not isinstance(value, str) or bool(URL.search(value) or EMAIL.search(value))
        if not invalid and field == 'current_company':
            invalid = bool(MODE.fullmatch(value.strip()) or DEPARTMENT.fullmatch(value.strip())
                           or ACTION.match(value.strip()))
        if invalid:
            rejected[field] = value
            extracted[field] = ''
    if rejected:
        quality = extracted.setdefault('_field_quality', {})
        quality['version'] = 1
        quality.setdefault('rejected', {}).update(rejected)
        quality['review_required'] = True
