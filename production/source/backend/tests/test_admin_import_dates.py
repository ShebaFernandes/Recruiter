from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth.models import User
from django.test import Client
from django.urls import reverse
from talent.models import CandidateImportBatch, CandidateImportRow, CandidateProfile

pytestmark = pytest.mark.django_db


def test_import_date_is_labelled_without_inventing_candidate_submission(settings):
    settings.STORAGES = {**settings.STORAGES, "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    }}
    owner = User.objects.create_superuser("owner", "owner@example.test", "local-password")
    imported = CandidateProfile.objects.create(
        user=User.objects.create_user("imported@example.test"),
        full_name="Imported Candidate",
        profile_status="submitted",
    )
    completed_at = datetime(2026, 12, 21, 16, 52, tzinfo=ZoneInfo("Asia/Kolkata"))
    batch = CandidateImportBatch.objects.create(
        actor=owner,
        source="sheet",
        spreadsheet_id="local-test-sheet",
        sheet_id=1,
        sheet_title="Local test",
    )
    CandidateImportRow.objects.create(
        batch=batch,
        row_number=2,
        state="imported",
        candidate=imported,
        completed_at=completed_at,
    )
    submitted = CandidateProfile.objects.create(
        user=User.objects.create_user("submitted@example.test"),
        full_name="Actually Submitted Candidate",
        profile_status="submitted",
        submitted_at=datetime(2026, 12, 20, 10, 30, tzinfo=ZoneInfo("Asia/Kolkata")),
    )
    client = Client()
    client.force_login(owner)
    response = client.get(
        reverse("admin:talent_candidateprofile_changelist"),
        {"profile_status__exact": "submitted"},
    )

    assert response.status_code == 200
    assert b"Submitted / imported at" in response.content
    assert b"Imported Dec. 21, 2026" in response.content
    assert b"Dec. 20, 2026" in response.content
    assert "submission_or_import_date" in response.context["cl"].list_display
    imported.refresh_from_db()
    submitted.refresh_from_db()
    assert imported.submitted_at is None
    assert submitted.submitted_at is not None

    imported_date = client.get(
        reverse("admin:talent_candidateprofile_changelist"),
        {"sheet_date_from": "2026-12-21", "sheet_date_to": "2026-12-21"},
    )
    assert [row.pk for row in imported_date.context["cl"].result_list] == [imported.pk]
