"""Read-only acceptance of the live Admin projections for every submitted profile."""
import json
import os
from collections import Counter
from html import unescape

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django

django.setup()

from django.contrib import admin
from django.contrib.auth.models import User
from django.db import connection, transaction
from django.test import RequestFactory
from talent.admin_compact_columns import institution_summary
from talent.admin_workspace import column_resume_data
from talent.models import CandidateProfile

counts = Counter()
with transaction.atomic():
    with connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    owner = User.objects.filter(is_superuser=True, is_active=True).first()
    assert owner is not None
    request = RequestFactory().get("/admin/talent/candidateprofile/")
    request.user = owner
    candidate_admin = admin.site._registry[CandidateProfile]
    assert all(name in candidate_admin.get_list_display(request) for name in (
        "company_display", "designation_display", "skills_display", "education_display",
    ))
    queryset = candidate_admin.get_queryset(request).filter(profile_status="submitted")
    for profile in queryset.iterator(chunk_size=25):
        counts["submitted_checked"] += 1
        data = column_resume_data(profile)
        education = candidate_admin.education_display(profile)
        expected_institution = institution_summary(
            candidate_admin.resume_value(profile, "education") or [], data,
        )
        if expected_institution:
            assert expected_institution in unescape(str(education).split("<template", 1)[0])
        else:
            assert not education or (
                '<div class="sheet-institution-summary" title=""></div>'
                in str(education).split("<template", 1)[0]
            )
        if expected_institution:
            counts["education_visible"] += 1
        skills = str(candidate_admin.skills_display(profile))
        skill_count = skills.split("<template", 1)[0].count('class="sheet-skill"')
        assert skill_count <= 5
        counts["skills_visible"] += skill_count > 0
        counts["skills_five"] += skill_count == 5
        counts["company_visible"] += bool(candidate_admin.company_display(profile))
        counts["designation_visible"] += bool(candidate_admin.designation_display(profile))
    assert counts["submitted_checked"] >= 2628

print(json.dumps({"counts": counts, "database_writes": 0, "all_submitted_rows_checked": True}))
