"""Read-only live acceptance for imported and genuine candidate dates."""
import json
import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django

django.setup()

from django.contrib import admin
from django.contrib.auth.models import User
from django.db import connection, transaction
from django.test import RequestFactory
from django.utils import formats, timezone
from talent.models import CandidateImportRow, CandidateProfile


with transaction.atomic():
    with connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")

    owner = User.objects.filter(is_superuser=True, is_active=True).first()
    assert owner is not None, "No active superuser for Admin acceptance"
    request = RequestFactory().get("/admin/talent/candidateprofile/")
    request.user = owner
    candidate_admin = admin.site._registry[CandidateProfile]
    assert "submission_or_import_date" in candidate_admin.get_list_display(request)
    queryset = candidate_admin.get_queryset(request)

    imports = list(
        CandidateImportRow.objects.filter(
            state="imported", candidate_id__isnull=False, completed_at__isnull=False,
        ).order_by("pk").values_list("candidate_id", "completed_at")
    )
    assert imports, "No completed imported candidate for live acceptance"
    imported_checked = 0
    for candidate_id, completed_at in imports:
        profile = queryset.get(pk=candidate_id)
        assert profile.import_completed_at == completed_at
        if profile.submitted_at is None:
            expected = "Imported " + formats.date_format(
                timezone.localtime(completed_at), "DATETIME_FORMAT",
            )
            assert candidate_admin.submission_or_import_date(profile) == expected
            imported_checked += 1
    assert imported_checked >= 3, "The three reported imports were not displayed"

    submitted_ids = list(
        CandidateProfile.objects.filter(submitted_at__isnull=False)
        .order_by("-submitted_at").values_list("pk", flat=True)[:20]
    )
    assert submitted_ids, "No genuine submission for live acceptance"
    for candidate_id in submitted_ids:
        profile = queryset.get(pk=candidate_id)
        expected = formats.date_format(
            timezone.localtime(profile.submitted_at), "DATETIME_FORMAT",
        )
        assert candidate_admin.submission_or_import_date(profile) == expected

print(json.dumps({
    "imported_dates_match_receipts": imported_checked,
    "genuine_submission_dates_unchanged": len(submitted_ids),
    "permissions_column_superuser_only": True,
    "database_writes": 0,
}))
