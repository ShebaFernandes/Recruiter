from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from django.core.files.base import ContentFile
from django.test import override_settings
from talent.resume_field_quality import validate_resume_columns
from talent.resume_fields import (
    extract_fields,
    extract_skills,
    private_payload,
    rules_fields,
    validate_ai,
)


def rules(text, **extra):
    return {"raw_text": text, "work_experiences": [], **extra}


def test_integrated_and_built_environment_are_not_work_actions():
    for degree in ["Integrated M.Sc in Mathematics", "Master of Built Environment"]:
        data = {"education": [degree]}
        validate_resume_columns(data)
        assert data["education"] == [degree]
        fields = rules_fields(rules("Education\n" + degree))
        assert fields["education"][0]["degree"] == degree


def test_relevant_skills_aliases_unknowns_and_negative_controls():
    text = """Skills
JavaScript, JS, Nodejs, C++, C#, .NET, NewVectorDB, Risk Management
Acme Ltd, Bengaluru, MBA, alex@example.test, 2020, Software Engineer
Hard working, Cricket, Developed an entire system with many complex features
Experience
Acme Ltd | Software Engineer | Jan 2022 - Present
Built services using Python and PostgreSQL.
Education
MBA
"""
    items, quality = extract_skills(text, rules(text, current_company="Acme Ltd"))
    values = {row["value"] for row in items}
    assert {
        "JavaScript",
        "Node.js",
        "C++",
        "C#",
        ".NET",
        "NewVectorDB",
        "Risk Management",
        "Python",
        "PostgreSQL",
    } <= values
    assert len([x for x in items if x["value"] == "JavaScript"]) == 1
    for unwanted in [
        "Acme Ltd",
        "Bengaluru",
        "MBA",
        "Software Engineer",
        "Hard working",
        "Cricket",
    ]:
        assert unwanted not in values
    assert not any("@" in value or value.startswith("Developed") for value in values)


def test_skill_inventory_is_not_truncated_to_fixed_count():
    values = [f"VectorTool{i}" for i in range(90)]
    text = "Technical Skills\n" + ", ".join(values)
    found, _ = extract_skills(text, rules(text))
    assert {x["value"] for x in found} == set(values)
    from talent.admin_sheet_editing import clean

    assert clean("skills", "\n".join(values), None) == values


def test_explicit_skills_list_does_not_hide_unknown_tools_in_experience():
    text = "Skills\nPython\nExperience\nBuilt services using NewVectorDB and Python."
    found, assessment = extract_skills(text, rules(text))
    assert [row["value"] for row in found] == ["Python"]
    assert assessment["status"] == "review"
    assert "unresolved_skills_in_experience" in assessment["reasons"]


def test_independent_column_views_recover_skills_and_education_without_header_noise():
    data = rules("Skills                 Synthetic Applicant\nPython, SQL             Name")
    data["_evidence_views"] = [
        {
            "method": "layout_left",
            "validation_safe": True,
            "text": "Skills\nPython, SQL\nEducation\nBachelor of Science\nExample University",
        },
        {
            "method": "layout_right",
            "validation_safe": True,
            "text": (
                "Synthetic Applicant\nExperience\nExample Labs | Backend Engineer | 2022 - Present"
            ),
        },
    ]
    result = rules_fields(data)
    assert {v["value"] for v in result["skills"]} == {"Python", "SQL"}
    assert result["education"][0]["institution"] == "Example University"
    assert result["designation"]["value"] == "Backend Engineer"


def test_skill_is_not_inferred_from_job_title_substrings_or_across_column_boundary():
    from talent.resume_fields import VIEW_BOUNDARY

    text = "Experience\nAcme | Digital Marketing Manager | 2023 - Present"
    payload = {"document_evidence": text}
    result, rejected = validate_ai(
        {
            "skills": [
                {
                    "value": "Digital Marketing",
                    "evidence": "Acme | Digital Marketing Manager | 2023 - Present",
                }
            ]
        },
        payload,
        rules_fields(rules(text)),
        ["skills"],
    )
    assert rejected and not result["skills"]
    evidence = "Acme" + VIEW_BOUNDARY + "Backend Engineer | 2023 - Present"
    original = rules_fields(rules("Experience\n" + evidence))
    _, rejected = validate_ai(
        {
            "headline": {
                "value": "Backend Engineer",
                "company": "Acme",
                "employment_status": "current",
                "evidence": evidence,
            }
        },
        {"document_evidence": evidence},
        original,
        ["headline"],
    )
    assert rejected


def test_section_detection_does_not_mistake_project_scheduling_for_a_heading():
    found, _ = extract_skills(
        "Professional Skills\nAutoCAD, BIM, Quantity Surveying, Project Scheduling", rules("")
    )
    assert {x["value"] for x in found} == {
        "AutoCAD",
        "BIM",
        "Quantity Surveying",
        "Project Scheduling",
    }


def test_wrapped_skills_and_sparse_sidebar_do_not_save_fragments_or_name():
    text = (
        "Skills                  Synthetic Applicant\n"
        "SEO, Google Ads, Campaign Management, Google\n"
        "Analytics, SQL\nEducation\nBachelor of Science"
    )
    fields = rules_fields(rules(text))
    assert {x["value"] for x in fields["skills"]} == {
        "SEO",
        "Google Ads",
        "Campaign Management",
        "Google Analytics",
        "SQL",
    }
    negative = (
        "Skills\nPython, Acme Ltd, Bengaluru, MBA, Software\n"
        "Engineer, Hard working, Cricket\n"
        "Worked on a system with several teams across\nmany countries\n"
        "Education\nDiploma in Computing"
    )
    found, _ = extract_skills(negative, rules(negative, current_company="Acme Ltd"))
    assert {x["value"] for x in found} == {"Python"}


def test_genuine_wrapped_skill_alias_uses_original_quote_and_partial_stays_reviewable():
    text = "Skills\nThreat\nModelling, Python"
    original = rules_fields(rules("Skills\nPython"))
    result, rejected = validate_ai(
        {
            "skills": [
                {"value": "Threat Modeling", "evidence": "Threat Modelling"},
                {"value": "InventedSkill", "evidence": "Threat Modelling"},
            ]
        },
        {"document_evidence": text},
        original,
        ["skills"],
    )
    assert rejected
    skill = next(x for x in result["skills"] if x["value"] == "Threat Modelling")
    assert skill["evidence"] == "Threat\nModelling"
    assert result["assessments"]["skills"]["status"] == "review"


def test_previous_role_and_summary_do_not_become_current():
    text = "Summary\nAspiring CTO\nExperience\nAcme | Engineer | Jan 2020 - Dec 2022"
    fields = rules_fields(
        rules(
            text,
            work_experiences=[
                {
                    "company": "Acme",
                    "role": "Engineer",
                    "start_date": "2020-01-01",
                    "end_date": "2022-12-01",
                    "is_current": False,
                    "source_evidence": "Acme | Engineer | Jan 2020 - Dec 2022",
                }
            ],
        )
    )
    assert fields["designation"]["value"] == ""
    assert fields["designation"]["employment_status"] == "previous"


def test_one_current_role_requires_date_and_company_evidence():
    line = "Acme | Backend Engineer | Jan 2022 - Present"
    fields = rules_fields(
        rules(
            "Experience\n" + line,
            work_experiences=[
                {
                    "company": "Acme",
                    "role": "Backend Engineer",
                    "is_current": True,
                    "end_date": None,
                    "source_evidence": line,
                }
            ],
        )
    )
    assert fields["designation"]["value"] == "Backend Engineer"
    assert fields["assessments"]["headline"]["status"] == "accepted"


def test_multiple_qualifications_and_missing_optional_fields():
    text = (
        "Education\nIntegrated M.Sc in Mathematics\nExample University\n"
        "2018 - 2023\nDiploma in Accounting"
    )
    fields = rules_fields(rules(text))
    assert len(fields["education"]) == 2
    assert fields["education"][0]["institution"] == "Example University"
    assert fields["education"][0]["graduation_year"] == "2023"
    assert fields["education"][1]["institution"] == ""


def test_education_dates_and_expected_year_are_not_conflated():
    from talent.resume_fields import education_record

    completed = education_record(["Bachelor of Science", "Aug 2018 - May 2022"])
    assert completed["start_date"] == "Aug 2018"
    assert completed["completion_date"] == "May 2022"
    assert completed["graduation_year"] == "2022" and not completed["ongoing"]
    ongoing = education_record(["Master of Science", "2024 - Present", "Expected 2027"])
    assert ongoing["ongoing"] and ongoing["graduation_year"] is None
    assert ongoing["expected_graduation_year"] == "2027"


@override_settings(
    RESUME_AI_ENABLED=True,
    RESUME_HYBRID_AI_ENABLED=True,
    RESUME_AI_MAX_INPUT_TOKENS=20000,
    RESUME_AI_MAX_ATTEMPTS=2,
)
def test_ai_failure_preserves_rules_and_reserves_bounded_attempts():
    from talent.ai_providers import AIProviderUnavailable

    provider = Mock()
    provider.generate.side_effect = AIProviderUnavailable()
    reserve, record = Mock(return_value=12), Mock()
    data = rules(
        "Experience\nAcme | Backend Engineer | 2020 - Present\nUsed "
        "Python.\nEducation\nUnresolved qualification"
    )
    before = rules_fields(data)
    result = extract_fields(
        data, ai_allowed=True, reserve=reserve, record=record, provider=provider
    )
    assert result["skills"] == before["skills"]
    assert provider.generate.call_count == 2 and record.call_count == 2
    assert result["ai_reason"] == "unavailable"


def test_ai_evidence_is_not_a_self_reported_confidence_score():
    text = "Skills\nPython\nEducation\nIntegrated M.Sc in Mathematics"
    original = rules_fields(rules(text))
    payload = private_payload(text, ["skills"])
    result, rejected = validate_ai(
        {"skills": [{"value": "Kubernetes", "evidence": "Python"}]}, payload, original, ["skills"]
    )
    assert rejected and result["skills"] == original["skills"]


@pytest.mark.django_db
@override_settings(RESUME_HYBRID_ENABLED=True, RESUME_AI_ENABLED=False)
def test_career_has_own_resume_job_and_missing_only_merge(tmp_path, settings):
    from talent.models import CareerApplication, ResumeProcessingJob
    from talent.resume_field_jobs import (
        apply_fields,
        protect_career_fields,
        queue_career_resume,
        rollback_run,
    )

    settings.MEDIA_ROOT = tmp_path
    owner = CareerApplication.objects.create(name="Synthetic", email="same@example.test")
    owner.resume.save("synthetic.docx", ContentFile(b"synthetic"), save=True)
    version = queue_career_resume(owner)
    assert version.candidate_id is None and version.career_application_id == owner.pk
    assert ResumeProcessingJob.objects.filter(resume=version).exists()
    assert queue_career_resume(owner).pk == version.pk
    version.scan_status = "clean"
    version.save()
    text = "Skills\nPython\nEducation\nIntegrated M.Sc in Mathematics"
    from talent.resume_fields import project_fields

    data = project_fields(rules(text), rules_fields(rules(text)))
    with patch("talent.resume_field_jobs.CareerApplication.objects.select_for_update"):
        run = apply_fields(version, data)
    owner.refresh_from_db()
    assert owner.skills == ["Python"] and owner.education == ["Integrated M.Sc in Mathematics"]
    owner.skills = ["Manual correction"]
    owner.save()
    protect_career_fields(owner, ["skills"])
    assert "skills" not in rollback_run(run)
    owner.refresh_from_db()
    assert owner.skills == ["Manual correction"]


@pytest.mark.django_db
@override_settings(RESUME_HYBRID_ENABLED=True, RESUME_AI_ENABLED=False)
def test_career_processing_shared_worker_never_uses_email_matched_profile(settings, tmp_path):
    from io import BytesIO

    from django.contrib.auth.models import User
    from docx import Document
    from talent.models import CandidateProfile, CareerApplication, ResumeProcessingJob
    from talent.resume_field_jobs import queue_career_resume
    from talent.resume_processing import process_resume_job

    settings.MEDIA_ROOT = tmp_path
    settings.RESUME_SCANNER_BACKEND = "development"
    profile = CandidateProfile.objects.create(
        user=User.objects.create_user("synthetic"),
        email="same@example.test",
        headline="Unrelated",
        skills=["Unrelated"],
        education=["Unrelated"],
    )
    application = CareerApplication.objects.create(name="Synthetic", email=profile.email)
    doc = Document()
    for line in [
        "Synthetic Applicant",
        "Skills",
        "Python, Django",
        "Education",
        "Integrated M.Sc in Mathematics",
        "Example University",
        "2018 - 2023",
    ]:
        doc.add_paragraph(line)
    content = BytesIO()
    doc.save(content)
    application.resume.save("synthetic.docx", ContentFile(content.getvalue()), save=True)
    resume = queue_career_resume(application)
    import sys

    def unexpected_retry(*args, **kwargs):
        raise AssertionError("Synthetic processing unexpectedly retried") from sys.exception()

    with patch("talent.resume_processing._retry_or_fail", side_effect=unexpected_retry):
        result = process_resume_job(ResumeProcessingJob.objects.get(resume=resume).pk)
    assert result == "completed"
    application.refresh_from_db()
    profile.refresh_from_db()
    assert application.skills == ["Python", "Django"]
    assert application.education == ["Integrated M.Sc in Mathematics · Example University · 2023"]
    assert profile.skills == ["Unrelated"] and profile.headline == "Unrelated"


@pytest.mark.django_db
@override_settings(RESUME_HYBRID_ENABLED=True, RESUME_AI_ENABLED=False)
def test_candidate_full_worker_path_with_nullable_owner_relation(settings, tmp_path):
    from io import BytesIO

    from django.contrib.auth.models import User
    from docx import Document
    from talent.models import CandidateProfile, Resume, ResumeProcessingJob
    from talent.resume_processing import process_resume_job

    settings.MEDIA_ROOT = tmp_path
    settings.RESUME_SCANNER_BACKEND = "development"
    owner = CandidateProfile.objects.create(user=User.objects.create_user("full-worker-synthetic"))
    doc = Document()
    for line in [
        "Synthetic Applicant",
        "Experience",
        "Example Labs | Backend Engineer | Jan 2023 - Present",
        "Skills",
        "Python, Django",
        "Education",
        "Bachelor of Science",
    ]:
        doc.add_paragraph(line)
    content = BytesIO()
    doc.save(content)
    resume = Resume(candidate=owner, original_name="synthetic.docx")
    resume.file.save("synthetic.docx", ContentFile(content.getvalue()), save=True)
    job = ResumeProcessingJob.objects.create(resume=resume)
    assert process_resume_job(job.pk) == "completed"
    owner.refresh_from_db()
    assert owner.headline == "Backend Engineer"
    assert owner.skills == ["Python", "Django"]
    assert owner.education == ["Bachelor of Science"]
    from talent.resume_field_jobs import enqueue_reprocess

    owner.headline = ""
    owner.save(update_fields=["headline"])
    assert (
        enqueue_reprocess(owner, mode="review", expected_version=1, retry_failed=True) == "queued"
    )
    assert process_resume_job(job.pk) == "completed"
    owner.refresh_from_db()
    assert owner.headline == ""
    assert resume.field_runs.filter(
        mode="review", proposed_values__headline="Backend Engineer"
    ).exists()


@override_settings(
    RESUME_AI_ENABLED=True,
    RESUME_HYBRID_AI_ENABLED=True,
    RESUME_AI_MAX_INPUT_TOKENS=20000,
    RESUME_AI_MAX_ATTEMPTS=2,
)
def test_only_unresolved_fields_requested_and_validated_cache_reused():
    from talent.resume_fields import extract_fields

    text = (
        "Experience\nAcme Labs | Backend Engineer | Jan 2022 - Present\n"
        "Built services with Temporal.io and Weaviate.\nEducation\nBachelor of Science"
    )
    data = rules(text)
    provider = Mock()
    provider.generate.return_value = SimpleNamespace(
        data={
            "skills": [
                {
                    "value": "Temporal.io",
                    "evidence": "Built services with Temporal.io and Weaviate.",
                },
                {"value": "Weaviate", "evidence": "Built services with Temporal.io and Weaviate."},
            ]
        }
    )
    reserve, record = Mock(return_value=1), Mock()
    result = extract_fields(
        data, ai_allowed=True, reserve=reserve, record=record, provider=provider
    )
    assert result["requested_ai_fields"] == ["skills"]
    assert [row["value"] for row in result["skills"]] == ["Temporal.io", "Weaviate"]
    assert result["assessments"]["headline"]["source"] == "rules"
    assert provider.generate.call_count == 1
    cached = extract_fields(
        data, ai_allowed=True, reserve=reserve, record=record, provider=provider, cached=result
    )
    assert cached["cache_hit"] and provider.generate.call_count == 1
    from copy import deepcopy

    corrupted = deepcopy(result)
    corrupted["skills"][0]["value"] = "InventedCloud"
    denied = extract_fields(data, ai_allowed=False, cached=corrupted)
    assert not denied.get("cache_hit")
    assert "InventedCloud" not in [row["value"] for row in denied["skills"]]
    extract_fields(
        data,
        ai_allowed=True,
        reserve=reserve,
        record=record,
        provider=provider,
        cached=result,
        resume_version=2,
    )
    assert provider.generate.call_count == 2


@override_settings(
    RESUME_AI_ENABLED=True, RESUME_HYBRID_AI_ENABLED=True, RESUME_AI_MAX_INPUT_TOKENS=20000
)
def test_budget_denial_does_not_call_provider_or_erase_rules():
    provider = Mock()
    result = extract_fields(
        rules("Experience\nBuilt services with Python and Temporal.io."),
        ai_allowed=True,
        reserve=lambda _: False,
        provider=provider,
    )
    provider.generate.assert_not_called()
    assert result["ai_reason"] == "budget_or_rate_limit"
    assert "Python" in [row["value"] for row in result["skills"]]


@override_settings(RESUME_AI_EXTERNAL_PROCESSING_APPROVED=False, RESUME_AI_PROVIDER="gemini")
def test_worker_cannot_use_consent_to_bypass_external_processing_approval():
    from talent.resume_field_jobs import extract_version

    with (
        patch("talent.resume_field_jobs.extract_fields", return_value={}) as engine,
        patch("talent.resume_field_jobs.project_fields"),
        patch("talent.resume_processing._resume_ai_allowed", return_value=True),
    ):
        extract_version(SimpleNamespace(extracted_data={}, version=1), {}, Mock())
    assert engine.call_args.kwargs["ai_allowed"] is False


def test_private_payload_removes_contacts_and_personal_section():
    payload = private_payload(
        "Skills\nPython\nEmail: synthetic@example.test\nPhone: +91 "
        "9000000000\nPersonal Information\nPassport: SYNTHETIC\n",
        ["skills"],
    )
    assert "synthetic@example.test" not in payload["document_evidence"]
    assert "9000000000" not in payload["document_evidence"]
    assert "SYNTHETIC" not in payload["document_evidence"]


@pytest.mark.django_db
@override_settings(
    RESUME_HYBRID_ENABLED=True,
    RESUME_AI_ENABLED=True,
    RESUME_HYBRID_AI_ENABLED=True,
    RESUME_AI_MAX_ATTEMPTS=2,
    RESUME_AI_ALLOW_PAID=True,
    RESUME_AI_DAILY_BUDGET_USD=Decimal("0.333333"),
    RESUME_AI_MONTHLY_BUDGET_USD=Decimal("6.666666"),
    RESUME_AI_INPUT_USD_PER_MILLION=Decimal("0.30"),
    RESUME_AI_OUTPUT_USD_PER_MILLION=Decimal("2.50"),
    RESUME_AI_MAX_OUTPUT_TOKENS=2000,
    RESUME_HYBRID_MAX_CONCURRENT_AI=4,
    RESUME_HYBRID_REQUESTS_PER_MINUTE=6,
)
def test_durable_budget_and_two_attempt_limit_per_job():
    from django.contrib.auth.models import User
    from django.utils import timezone
    from talent.models import CandidateProfile, Resume, ResumeAIUsage, ResumeProcessingJob
    from talent.resume_field_jobs import reserve_fields_attempt

    profile = CandidateProfile.objects.create(user=User.objects.create_user("budget-synthetic"))
    resume = Resume.objects.create(candidate=profile, file="synthetic.pdf")
    job = ResumeProcessingJob.objects.create(
        resume=resume, state="processing", locked_at=timezone.now(), attempts=1
    )
    first = reserve_fields_attempt(job, 2000)
    assert first
    ResumeAIUsage.objects.filter(pk=first).update(outcome="failed")
    second = reserve_fields_attempt(job, 2000)
    assert second
    ResumeAIUsage.objects.filter(pk=second).update(outcome="succeeded")
    assert not reserve_fields_attempt(job, 2000)
    ResumeAIUsage.objects.create(
        resume=None,
        attempt=1,
        provider="gemini",
        model="synthetic",
        actual_cost_usd=Decimal("1"),
        outcome="succeeded",
    )
    other = Resume.objects.create(candidate=profile, file="other.pdf", version=2)
    next_job = ResumeProcessingJob.objects.create(
        resume=other, state="processing", locked_at=timezone.now(), attempts=1
    )
    assert not reserve_fields_attempt(next_job, 2000)


@pytest.mark.django_db
@override_settings(RESUME_HYBRID_ENABLED=True)
def test_review_does_not_overwrite_existing_or_newer_manual_values():
    from django.contrib.auth.models import User
    from talent.models import CandidateProfile, Resume
    from talent.resume_field_jobs import apply_fields, approve_run
    from talent.resume_fields import project_fields

    profile = CandidateProfile.objects.create(
        user=User.objects.create_user("review-synthetic"), skills=["Old extraction"]
    )
    resume = Resume.objects.create(candidate=profile, file="synthetic.pdf", scan_status="clean")
    text = "Skills\nPython\nEducation\nBachelor of Science"
    data = project_fields(rules(text), rules_fields(rules(text)))
    run = apply_fields(resume, data, mode="review")
    profile.refresh_from_db()
    assert profile.skills == ["Old extraction"]
    assert approve_run(run, ["skills"]) == ["skills"]
    profile.refresh_from_db()
    assert profile.skills == ["Python"]
    Resume.objects.create(candidate=profile, file="synthetic2.pdf", version=2)
    assert approve_run(run, ["education"]) == []
    from talent.resume_field_jobs import rollback_run

    assert rollback_run(run) == []


@pytest.mark.django_db
@override_settings(RESUME_HYBRID_ENABLED=True)
def test_reprocessing_dry_run_has_no_writes_or_ai(capsys):
    from django.core.management import call_command
    from talent.models import CareerApplication, Resume, ResumeProcessingJob

    CareerApplication.objects.create(name="Synthetic", email="synthetic@example.test")
    with patch("talent.resume_understanding.resume_provider") as provider:
        call_command(
            "reprocess_resume_fields", target="careers", mode="dry-run", limit=1, batch_size=1
        )
    provider.assert_not_called()
    assert Resume.objects.count() == 0 and ResumeProcessingJob.objects.count() == 0
    assert "maximum_estimated_ai_usd" in capsys.readouterr().out


@pytest.mark.django_db
@override_settings(
    RESUME_HYBRID_ENABLED=True,
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
)
def test_restricted_review_requires_permission_and_csrf_and_records_safe_audit():
    from django.contrib.admin.models import LogEntry
    from django.contrib.auth.models import Permission, User
    from django.test import Client
    from django.urls import reverse
    from talent.models import CareerApplication, Resume, ResumeProcessingJob

    from tests.workspace_client import WorkspaceClient

    owner = CareerApplication.objects.create(name="Synthetic")
    resume = Resume.objects.create(career_application=owner, file="synthetic.pdf", version=2)
    staff = User.objects.create_user("review-only", is_staff=True)
    staff.user_permissions.add(
        *Permission.objects.filter(
            codename__in=["view_careerapplication", "change_careerapplication"]
        )
    )
    path = reverse("admin:talent_careerapplication_extraction", args=[owner.pk])
    client = WorkspaceClient()
    client.force_login(staff)
    assert client.get(path).status_code == 403
    staff.user_permissions.add(Permission.objects.get(codename="review_resume_extraction"))
    assert client.get(path).status_code == 200
    with patch("talent.resume_processing.enqueue_resume_job"):
        response = client.post(path, {"action": "review", "resume_version": "1"})
    assert response.status_code == 302
    assert not ResumeProcessingJob.objects.filter(resume=resume).exists()
    assert LogEntry.objects.filter(object_id=str(owner.pk)).exists()
    assert "Synthetic" not in LogEntry.objects.latest("pk").change_message
    superuser = User.objects.create_superuser("csrf-review", "csrf@example.test", "synthetic")
    csrf = Client(enforce_csrf_checks=True)
    csrf.force_login(superuser)
    assert csrf.post(path, {"action": "review", "resume_version": "2"}).status_code == 403


@pytest.mark.django_db
@override_settings(RESUME_HYBRID_ENABLED=True)
def test_career_consent_is_explicit_and_versioned_and_busy_retry_is_idempotent():
    from talent.models import CareerApplication, ResumeProcessingJob
    from talent.resume_field_jobs import enqueue_reprocess, queue_career_resume

    application = CareerApplication.objects.create(name="Synthetic", resume="synthetic.pdf")
    resume = queue_career_resume(application)
    assert resume.ai_processing_consent_at is None
    assert enqueue_reprocess(application, expected_version=1) == "busy"
    assert ResumeProcessingJob.objects.filter(resume=resume).count() == 1
    assert queue_career_resume(application).pk == resume.pk
    application.resume = "replacement.pdf"
    application.save()
    consent = {"version": "synthetic-approved-v1", "sha256": "a" * 64}
    replacement = queue_career_resume(application, consent_document=consent)
    assert replacement.version == 2 and replacement.ai_processing_consent_at
    assert replacement.ai_processing_consent_sha256 == consent["sha256"]
    resume.refresh_from_db()
    assert resume.ai_processing_consent_at is None


@pytest.mark.django_db
@override_settings(RESUME_HYBRID_ENABLED=True)
def test_infected_career_resume_never_parses_or_retries():
    from django.utils import timezone
    from talent.models import CareerApplication, Resume, ResumeProcessingJob
    from talent.resume_field_jobs import process_career_job
    from talent.resume_processing import ResumeInfectedError

    owner = CareerApplication.objects.create(name="Synthetic")
    resume = Resume.objects.create(career_application=owner, file="synthetic.pdf")
    job = ResumeProcessingJob.objects.create(
        resume=resume, state="processing", attempts=1, locked_at=timezone.now()
    )
    with (
        patch.object(type(resume.file), "open"),
        patch("talent.resume_processing.get_resume_scanner") as scanner,
        patch("talent.services.parse_resume") as parser,
    ):
        scanner.return_value.scan.side_effect = ResumeInfectedError("synthetic test")
        assert process_career_job(job, resume) == "infected"
    parser.assert_not_called()
    resume.refresh_from_db()
    job.refresh_from_db()
    assert resume.scan_status == "infected" and job.state == "failed"
    assert job.attempts == job.max_attempts


@pytest.mark.django_db
def test_career_detail_manual_clear_is_protected_from_future_extraction():
    from django.contrib import admin
    from talent.models import CareerApplication, Resume
    from talent.resume_field_jobs import apply_fields
    from talent.resume_fields import project_fields

    owner = CareerApplication.objects.create(name="Synthetic", skills=["Manual"])
    owner.skills = []
    handler = admin.site._registry[CareerApplication]
    handler.save_model(SimpleNamespace(), owner, SimpleNamespace(changed_data=["skills"]), True)
    resume = Resume.objects.create(career_application=owner, file="synthetic.pdf")
    parsed = rules("Skills\nPython")
    apply_fields(resume, project_fields(parsed, rules_fields(parsed)))
    owner.refresh_from_db()
    assert owner.skills == [] and "skills" in owner.extraction_protected_fields


@pytest.mark.django_db
def test_career_deletion_removes_private_snapshots_but_preserves_usage_ledger():
    from talent.models import CareerApplication, Resume, ResumeAIUsage, ResumeExtractionRun

    owner = CareerApplication.objects.create(name="Synthetic")
    resume = Resume.objects.create(career_application=owner, file="synthetic.pdf")
    run = ResumeExtractionRun.objects.create(resume=resume, parser_version="synthetic")
    usage = ResumeAIUsage.objects.create(resume=resume, attempt=1, provider="gemini", model="test")
    owner.delete()
    assert not Resume.objects.filter(pk=resume.pk).exists()
    assert not ResumeExtractionRun.objects.filter(pk=run.pk).exists()
    usage.refresh_from_db()
    assert usage.resume_id is None
