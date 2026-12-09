"""Conservative, reversible cleanup of resume-derived candidate columns.

Run with Django initialized. Default is a read-only dry run. --apply writes only
values still equal to their saved extraction baseline, never candidate edits.
Original values are journalled on the source resume in the same transaction.
No resume is sent to an external provider and no application answers are inferred.
"""
import re

VERSION = 'candidate-columns-20261209-v1'
URL = re.compile(r'(?:https?://|www\.|(?<!\w)//(?:github|linkedin)|(?:github|linkedin)\.com/)\S*', re.I)
ACADEMIC = re.compile(r'\b(?:bachelor|master|degree|diploma|university|college|institute|polytechnic|school|academy|CGPA|GPA|B\.?Tech|M\.?Tech|B\.?E\.?|B\.?Sc|M\.?Sc|MBA|MCA|BCA|Ph\.?D)\b', re.I)
ACTION = re.compile(r'\b(?:Developed|Designed|Integrated|Implemented|Collaborated|Led|Built|Delivered|Maintained|Optimized|Optimised|Launched|Owned|Worked|Assisted)\b')
BAD_COMPANY = {'remote / contract', 'remote', 'on-site', 'onsite', 'hybrid', 'frontend & mobile engineering'}


def clean_list(values, education=False):
    if not isinstance(values, list) or any(not isinstance(v, str) for v in values):
        return values
    result = []
    for value in values:
        # URL-only fragments are contact/project evidence, not a skill or degree.
        cleaned = URL.sub('', value).strip() if URL.search(value) else value
        if not cleaned or re.fullmatch(r'(?i)(?:https?:?|linkedin:?|github:?)', cleaned):
            continue
        if education:
            action = ACTION.search(cleaned)
            if action and not ACADEMIC.search(cleaned[:action.start()]):
                # Do not discard a degree embedded in ambiguous prose automatically.
                if not ACADEMIC.search(cleaned):
                    continue
            elif action:
                cleaned = cleaned[:action.start()].strip(' |·,;')
            if re.search(r'(?i)r[ée]sum[ée].*\d\s*$', cleaned):
                continue
        if cleaned and cleaned not in result:
            result.append(cleaned)
    return result


def proposed_changes(profile, resume, protected):
    data = resume.extracted_data or {}
    baseline = data.get('_auto_applied') or {}
    changes = {}
    for field in ('skills', 'education', 'current_company'):
        current = getattr(profile, field)
        if field in protected or field not in baseline or current != baseline[field]:
            continue
        if field == 'current_company':
            cleaned = '' if current.strip().casefold() in BAD_COMPANY else current
        else:
            cleaned = clean_list(current, education=field == 'education')
        if cleaned != current:
            changes[field] = cleaned
    return changes


def run(apply=False, reviewed=None):
    from collections import Counter
    from contextlib import nullcontext
    from copy import deepcopy
    from django.db import connection, transaction
    from django.utils import timezone
    from talent.models import CandidateProfile
    from talent.candidate_experience import resume_identity_issue

    counts = Counter()
    with (nullcontext() if apply else transaction.atomic()):
        if not apply:
            with connection.cursor() as cursor:
                cursor.execute('SET TRANSACTION READ ONLY')
        for pk in CandidateProfile.objects.order_by('pk').values_list('pk', flat=True):
            # Lock only for the final write, and read the latest state after locking.
            with transaction.atomic():
                query = CandidateProfile.objects
                if apply:
                    query = query.select_for_update()
                profile = query.get(pk=pk)
                resumes = list(profile.resumes.all())
                if not resumes:
                    continue
                resume = resumes[0]
                if apply:
                    resume = type(resume).objects.select_for_update().get(pk=resume.pk)
                if (resume.scan_status != 'clean' or resume.processing_status != 'completed'
                        or resume_identity_issue(resume, profile)):
                    counts['unsafe_or_unfinished_skipped'] += 1
                    continue
                protected = set()
                for item in resumes:
                    protected.update((item.extracted_data or {}).get('_candidate_edited_fields', []))
                changes = proposed_changes(profile, resume, protected)
                # Optional manually reviewed evidence is kept outside source control.
                for field, proposal in (reviewed or {}).get(str(pk), {}).items():
                    if field not in ('education', 'skills', 'headline', 'current_company'):
                        raise ValueError('Unsupported reviewed field')
                    baseline = (resume.extracted_data or {}).get('_auto_applied', {})
                    if (field not in protected and field in baseline
                            and getattr(profile, field) == baseline[field]
                            and getattr(profile, field) == proposal['before']
                            and all(e in resume.extracted_data.get('raw_text', '')
                                    for e in proposal['evidence'])):
                        changes[field] = proposal['after']
                counts['examined'] += 1
                if not changes:
                    continue
                counts['profiles'] += 1
                counts.update(changes.keys())
                if not apply:
                    continue
                data = deepcopy(resume.extracted_data)
                previous = {field: getattr(profile, field) for field in changes}
                data.setdefault('_column_cleanup_history', []).append({
                    'version': VERSION, 'at': timezone.now().isoformat(),
                    'before': previous, 'after': changes,
                })
                for field, value in changes.items():
                    setattr(profile, field, value)
                    # Retain raw extraction; update auto baseline for edit protection.
                    data['_auto_applied'][field] = value
                resume.extracted_data = data
                resume.save(update_fields=['extracted_data'])
                profile.save(update_fields=list(changes))
    return dict(counts)


if __name__ == '__main__':
    import os
    import sys
    import json
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    import django
    django.setup()
    print(json.dumps({'applied': '--apply' in sys.argv, 'counts': run('--apply' in sys.argv)}))
