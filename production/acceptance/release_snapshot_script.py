"""Read-only, server-side field fingerprints; output contains no field values or files."""

import hashlib
import json
import os
import sys
import time

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()
from django.db import connection  # noqa: E402
from django.db.models import Max, Q  # noqa: E402
from talent.models import CandidateProfile, CareerApplication, Resume  # noqa: E402


def fingerprints(model, fields, **filters):
    return [
        [
            row["id"],
            hashlib.sha256(json.dumps(row, sort_keys=True, default=str).encode()).hexdigest(),
        ]
        for row in model.objects.filter(**filters).values("id", *fields).order_by("id")
    ]


def snapshot(payload):
    with connection.cursor() as cursor:
        cursor.execute("SET default_transaction_read_only=on")
    started = time.time()
    maximum = Resume.objects.aggregate(value=Max("id"))["value"] or 0
    pending = list(
        Resume.objects.exclude(processing_status__in=["completed", "failed"]).values_list(
            "id", flat=True
        )
    )
    fresh = Resume.objects.filter(
        Q(pk__gt=payload.get("max_resume_id", maximum))
        | Q(pk__in=payload.get("pending_resume_ids", []))
    ).values("id", "candidate_id", "uploaded_at")
    return {
        "recorded_at": started,
        "pending_resume_ids": pending,
        "max_resume_id": maximum,
        "candidate_profiles": fingerprints(
            CandidateProfile, ["headline", "skills", "education", "current_company"]
        ),
        "career_applications": fingerprints(
            CareerApplication,
            ["headline", "skills", "education", "current_company", "extraction_protected_fields"],
        ),
        "historical_resumes": fingerprints(
            Resume,
            ["file", "version", "scan_status", "processing_status"],
            processing_status__in=["completed", "failed"],
        ),
        "fresh_resume_owners": [
            {
                "resume_id": row["id"],
                "candidate_id": row["candidate_id"],
                "uploaded_at": row["uploaded_at"].timestamp(),
            }
            for row in fresh
        ],
    }


if __name__ == "__main__":
    print(json.dumps(snapshot(json.load(sys.stdin))))
