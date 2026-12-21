"""Run only after the UI release, with a private reviewed plan on stdin.

All integrity checks and changes occur in one repeatable-read transaction. The
caller must capture stdout in a restricted server receipt, never a public log.
"""
import json
import os
from collections import defaultdict
from unittest.mock import patch

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django

django.setup()
from django.contrib.auth.models import User
from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection, transaction
from talent import models
from talent.candidate_audit_corrections import apply_reviewed_blanks, row_digest

plan = json.load(__import__('sys').stdin)
assert isinstance(plan, list) and len(plan) <= 31
names = ['CandidateProfile', 'Resume', 'WorkExperience', 'CareerApplication',
         'OpportunityApplication', 'OpportunityPosting', 'OpportunityPublicationEvent',
         'CandidateImportBatch', 'CandidateImportRow', 'StaffMembership', 'UserRole',
         'EnquiryNotification', 'CandidateUpdateNotification', 'User']


def fingerprints():
    result = {}
    with connection.cursor() as cursor:
        for name in names:
            model = User if name == 'User' else getattr(models, name)
            cursor.execute('SELECT id, md5(row_to_json(t)::text) FROM '
                           + connection.ops.quote_name(model._meta.db_table) + ' t ORDER BY id')
            result[name] = {str(pk): value for pk, value in cursor}
    return result


with transaction.atomic():
    with connection.cursor() as cursor:
        cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
        cursor.execute("SET LOCAL lock_timeout='5s'")
        cursor.execute("SET LOCAL statement_timeout='45s'")
    before = fingerprints()
    originals = {row['id']: row for row in models.CandidateProfile.objects.filter(
        pk__in={item['candidate_id'] for item in plan}).values()}
    with patch('django.core.mail.message.EmailMessage.send',
               side_effect=AssertionError('Emails are forbidden in this operation')):
        receipt = apply_reviewed_blanks(plan, apply=True)
    approved = defaultdict(dict)
    for item in receipt['approved']:
        approved[item['candidate_id']][item['field']] = item['proposed']
    after = fingerprints()
    for name in names:
        assert before[name].keys() == after[name].keys(), 'An existing record was added/deleted: ' + name
        for pk, digest in before[name].items():
            if name == 'CandidateProfile' and int(pk) in approved:
                continue
            assert digest == after[name][pk], 'Unapproved record changed: ' + name + '/' + pk
    for pk, updates in approved.items():
        expected = {**originals[pk], **updates}
        assert row_digest(models.CandidateProfile.objects.filter(pk=pk).values().get()) == row_digest(expected)
    output = {'result': receipt, 'integrity_before': before, 'integrity_after': after,
              'allowed_changes_only': True, 'applications_intact': True,
              'resumes_accounts_and_work_history_unchanged': True, 'emails_sent': 0}
# Output follows the commit. An absent receipt requires readback before any retry.
print(json.dumps(output, cls=DjangoJSONEncoder))
