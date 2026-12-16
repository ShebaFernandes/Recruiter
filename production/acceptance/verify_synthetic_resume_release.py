"""Scoped release verification through unchanged production views, real worker/storage/AV.

Preflight is read-only. Verify creates only labelled synthetic records. Outbound test
mail is held in this request process; existing settings, users and records are not edited.
No HTTP credential, private resume or API key is printed. Use the exact same script locally.
"""

import base64
import hashlib
import inspect
import json
import os
import re
import sys
import time
from datetime import datetime
from datetime import timezone as dt_timezone
from unittest.mock import patch

sys.path.insert(0, "/app/backend")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()
from django.conf import settings  # noqa: E402
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY  # noqa: E402
from django.contrib.auth.models import User  # noqa: E402
from django.core import mail  # noqa: E402
from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402
from django.test import Client, override_settings  # noqa: E402
from django.urls import resolve  # noqa: E402
from django.utils import timezone  # noqa: E402
from rest_framework.authtoken.models import Token  # noqa: E402
from rest_framework.test import APIClient  # noqa: E402
from talent.models import (  # noqa: E402
    CandidateProfile,
    CareerApplication,
    EnquiryNotification,
    ResumeAIUsage,
    ResumeProcessingJob,
    UserRole,
)
from talent.submission_receipts import CandidateSubmissionReceipt, deliver_receipt  # noqa: E402

AI_FLAGS = [
    "RESUME_AI_ENABLED",
    "RESUME_HYBRID_AI_ENABLED",
    "RESUME_AI_ALLOW_PAID",
    "RESUME_AI_EXTERNAL_PROCESSING_APPROVED",
]
HISTORICAL_HOLDS = list(range(20, 36)) + [41, 42, 43, 44, 49, 50, 51, 53, 54, 57, 58, 59]
ADMIN_PATHS = ["/admin/talent/candidateprofile/", "/admin/talent/careerapplication/"]
KWARGS = {
    "secure": True,
    "HTTP_HOST": "enter.careers",
    "HTTP_X_FORWARDED_PROTO": "https",
    "HTTP_ORIGIN": "https://enter.careers",
    "HTTP_REFERER": "https://enter.careers/",
}


def preflight(payload):
    assert not any(getattr(settings, k, False) for k in AI_FLAGS)
    assert settings.RESUME_SCANNER_BACKEND == "clamav"
    assert len(inspect.signature(deliver_receipt).parameters) == 1
    assert User.objects.filter(is_active=True, is_staff=True, is_superuser=True).exists()
    for model in [CandidateProfile, CareerApplication]:
        for field in ["headline", "skills", "education"]:
            model._meta.get_field(field)
    EnquiryNotification._meta.get_field("held")
    assert (
        EnquiryNotification.objects.filter(
            pk__in=HISTORICAL_HOLDS, held=True, sent_at__isnull=True
        ).count()
        == 28
    )
    for path in [
        *ADMIN_PATHS,
        "/api/v1/candidate/resumes/",
        "/api/v1/careers/applications/",
        "/api/v1/auth/csrf/",
    ]:
        resolve(path)
    assert re.fullmatch(r"[a-z0-9-]{8,60}", payload["run_id"])
    email = payload["run_id"] + "@example.invalid"
    assert not User.objects.filter(username=email).exists(), "Run already exists; do not retry"
    fixtures = payload["fixtures"]
    assert len(fixtures) == 2 and all(x["synthetic"] for x in fixtures)
    for row in fixtures:
        content = base64.b64decode(row["content_base64"], validate=True)
        assert hashlib.sha256(content).hexdigest() == row["sha256"]
        assert set(row["expected_rules"]) == {"headline", "skills", "education"}
        assert row["filename"].endswith((".pdf", ".docx"))
    return email


def verify(payload):
    email = preflight(payload)
    assert settings.RESUME_HYBRID_ENABLED
    fixtures = payload["fixtures"]
    ai_before = ResumeAIUsage.objects.count()
    failed_before = dict(
        ResumeProcessingJob.objects.filter(state="failed").values_list("id", "state")
    )
    mail_before = len(getattr(mail, "outbox", []))
    token = session_client = None
    created = {}
    phase = "create_synthetic_owner"
    try:
        user = User.objects.create_user(email, email=email, password=None)
        created["user_id"] = user.pk
        UserRole.objects.create(user=user, role="candidate")
        profile = CandidateProfile.objects.create(
            user=user,
            full_name="SYNTHETIC RELEASE CHECK — Candidate",
            email=email,
            email_verified_at=timezone.now(),
            phone="9000000000",
            location="Bengaluru",
            current_company=fixtures[0]["current_company"],
            total_experience=3,
            notice_period_days=30,
            current_salary_lpa=10,
            expected_salary_lpa=20,
            work_preferences=["on_site"],
        )
        created["candidate_id"] = profile.pk
        client = APIClient(enforce_csrf_checks=True)
        token = Token.objects.create(user=user)
        client.credentials(HTTP_AUTHORIZATION="Token " + token.key)

        def content(row):
            return SimpleUploadedFile(row["filename"], base64.b64decode(row["content_base64"]))

        phase = "candidate_upload"
        started = time.monotonic()
        response = client.post(
            "/api/v1/candidate/resumes/",
            {"file": content(fixtures[0])},
            format="multipart",
            **KWARGS,
        )
        assert response.status_code == 202, (phase, response.status_code)
        candidate_seconds = time.monotonic() - started
        public = APIClient(enforce_csrf_checks=True)
        csrf = public.get("/api/v1/auth/csrf/", **KWARGS).json()["csrfToken"]
        create_notification = EnquiryNotification.objects.create
        notifications = []

        def hold_notification(**values):
            owner = values.get("career_application")
            assert owner.email == email and owner.position.startswith("SYNTHETIC RELEASE CHECK")
            row = create_notification(
                **values, held=True, available_at=datetime(9999, 1, 1, tzinfo=dt_timezone.utc)
            )
            notifications.append(row.pk)
            return row

        def hold_receipt(pk):
            row = CandidateSubmissionReceipt.objects.get(pk=pk)
            assert row.recipient == email
            CandidateSubmissionReceipt.objects.filter(pk=pk).update(state="held")

        phase = "career_upload"
        with (
            override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"),
            patch.object(EnquiryNotification.objects, "create", side_effect=hold_notification),
            patch("talent.submission_receipts.deliver_receipt", side_effect=hold_receipt),
        ):
            started = time.monotonic()
            response = public.post(
                "/api/v1/careers/applications/",
                {
                    "position": "SYNTHETIC RELEASE CHECK — Independent resume extraction",
                    "name": "SYNTHETIC RELEASE CHECK — Career",
                    "email": email,
                    "phone": "9000000000",
                    "linkedin": "https://linkedin.com/in/synthetic-release-check",
                    "current_company": fixtures[1]["current_company"],
                    "current_location": "Bengaluru",
                    "total_experience": "3",
                    "notice_period_days": "30",
                    "current_ctc": "10",
                    "expected_ctc": "20",
                    "motivation": "Synthetic release acceptance authorised by owner.",
                    "resume": content(fixtures[1]),
                },
                format="multipart",
                HTTP_X_CSRFTOKEN=csrf,
                **KWARGS,
            )
            assert response.status_code == 201, (phase, response.status_code)
            career_seconds = time.monotonic() - started
        career = CareerApplication.objects.get(pk=response.data["id"])
        resumes = [profile.resumes.get(), career.resume_versions.get()]
        created.update(
            career_application_id=career.pk,
            resume_ids=[r.pk for r in resumes],
            job_ids=[r.processing_job.pk for r in resumes],
            synthetic_notification_ids=notifications,
        )
        print("NEW_SYNTHETIC_UPLOADS " + json.dumps(created), flush=True)
        phase = "asynchronous_worker"
        started = time.monotonic()
        deadline = time.monotonic() + 450
        while time.monotonic() < deadline:
            states = list(
                ResumeProcessingJob.objects.filter(resume_id__in=created["resume_ids"]).values_list(
                    "state", flat=True
                )
            )
            assert "failed" not in states, "New synthetic job failed; do not retry"
            if len(states) == 2 and all(s == "completed" for s in states):
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("New synthetic jobs did not complete within acceptance window")
        rows = []
        phase = "extracted_fields"
        for kind, owner, resume, case in zip(
            ["candidate", "career"], [profile, career], resumes, fixtures, strict=True
        ):
            owner.refresh_from_db()
            resume.refresh_from_db()
            assert resume.processing_status == "completed" and resume.scan_status == "clean"
            fields = resume.extracted_data["_hybrid_fields"]
            actual = {
                "headline": owner.headline,
                "skills": owner.skills,
                "education": [x["degree"] for x in fields["education"]],
            }
            assert actual == case["expected_rules"], (kind, "synthetic field mismatch", actual)
            assert owner.education and resume.field_runs.exists()
            with resume.file.open("rb") as stream:
                assert hashlib.sha256(stream.read()).hexdigest() == case["sha256"]
            assert owner.current_company == case["current_company"], "Entered value overwritten"
            rows.append(
                {
                    "owner": kind,
                    "owner_id": owner.pk,
                    "resume_id": resume.pk,
                    "job_id": resume.processing_job.pk,
                    "version": resume.version,
                    "headline": owner.headline,
                    "skills": owner.skills,
                    "education": owner.education,
                    "file_sha256": case["sha256"],
                    "scan": resume.scan_status,
                    "processing": resume.processing_status,
                }
            )
        assert resumes[0].candidate_id == profile.pk and resumes[0].career_application_id is None
        assert resumes[1].career_application_id == career.pk and resumes[1].candidate_id is None
        assert fixtures[0]["sha256"] != fixtures[1]["sha256"] and profile.email == career.email
        phase = "admin_fields"
        staff = (
            User.objects.filter(is_active=True, is_staff=True, is_superuser=True)
            .order_by("pk")
            .first()
        )
        last_login = staff.last_login
        session_client = Client()
        session = session_client.session
        session[SESSION_KEY] = str(staff.pk)
        session[BACKEND_SESSION_KEY] = "django.contrib.auth.backends.ModelBackend"
        session[HASH_SESSION_KEY] = staff.get_session_auth_hash()
        session.save()
        admin = []
        for path, case in zip(ADMIN_PATHS, fixtures, strict=True):
            response = session_client.get(path, {"q": email}, **KWARGS)
            assert response.status_code == 200, (path, response.status_code)
            html = response.content.decode()
            assert case["expected_rules"]["headline"] in html
            assert all(x in html for x in case["expected_rules"]["skills"])
            assert all(x in html for x in case["expected_rules"]["education"])
            admin.append({"path": path, "status": 200, "all_three_fields_rendered": True})
        staff.refresh_from_db()
        assert staff.last_login == last_login
        assert ResumeAIUsage.objects.count() == ai_before
        assert (
            dict(
                ResumeProcessingJob.objects.filter(pk__in=failed_before).values_list("id", "state")
            )
            == failed_before
        )
        assert (
            EnquiryNotification.objects.filter(
                pk__in=HISTORICAL_HOLDS, held=True, sent_at__isnull=True
            ).count()
            == 28
        )
        assert len(getattr(mail, "outbox", [])) == mail_before, "Unexpected synthetic mail attempt"
        assert (
            EnquiryNotification.objects.filter(
                pk__in=notifications, held=True, sent_at__isnull=True
            ).count()
            == 1
        )
        assert (
            CandidateSubmissionReceipt.objects.get(event_key=f"career:{career.pk}").state == "held"
        )
        return {
            "status": "PASS",
            "request_execution": "Authenticated/CSRF production view dispatch; "
            "storage, scanner and asynchronous worker use the configured runtime backends",
            "candidate_upload_http": 202,
            "career_upload_http": 201,
            "candidate_submission_seconds": candidate_seconds,
            "career_submission_seconds": career_seconds,
            "async_completion_seconds": time.monotonic() - started,
            "independent_same_email_resumes": True,
            "rows": rows,
            "admin": admin,
            "new_ai_requests": 0,
            "external_email_sent": False,
            "synthetic_notification_and_receipt_held": True,
            "retained_labelled_synthetic_records": created,
        }
    except BaseException:
        print(
            "SYNTHETIC_CHECK_STOP "
            + json.dumps({"phase": phase, "created": created, "automatic_retry": False}),
            flush=True,
        )
        raise
    finally:
        if token is not None:
            Token.objects.filter(pk=token.pk).delete()
        if session_client is not None:
            session_client.session.flush()


if __name__ == "__main__":
    payload = json.load(sys.stdin)
    if payload.get("mode") == "preflight":
        preflight(payload)
        print(json.dumps({"status": "PREFLIGHT_PASS", "production_writes": False}))
    else:
        print(
            "EXTRACTION_VERIFICATION_PASS " + json.dumps(verify(payload), default=str), flush=True
        )
