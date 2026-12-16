import json
import os
import time
from io import BytesIO

import pytest
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, TextStringObject
from talent.services import parse_resume
from talent.worker_health import healthy, write_heartbeat


def test_indirect_pdf_link_action_does_not_fail_resume():
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    action = writer._add_object(
        DictionaryObject(
            {
                NameObject("/S"): NameObject("/URI"),
                NameObject("/URI"): TextStringObject("https://github.com/fictional-candidate"),
            }
        )
    )
    annotation = writer._add_object(DictionaryObject({NameObject("/A"): action}))
    page[NameObject("/Annots")] = ArrayObject([annotation])
    stream = BytesIO()
    writer.write(stream)
    stream.seek(0)
    result = parse_resume(stream, "fictional.pdf")
    assert "github.com/fictional-candidate" in result["raw_text"]


def test_heartbeat_rejects_stale_unavailable_and_dead_process(tmp_path):
    path = tmp_path / "heartbeat"
    assert not healthy(path)
    write_heartbeat("idle", 120, path)
    assert healthy(path)
    write_heartbeat("unavailable", 120, path)
    assert not healthy(path)
    path.write_text(
        json.dumps(
            {
                "pid": os.getpid(),
                "seen": time.monotonic() - 200,
                "max_age": 120,
                "state": "processing",
            }
        )
    )
    assert not healthy(path)
    path.write_text(
        json.dumps({"pid": 2147483647, "seen": time.monotonic(), "max_age": 120, "state": "idle"})
    )
    assert not healthy(path)
    path.write_text("invalid")
    assert not healthy(path)


def test_validation_diagnostics_do_not_log_private_values(caplog):
    from types import SimpleNamespace

    from rest_framework.exceptions import ValidationError
    from talent.exceptions import api_exception_handler

    error = ValidationError(
        {"current_company": "private company", "private@example.test": "secret text"},
        code="max_length",
    )
    response = api_exception_handler(
        error, {"request": SimpleNamespace(path="/api/v1/candidate/profile/")}
    )
    assert response.status_code == 400
    assert "field=current_company validation_kind=max_length" in caplog.text
    assert "field=other" in caplog.text
    assert "private company" not in caplog.text
    assert "private@example.test" not in caplog.text
    assert "secret text" not in caplog.text


def test_parser_artifacts_are_safe_for_postgres_without_changing_normal_text():
    from talent.resume_text_safety import database_safe_extraction

    value = {"raw_text": "First\x00Second\ud800", "nested": [{"description": "Unchanged résumé ✓"}]}
    result = database_safe_extraction(value)
    assert result["raw_text"] == "First Second\ufffd"
    assert result["nested"] == value["nested"]
    assert value["raw_text"] == "First\x00Second\ud800"


def test_shared_hybrid_entry_protects_derived_unicode_without_rewriting_input(monkeypatch):
    from types import SimpleNamespace

    from talent import resume_field_jobs

    original = {"raw_text": "Synthetic\x00Engineer\ud800", "skills": []}
    real_extract = resume_field_jobs.extract_fields

    def checked_extract(rules, **kwargs):
        assert rules["raw_text"] == "Synthetic Engineer\ufffd"
        result = real_extract(rules, ai_allowed=False)
        result["designation"]["value"] = "Engineer\x00Tools\ud800"
        return result

    monkeypatch.setattr(resume_field_jobs, "extract_fields", checked_extract)
    resume = SimpleNamespace(
        extracted_data={}, candidate_id=None, career_application_id=None, version=1
    )
    result = resume_field_jobs.extract_version(resume, original, None)
    assert result["headline"] == "Engineer Tools\ufffd"
    assert original["raw_text"] == "Synthetic\x00Engineer\ud800"


@pytest.mark.django_db
def test_resume_paths_support_long_original_filenames():
    from talent.models import Resume

    key = "resumes/12345/12345/" + "fictional-" * 20 + ".pdf"
    field = Resume._meta.get_field("file")
    field.run_validators(key)
    assert len(key) > 100
    from django.contrib.auth.models import User
    from talent.models import CandidateProfile
    from talent.resume_text_safety import database_safe_extraction

    profile = CandidateProfile.objects.create(user=User.objects.create(username="storage-test"))
    resume = Resume.objects.create(
        candidate=profile,
        file=key,
        original_name="fictional.pdf",
        extracted_data=database_safe_extraction({"raw_text": "First\x00Second\ud800"}),
    )
    resume.refresh_from_db()
    assert resume.file.name == key
    assert resume.extracted_data["raw_text"] == "First Second\ufffd"


@pytest.mark.django_db
def test_release_recovery_preserves_data_and_is_once_only(monkeypatch):
    from io import StringIO

    from django.contrib.auth.models import User
    from django.core.management import call_command
    from talent.models import CandidateProfile, Resume, ResumeProcessingJob

    profile = CandidateProfile.objects.create(
        user=User.objects.create(username="recovery-test"), full_name="Fictional Candidate"
    )
    resume = Resume.objects.create(
        candidate=profile,
        file="fictional.pdf",
        original_name="fictional.pdf",
        processing_status="failed",
        scan_status="clean",
        extracted_data={"full_name": "Fictional Candidate", "private_marker": "preserve"},
    )
    job = ResumeProcessingJob.objects.create(resume=resume, state="failed", attempts=3)
    monkeypatch.setattr(resume.file.storage, "exists", lambda name: True)
    call_command("recover_resume_reliability", resume_id=[resume.pk], stdout=StringIO())
    resume.refresh_from_db()
    assert resume.processing_status == "failed"
    call_command("recover_resume_reliability", resume_id=[resume.pk], apply=True, stdout=StringIO())
    resume.refresh_from_db()
    job.refresh_from_db()
    assert resume.processing_status == job.state == "queued"
    assert resume.scan_status == "quarantined"
    assert resume.file.name == "fictional.pdf"
    assert resume.extracted_data["private_marker"] == "preserve"
    assert job.attempts == 0
    resume.processing_status = "failed"
    resume.scan_status = "clean"
    resume.save()
    job.state = "failed"
    job.save()
    output = StringIO()
    call_command("recover_resume_reliability", resume_id=[resume.pk], apply=True, stdout=output)
    assert "release_retry_used" in output.getvalue()
    resume.scan_status = "infected"
    resume.save()
    output = StringIO()
    call_command("recover_resume_reliability", resume_id=[resume.pk], apply=True, stdout=output)
    assert "security_rejected" in output.getvalue()
    resume.scan_status = "scanning"
    resume.save()
    output = StringIO()
    call_command("recover_resume_reliability", resume_id=[resume.pk], apply=True, stdout=output)
    assert "scan_state_inconsistent" in output.getvalue()


@pytest.mark.django_db
def test_terminal_failure_cannot_leave_unattested_resume_in_scanning_state():
    from django.contrib.auth.models import User
    from talent.models import CandidateProfile, Resume, ResumeProcessingJob
    from talent.resume_processing import _retry_or_fail

    profile = CandidateProfile.objects.create(user=User.objects.create(username="scan-state-test"))
    resume = Resume.objects.create(
        candidate=profile,
        file="fictional.pdf",
        original_name="fictional.pdf",
        processing_status="failed",
        scan_status="scanning",
    )
    job = ResumeProcessingJob.objects.create(
        resume=resume, state="failed", attempts=3, max_attempts=3
    )
    assert _retry_or_fail(job.pk, "Scanner failed generically.") == "failed"
    resume.refresh_from_db()
    assert resume.processing_status == "failed"
    assert resume.scan_status == "failed"


@pytest.mark.django_db
def test_duplicate_delivery_and_stale_worker_cannot_change_new_attempt():
    from datetime import timedelta

    from django.contrib.auth.models import User
    from django.utils import timezone
    from talent.models import CandidateProfile, Resume, ResumeProcessingJob
    from talent.resume_processing import _claim_job, _retry_or_fail

    profile = CandidateProfile.objects.create(user=User.objects.create(username="lease-test"))
    resume = Resume.objects.create(
        candidate=profile,
        file="fictional.pdf",
        original_name="fictional.pdf",
        processing_status="queued",
        scan_status="clean",
    )
    job = ResumeProcessingJob.objects.create(resume=resume)
    old, outcome = _claim_job(job.pk, str(job.idempotency_key))
    assert old and outcome == "claimed"
    assert _claim_job(job.pk, str(job.idempotency_key)) == (None, "busy")
    ResumeProcessingJob.objects.filter(pk=job.pk).update(
        locked_at=timezone.now() - timedelta(hours=1)
    )
    new, outcome = _claim_job(job.pk, str(job.idempotency_key))
    assert new and new.attempts == 2
    assert _retry_or_fail(job.pk, "stale result", claimed=old) == "superseded"
    job.refresh_from_db()
    assert job.state == "processing" and job.attempts == 2
    ResumeProcessingJob.objects.filter(pk=job.pk).update(state="completed")
    assert _claim_job(job.pk, str(job.idempotency_key)) == (None, "duplicate")


def test_child_diagnostics_only_allow_fixed_failure_categories(monkeypatch, caplog):
    from types import SimpleNamespace

    from django.utils import timezone
    from talent import worker_runtime

    claim = SimpleNamespace(attempts=1, locked_at=timezone.now())
    monkeypatch.setattr(worker_runtime, "_claim_job", lambda *args: (claim, "claimed"))
    monkeypatch.setattr(
        worker_runtime.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            stdout=json.dumps({"outcome": "failed", "failure_kind": "private candidate text"})
        ),
    )
    assert worker_runtime.run_bounded_job(123) == "failed"
    assert "private candidate text" not in caplog.text
    monkeypatch.setattr(
        worker_runtime.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            stdout=json.dumps({"outcome": "failed", "failure_kind": "unicode_artifact"})
        ),
    )
    assert worker_runtime.run_bounded_job(123) == "failed"
    assert "failure_kind=unicode_artifact" in caplog.text
