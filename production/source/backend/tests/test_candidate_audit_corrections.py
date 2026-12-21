import copy
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from talent.candidate_audit_corrections import apply_reviewed_blanks, row_digest
from talent.models import CandidateProfile, CareerApplication, OpportunityApplication, Resume

pytestmark = pytest.mark.django_db


def fixture_plan():
    profile = CandidateProfile.objects.create(
        user=User.objects.create_user("audit-person"), full_name="Synthetic Audit Person"
    )
    text = (
        "Experience\nExample Labs | Senior Software Engineer | Jan 2023 - Present\n"
        "Education\nBachelor of Technology, Fictional University, 2020"
    )
    resume = Resume.objects.create(
        candidate=profile,
        file="synthetic.docx",
        scan_status="clean",
        processing_status="completed",
        extracted_data={
            "raw_text": text,
            "education": ["Bachelor of Technology, Fictional University, 2020"],
            "work_experiences": [
                {
                    "company": "Example Labs",
                    "role": "Senior Software Engineer",
                    "is_current": True,
                    "end_date": "",
                    "confidence_status": "supported",
                    "source_evidence": (
                        "Example Labs | Senior Software Engineer | Jan 2023 - Present"
                    ),
                }
            ],
        },
    )
    rows = []
    for field, value in [
        ("current_company", "Example Labs"),
        ("headline", "Senior Software Engineer"),
        ("education", ["Bachelor of Technology, Fictional University, 2020"]),
    ]:
        rows.append(
            {
                "candidate_id": profile.pk,
                "field": field,
                "proposed": value,
                "resume_id": resume.pk,
                "profile_digest": row_digest(
                    CandidateProfile.objects.filter(pk=profile.pk).values().get()
                ),
                "resume_digest": row_digest(Resume.objects.filter(pk=resume.pk).values().get()),
            }
        )
    return profile, resume, rows


def test_dry_run_is_read_only_and_apply_changes_only_confirmed_fields():
    profile, resume, plan = fixture_plan()
    application = CareerApplication.objects.create(
        name="Unrelated", email="application@example.test"
    )
    before = CandidateProfile.objects.filter(pk=profile.pk).values().get()
    resume_before = Resume.objects.filter(pk=resume.pk).values().get()
    apps = list(CareerApplication.objects.values())
    with (
        patch("django.core.mail.message.EmailMessage.send", side_effect=AssertionError("No mail")),
        patch("talent.models.CandidateProfile.save", side_effect=AssertionError("No save hooks")),
    ):
        dry = apply_reviewed_blanks(plan)
        assert dry["fields"] == 3 and not dry["applied"]
        assert CandidateProfile.objects.filter(pk=profile.pk).values().get() == before
        result = apply_reviewed_blanks(plan, apply=True)
    assert result["fields"] == 3 and result["profiles"] == 1
    after = CandidateProfile.objects.filter(pk=profile.pk).values().get()
    assert {k for k in before if before[k] != after[k]} == {
        "education",
        "headline",
        "current_company",
    }
    assert Resume.objects.filter(pk=resume.pk).values().get() == resume_before
    assert list(CareerApplication.objects.values()) == apps
    assert CareerApplication.objects.filter(pk=application.pk).exists()
    assert not OpportunityApplication.objects.exists()
    assert apply_reviewed_blanks(plan, apply=True)["fields"] == 0


@pytest.mark.parametrize("changed", ["profile", "resume", "latest_resume"])
def test_stale_confirmation_is_skipped(changed):
    profile, resume, plan = fixture_plan()
    if changed == "profile":
        CandidateProfile.objects.filter(pk=profile.pk).update(location="Candidate-selected city")
    elif changed == "resume":
        Resume.objects.filter(pk=resume.pk).update(original_name="Changed resume.docx")
    else:
        Resume.objects.create(candidate=profile, file="new.docx", version=2)
    assert apply_reviewed_blanks(plan, apply=True)["fields"] == 0
    profile.refresh_from_db()
    assert not profile.current_company and not profile.headline and not profile.education


@pytest.mark.parametrize(
    "marker", ["_candidate_edited_fields", "_pending_fields", "_field_quality"]
)
def test_older_resume_edit_pending_or_rejected_fields_are_protected(marker):
    profile, resume, plan = fixture_plan()
    data = (
        {marker: ["headline"]}
        if marker == "_candidate_edited_fields"
        else (
            {marker: {"headline": "Pending answer"}}
            if marker == "_pending_fields"
            else {marker: {"rejected": {"headline": "Rejected answer"}}}
        )
    )
    Resume.objects.create(
        candidate=profile,
        file="old.docx",
        version=0,
        extracted_data=data,
        uploaded_at=resume.uploaded_at,
    )
    # Force older evidence to remain older even if auto_now_add overrides supplied date.
    Resume.objects.exclude(pk=resume.pk).update(
        uploaded_at=resume.uploaded_at - timedelta(seconds=1)
    )
    # The edit on an older resume must still protect the latest blank answer.
    result = apply_reviewed_blanks([plan[1]], apply=True)
    assert result["fields"] == 0
    profile.refresh_from_db()
    assert not profile.headline


def test_candidate_cleared_answer_and_admin_history_are_preserved():
    profile, resume, plan = fixture_plan()
    admin = User.objects.create_user("synthetic-admin", is_staff=True)
    LogEntry.objects.create(
        user=admin,
        content_type=ContentType.objects.get_for_model(profile),
        object_id=str(profile.pk),
        object_repr="Synthetic",
        action_flag=2,
        change_message='[{"changed":{"fields":["headline"]}}]',
    )
    assert apply_reviewed_blanks([plan[1]], apply=True)["fields"] == 0


def test_opaque_admin_history_blocks_changes():
    profile, resume, plan = fixture_plan()
    admin = User.objects.create_user("synthetic-admin", is_staff=True)
    LogEntry.objects.create(
        user=admin,
        content_type=ContentType.objects.get_for_model(profile),
        object_id=str(profile.pk),
        object_repr="Synthetic",
        action_flag=2,
        change_message="Changed candidate answers",
    )
    assert apply_reviewed_blanks(plan, apply=True)["fields"] == 0


def test_nonblank_answer_is_never_replaced_even_with_fresh_digest():
    profile, resume, plan = fixture_plan()
    CandidateProfile.objects.filter(pk=profile.pk).update(headline="Candidate custom answer")
    plan[1]["profile_digest"] = row_digest(
        CandidateProfile.objects.filter(pk=profile.pk).values().get()
    )
    assert apply_reviewed_blanks([plan[1]], apply=True)["fields"] == 0
    profile.refresh_from_db()
    assert profile.headline == "Candidate custom answer"


@pytest.mark.parametrize("bad", ["unrelated", "description", "missing_text"])
def test_bad_or_unsupported_source_evidence_never_writes(bad):
    profile, resume, plan = fixture_plan()
    data = copy.deepcopy(resume.extracted_data)
    if bad == "unrelated":
        plan[1]["proposed"] = "Different role"
    elif bad == "description":
        text = "Developed pipelines for customers"
        data["work_experiences"][0].update(
            role=text, source_evidence="Example Labs | " + text + " | Jan 2023 - Present"
        )
        data["raw_text"] = data["work_experiences"][0]["source_evidence"]
        plan[1]["proposed"] = text
    else:
        data["raw_text"] = ""
    Resume.objects.filter(pk=resume.pk).update(extracted_data=data)
    plan[1]["resume_digest"] = row_digest(Resume.objects.filter(pk=resume.pk).values().get())
    assert apply_reviewed_blanks([plan[1]], apply=True)["fields"] == 0


def test_unknown_or_duplicate_fields_fail_before_any_write():
    profile, resume, plan = fixture_plan()
    with pytest.raises(ValueError):
        apply_reviewed_blanks(plan + [plan[0]], apply=True)
    plan[0]["field"] = "email"
    with pytest.raises(ValueError):
        apply_reviewed_blanks(plan, apply=True)
