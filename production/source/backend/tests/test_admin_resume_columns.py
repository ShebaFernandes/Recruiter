from types import SimpleNamespace

import pytest
from django.contrib import admin
from django.contrib.auth.models import User
from django.test import Client
from django.urls import reverse
from talent.admin_resume_columns import ordered_skills, resume_column_values
from talent.models import CandidateProfile, Resume


def sample(data, **extra):
    return SimpleNamespace(
        candidate_id=1,
        processing_status="completed",
        scan_status="clean",
        extracted_data=data,
        **extra,
    )


def profile(**values):
    return SimpleNamespace(pk=1, education=[], current_company="", headline="", **values)


def test_evidence_supported_current_role_and_education():
    data = {
        "raw_text": "EDUCATION\nBachelor of Science\nExample University\nSKILLS\nPython",
        "work_experiences": [
            {
                "company": "Example Ltd",
                "role": "Engineer",
                "source_evidence": "Example Ltd — Engineer — Present",
                "is_current": True,
                "confidence_status": "supported",
            }
        ],
    }
    result = resume_column_values(profile(), sample(data))
    assert result["current_company"] == "Example Ltd"
    assert result["headline"] == "Engineer"
    assert "Example University" in " ".join(result["education"])
    data["_candidate_edited_fields"] = ["education", "current_company"]
    data["_pending_fields"] = {"headline": "Pending title"}
    assert resume_column_values(profile(), sample(data)) == {}


@pytest.mark.parametrize("flag", ["_identity_issue", "_blocked_proposals"])
def test_blocked_resume_is_not_used(flag):
    assert resume_column_values(profile(), sample({flag: True, "education": ["B.Tech"]})) == {}


def test_saved_values_unsafe_and_past_employment_are_not_replaced():
    saved = profile()
    saved.education = ["Candidate education"]
    data = {
        "education": ["Other education"],
        "work_experiences": [
            {
                "company": "Old employer",
                "role": "Engineer",
                "source_evidence": "Old employer Engineer",
                "is_current": False,
                "confidence_status": "supported",
            }
        ],
    }
    assert resume_column_values(saved, sample(data)) == {}
    unsafe = sample({"education": ["B.Tech"]})
    unsafe.scan_status = "infected"
    assert resume_column_values(profile(), unsafe) == {}


def test_strongest_skills_first_without_discarding_other_skills():
    assert ordered_skills(["java", "SQL", "Redis"], ["Java", "Spring Boot"]) == [
        "Java",
        "Spring Boot",
        "SQL",
        "Redis",
    ]
    assert ordered_skills(["Java"], None) == ["Java"]


@pytest.mark.django_db
def test_admin_columns_show_skills_and_recovered_education_without_mutating_profile(settings):
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    candidate = CandidateProfile.objects.create(
        user=User.objects.create_user("column-candidate"),
        full_name="Column Candidate",
        skills=["SQL", "Java"],
        career_preferences={"strongest_skills": ["Java"], "availability": "Private preference"},
    )
    Resume.objects.create(
        candidate=candidate,
        scan_status="clean",
        processing_status="completed",
        extracted_data={"education": ["B.Tech · Example University"]},
    )
    client = Client()
    client.force_login(User.objects.create_superuser("column-admin", password="synthetic-only"))
    response = client.get(reverse("admin:talent_candidateprofile_changelist"))
    assert response.status_code == 200
    html = response.content.decode()
    assert "Candidate preferences" not in html
    assert "Java, SQL" in html and "B.Tech · Example University" in html
    assert "No application yet" in html
    candidate.refresh_from_db()
    assert candidate.education == [] and candidate.skills == ["SQL", "Java"]
    model_admin = admin.site._registry[CandidateProfile]
    assert "preferences_display" not in model_admin.get_list_display(response.wsgi_request)


@pytest.mark.parametrize(
    "heading",
    ["EDUCATION & CERTIFICATIONS", "Education and Awards", "EDUCATION, CERTIFICATIONS & TRAINING"],
)
def test_combined_academic_headings_are_recovered(heading):
    result = resume_column_values(
        profile(),
        sample(
            {"raw_text": heading + "\nBachelor of Science | Example University\nSKILLS\nPython"}
        ),
    )
    assert result["education"] == ["Bachelor of Science | Example University"]


def test_explicit_current_header_recovers_fields_but_not_ambiguous_or_past_rows():
    from talent.admin_resume_columns import explicit_current_role

    assert explicit_current_role(
        "EXPERIENCES\n1. Example Ltd – Software Engineer   July 2025 – Present"
    ) == ("Example Ltd", "Software Engineer")
    assert (
        explicit_current_role("EXPERIENCE\nExample Ltd – Software Engineer July 2020 – July 2022")
        is None
    )
    assert (
        explicit_current_role("PROJECTS\nExample Ltd – Software Engineer July 2025 – Present")
        is None
    )
    assert explicit_current_role("EXPERIENCE\nEngineer – Developer July 2025 – Present") is None


@pytest.mark.parametrize(
    "body",
    [
        "Example Ltd\nSoftware Engineer\nJanuary 2023 – Present",
        "Software Engineer\nExample Ltd\nJanuary 2023 – Present",
        "Example Ltd\nSoftware Engineer | January 2023 – Present",
        "January 2023 – Present\nExample Ltd\nSoftware Engineer",
    ],
)
def test_multiline_current_employment(body):
    result = resume_column_values(profile(), sample({"raw_text": "EMPLOYMENT\n" + body}))
    assert result["current_company"] == "Example Ltd"
    assert result["headline"] == "Software Engineer"


@pytest.mark.parametrize(
    "body",
    [
        "PROJECTS\nExample Ltd\nSoftware Engineer\n2023 – Present",
        "EXPERIENCE\nExample Ltd\nSoftware Engineer\n2020 – 2022",
        "EXPERIENCE\nRemote\nSoftware Engineer\n2023 – Present",
        "EXPERIENCE\nBengaluru\nSoftware Engineer\n2023 – Present",
        "EXPERIENCE\nExample Ltd\nSoftware Engineer\n2023 – Present\n"
        "Other Ltd\nData Engineer\n2024 – Present",
    ],
)
def test_ambiguous_past_or_nonemployment_is_not_guessed(body):
    result = resume_column_values(profile(), sample({"raw_text": body}))
    assert "current_company" not in result and "headline" not in result


@pytest.mark.parametrize(
    "heading",
    [
        "ACADEMIC QUALIFICATIONS",
        "Educational Qualifications:",
        "Academic Details",
        "Educational Background",
        "Education details",
    ],
)
def test_academic_heading_variants_and_section_boundaries(heading):
    text = (
        heading + "\nBachelor of Science\nExample University\n2018 – 2022\n"
        "LEADERSHIP AND MENTORING\nMentored engineers at Another University\n"
        "CORE COMPETENCIES & TOOLS\nPython, Java"
    )
    result = resume_column_values(profile(), sample({"raw_text": text}))
    assert result["education"] == ["Bachelor of Science · Example University · 2018 – 2022"]


def test_saved_answers_and_conflicting_job_pair_stay_untouched():
    candidate = profile()
    candidate.current_company = "Candidate employer"
    candidate.education = ["Candidate education"]
    data = {
        "raw_text": "EXPERIENCE\nExample Ltd\nSoftware Engineer\n2023 – Present\n"
        "ACADEMIC DETAILS\nBachelor of Science\nExample University"
    }
    assert resume_column_values(candidate, sample(data)) == {}
    candidate.current_company = ""
    data["_candidate_edited_fields"] = ["headline", "current_company"]
    assert resume_column_values(candidate, sample(data)) == {}


@pytest.mark.parametrize("extension", ["pdf", "docx"])
def test_uploaded_document_text_automatically_populates_admin_fields(extension):
    from io import BytesIO

    from talent.services import extract_text

    lines = [
        "WORK EXPERIENCE",
        "Example Ltd",
        "Software Engineer",
        "January 2023 - Present",
        "ACADEMIC QUALIFICATIONS",
        "Bachelor of Science",
        "Example University",
        "2018 - 2022",
        "SKILLS",
        "Python",
    ]
    content = BytesIO()
    if extension == "pdf":
        from reportlab.pdfgen.canvas import Canvas

        canvas = Canvas(content)
        for index, line in enumerate(lines):
            canvas.drawString(40, 800 - index * 20, line)
        canvas.save()
    else:
        from docx import Document

        document = Document()
        for line in lines:
            document.add_paragraph(line)
        document.save(content)
    content.seek(0)
    text = extract_text(content, "synthetic." + extension)
    result = resume_column_values(profile(), sample({"raw_text": text}))
    assert result["current_company"] == "Example Ltd"
    assert result["headline"] == "Software Engineer"
    assert "Example University" in " ".join(result["education"])
