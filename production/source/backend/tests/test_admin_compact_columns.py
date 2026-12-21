from copy import deepcopy
from unittest.mock import patch

import pytest
from django.contrib import admin
from django.contrib.auth.models import Permission, User
from django.urls import reverse
from talent.admin_compact_columns import compact_column, institution_summary, top_skills
from talent.models import CandidateProfile, CareerApplication, Resume

from tests.workspace_client import WorkspaceClient


def test_supported_role_skills_are_normalized_deduplicated_and_not_invented():
    values = [
        "React.js",
        "react",
        "JS",
        "TypeScript",
        "Python",
        "SQL",
        "F1 score",
        "VS Code",
        "Precision",
        "Accuracy",
        "Kubernetes",
    ]
    before = deepcopy(values)
    selected = top_skills(
        values, "Backend Engineer", "Frontend Engineer", applied_skills=["React", "JavaScript"]
    )
    assert selected[:2] == ["React", "JavaScript"]
    assert len(selected) <= 6 and len(set(selected)) == len(selected)
    assert not {"F1 score", "VS Code", "Precision", "Accuracy"} & set(selected)
    assert "Angular" not in selected
    assert values == before


def test_hr_product_and_unknown_roles_do_not_require_technical_keyword_lists():
    assert top_skills(
        ["Recruitment", "Talent Acquisition", "React", "Employee Relations"],
        applied_role="HR Business Partner",
    ) == ["Talent Acquisition", "Recruitment", "Employee Relations"]
    assert top_skills(
        ["SQL", "User Acquisition", "Retention", "React"], applied_role="Product Manager"
    ) == ["User Acquisition", "SQL", "Retention"]
    assert top_skills(["Actuarial Modelling", "SQL"], "Unlisted profession") == [
        "Actuarial Modelling",
        "SQL",
    ]
    assert top_skills(["Python"], "AI Engineer") == ["Python"]


@pytest.mark.parametrize(
    "values,expected",
    [
        (
            [
                "Bachelor of Technology | Example University | 2018 | CGPA 9.1",
                "MBA | Fictional Institute of Management | 2022 | 85%",
                "Class XII | Example High School | 2014",
            ],
            "Fictional Institute of Management",
        ),
        (
            ["PhD | Example University | 2024", "MSc | Other University | 2019"],
            "Example University",
        ),
        (["B.Tech, Example University, 2020, CGPA: 8.8"], "Example University"),
        (["Bachelor of Engineering — Example College — 2020"], "Example College"),
        (["Master of Science", "Bachelor of Science | Other University | 2017"], ""),
        (["Class XII | Example High School | 2015"], ""),
        (["B.Tech | IIT Madras | 2020"], "IIT Madras"),
        (["MBA | Example School of Business | 2020"], "Example School of Business"),
        (["Only an unidentified qualification"], ""),
    ],
)
def test_highest_qualification_institution_only(values, expected):
    before = deepcopy(values)
    assert institution_summary(values) == expected
    assert values == before


def test_cached_education_must_match_the_current_saved_education():
    data = {"_hybrid_fields": {"education": [{"degree": "MBA", "institution": "Stale University"}]}}
    assert institution_summary(["BSc | Example University | 2020"], data) == "Example University"


def test_full_values_remain_in_inert_escaped_template_without_mutation():
    values = ["Python", "F1 score", "<script>alert(1)</script>", "python"]
    html = str(compact_column(values, kind="skills", designation="AI Engineer"))
    assert "sheet-skill-summary" in html
    assert "View all skills" not in html and "View education" not in html
    assert "sheet-detail-trigger" not in html
    assert "<template" in html and "data-sheet-original-item" in html
    assert "F1 score" in html and "&lt;script&gt;" in html and "<script>" not in html
    assert values[-1] == "python"


@pytest.mark.django_db
def test_candidate_table_preserves_search_full_data_and_applications(
    settings,
):
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    user = User.objects.create_user("compact-candidate")
    profile = CandidateProfile.objects.create(
        user=user,
        full_name="Compact Example",
        headline="Frontend Engineer",
        skills=["React.js", "TypeScript", "JS", "F1 score", "Unlisted rare skill"],
        education=["B.Tech | Example University | 2020 | CGPA 8.5"],
    )
    Resume.objects.create(
        candidate=profile,
        scan_status="clean",
        processing_status="completed",
        extracted_data={"raw_text": "Private resume text"},
    )
    before = CandidateProfile.objects.filter(pk=profile.pk).values().get()
    client = WorkspaceClient()
    client.force_login(User.objects.create_superuser("compact-admin"))
    with patch("django.core.mail.message.EmailMessage.send", side_effect=AssertionError("No mail")):
        response = client.get(
            reverse("admin:talent_candidateprofile_changelist"),
            {"skill_terms": "Unlisted rare skill"},
        )
    assert response.status_code == 200
    html = response.content.decode()
    assert "Compact Example" in html and "sheet-skill-summary" in html
    assert "sheet-institution-summary" in html
    assert "CGPA 8.5" in html and "Private resume text" not in html
    assert CandidateProfile.objects.filter(pk=profile.pk).values().get() == before
    assert CareerApplication.objects.count() == 0


@pytest.mark.django_db
def test_careers_viewer_sees_only_own_application_evidence_without_candidate_permission(settings):
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    profile = CandidateProfile.objects.create(
        user=User.objects.create_user("private-profile"),
        email="same@example.test",
        skills=["Secret profile skill"],
    )
    application = CareerApplication.objects.create(
        name="Career Example",
        email=profile.email,
        position="Product Manager",
        skills=["Product Strategy", "SQL", "F1 score"],
        education=["MBA | Example University | 2021 | CGPA 8.5"],
    )
    before = CareerApplication.objects.filter(pk=application.pk).values().get()
    staff = User.objects.create_user("career-viewer", is_staff=True)
    staff.user_permissions.add(Permission.objects.get(codename="view_careerapplication"))
    client = WorkspaceClient()
    client.force_login(staff)
    html = client.get(reverse("admin:talent_careerapplication_changelist")).content.decode()
    assert "sheet-skill-summary" in html and "sheet-institution-summary" in html
    assert "Secret profile skill" not in html
    assert CareerApplication.objects.filter(pk=application.pk).values().get() == before


def test_specific_applied_ai_role_does_not_promote_unrelated_backend_languages():
    selected = top_skills(
        ["Java", "Python", "Machine Learning", "F1-score", "RMSE"],
        designation="AI Engineer",
        applied_role="ML Engineer",
    )
    assert selected == ["Python", "Machine Learning"]


def test_candidate_skill_preview_uses_current_role_and_cv_evidence_with_five_maximum():
    saved = ["React", "Python", "SQL", "Kafka", "Docker", "Go", "F1 score"]
    selected = top_skills(
        saved, designation="Backend Engineer", limit=5,
        cv_skills=["Kafka", "Go"], experience_text="Built Kafka pipelines in Go",
    )
    assert len(selected) == 5
    assert "Kafka" in selected and "Go" in selected
    assert "React" not in selected and "F1 score" not in selected
    assert saved == ["React", "Python", "SQL", "Kafka", "Docker", "Go", "F1 score"]


def test_completed_qualification_outranks_ongoing_higher_degree():
    assert institution_summary([
        "MBA | Future University | 2024–Present",
        "B.Tech | Completed College | 2022",
        "Class XII | Secondary School | 2018",
    ]) == "Completed College"
    assert institution_summary(["MBA | Future University | 2024–Present"]) == ""


def test_candidate_admin_ignores_applied_role_and_keeps_full_skill_list():
    saved = ["React", "Python", "SQL", "Kafka", "Docker", "Go", "Redis"]
    profile = CandidateProfile(
        pk=1, headline="Backend Engineer", skills=saved, education=[],
    )
    profile.admin_column_resumes = []
    profile._admin_visible_preferences = {}
    profile._admin_skill_role = {"title": "Frontend Engineer", "skills": ["React"]}

    html = str(admin.site._registry[CandidateProfile].skills_display(profile))
    summary = html.split("<template", 1)[0]
    assert summary.count('class="sheet-skill"') == 5
    assert "React" not in summary
    assert "React" in html  # The full saved list remains available for search and review.


def test_highest_degree_uses_clear_latest_completion_and_does_not_guess_ties():
    assert (
        institution_summary(["MSc | Old University | 2018", "MBA | New University | 2022"])
        == "New University"
    )
    assert institution_summary(["MSc | Old University", "MBA | New University"]) == ""


def test_education_summary_is_only_highest_college_or_blank():
    html = str(compact_column(["B.Tech"], kind="education"))
    summary = html.split('class="sheet-institution-summary"', 1)[1].split("</div>", 1)[0]
    assert "Institution not identified" not in html
    assert summary.endswith('title="">')
    assert "View education" not in html


def test_reported_diploma_and_courses_show_only_the_highest_college():
    values = [
        "Diploma in Computer Science — Maharaja Agrasen Himalayan Garhwal University, "
        "2020–2023 · Full Stack Open — Modern Web Development, University of Helsinki · "
        "Python & Django Full Stack Bootcamp, Udemy."
    ]
    before = deepcopy(values)
    assert institution_summary(values) == "Maharaja Agrasen Himalayan Garhwal University"
    assert values == before
