from types import SimpleNamespace

import pytest
from django.contrib import admin
from django.contrib.auth.models import User
from tests.workspace_client import WorkspaceClient as Client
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
    assert "sheet-skill-summary" in html and "Java" in html and "SQL" in html
    assert "B.Tech · Example University" in html and "sheet-institution-summary" in html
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


def test_spaced_headings_and_two_column_current_job():
    text = ('Work   Experience   (6   years)\n'
            '• Examplebrand                 Bengaluru\n'
            '  SDE-2                     Apr   2025   -   Present◦Designed services\n'
            'Certifications   &   Education\n'
            '• B.Tech, Computer Science    Example Institute, 2017 - 2021')
    result = resume_column_values(profile(), sample({'raw_text': text}))
    assert result['current_company'] == 'Examplebrand'
    assert result['headline'] == 'SDE-2'
    assert 'B.Tech' in result['education'][0]


def test_upload_supplement_preserves_candidate_and_existing_proposals():
    from talent.resume_missing_fields import supplement_upload

    p = profile()
    data = {'raw_text': 'ACADEMIC DETAILS\nBachelor of Science\nExample University'}
    r = sample(data)
    supplement_upload(p, r, data)
    assert data['education'] == ['Bachelor of Science · Example University']
    p.education = ['Candidate degree']
    data = {'raw_text': data['raw_text']}
    supplement_upload(p, r, data)
    assert 'education' not in data


@pytest.mark.django_db
def test_backfill_dry_run_and_missing_only_apply(capsys):
    from django.core.management import call_command

    p = CandidateProfile.objects.create(user=User.objects.create_user('backfill-test'),
                                        profile_status='submitted', headline='Candidate title')
    Resume.objects.create(candidate=p, scan_status='clean', processing_status='completed',
                          extracted_data={'raw_text': 'EDUCATION\nB.Tech\nExample University'})
    call_command('recover_missing_resume_fields')
    p.refresh_from_db()
    assert p.education == []
    call_command('recover_missing_resume_fields', apply=True)
    p.refresh_from_db()
    assert p.education == ['B.Tech · Example University']
    assert p.headline == 'Candidate title'
    call_command('recover_missing_resume_fields', apply=True)
    assert "'education': 1" not in capsys.readouterr().out.split('APPLIED ')[-1]


@pytest.mark.django_db
def test_new_upload_persists_recovered_fields_and_preserves_saved_answers():
    from copy import deepcopy

    from talent.resume_processing import _apply_extracted_resume

    p = CandidateProfile.objects.create(user=User.objects.create_user('new-upload-recovery'),
                                       full_name='Synthetic Person')
    data = {'full_name': 'Synthetic Person', 'work_experiences': [],
            'raw_text': 'Synthetic Person\nWORK EXPERIENCE\nExample Ltd\nSoftware Engineer\n'
                        '2023 - Present\nACADEMIC DETAILS\nB.Tech\nExample University'}
    r = Resume.objects.create(candidate=p, scan_status='clean', processing_status='processing',
                              extracted_data=deepcopy(data))
    _apply_extracted_resume(r, data)
    p.refresh_from_db()
    assert p.current_company == 'Example Ltd' and p.headline == 'Software Engineer'
    assert p.education == ['B.Tech · Example University']
    p.current_company = 'Candidate Employer'
    p.headline = 'Candidate Title'
    p.education = ['Candidate Degree']
    p.save()
    r.extracted_data['_candidate_edited_fields'] = ['education', 'headline', 'current_company']
    r.save()
    _apply_extracted_resume(r, deepcopy(data))
    p.refresh_from_db()
    assert (p.current_company, p.headline, p.education) == (
        'Candidate Employer', 'Candidate Title', ['Candidate Degree'])


@pytest.mark.parametrize('heading', ['PROJECTS', 'EDUCATION'])
def test_two_column_header_outside_employment_is_not_used(heading):
    text = heading + '\n• Examplebrand        Bengaluru\nSDE-2        Apr 2025 - Present'
    assert 'current_company' not in resume_column_values(profile(), sample({'raw_text': text}))


@pytest.mark.django_db
def test_backfill_respects_older_candidate_edits_and_draft_profiles():
    from django.core.management import call_command

    for status in ('draft', 'submitted'):
        p = CandidateProfile.objects.create(user=User.objects.create_user('protected-' + status),
                                            profile_status=status)
        Resume.objects.create(candidate=p, version=1, extracted_data={
            '_candidate_edited_fields': ['education']})
        Resume.objects.create(candidate=p, version=2, scan_status='clean',
                              processing_status='completed', extracted_data={
                                  'raw_text': 'EDUCATION\nB.Tech\nExample University'})
    call_command('recover_missing_resume_fields', apply=True)
    assert not any(CandidateProfile.objects.values_list('education', flat=True))


@pytest.mark.parametrize('heading', ['Education & Credentials', 'EDUCATION & CERTIFICATES',
                                     'Education and Training', 'Education & Achievements'])
def test_more_academic_headings(heading):
    result = resume_column_values(profile(), sample({'raw_text':
        heading + '\nB.Tech\nExample University\nDeclaration\nI confirm this document'}))
    assert result['education'] == ['B.Tech · Example University']


def test_inline_and_column_education_do_not_mix_job_descriptions():
    from talent.admin_resume_sections import education_values

    assert education_values('EDUCATION (B.Tech | Example Institute | 2018-2022)') == [
        'B.Tech | Example Institute | 2018-2022']
    text = ('EXPERIENCE            EDUCATION\n'
            'Built applications            Bachelor of Science\n'
            'Designed workflows            Example University\n'
            'TECHNICAL SKILLS            LANGUAGES\n'
            'Python            English')
    assert education_values(text) == ['Bachelor of Science · Example University']


@pytest.mark.parametrize('body', [
    'Software Engineer | Examplebrand | Surat, India | Jun 2023 – Present',
    'Examplebrand | Pune, India | Jul 2022 – Present\nSenior Software Engineer',
    'Senior Software Engineer\nExamplebrand | May 2025 - Present',
    'Examplebrand - Software Engineer II | Sep 2023 - Present',
])
def test_delimited_employment_headers(body):
    result = resume_column_values(profile(), sample({'raw_text': 'EXPERIENCE\n' + body}))
    assert result['current_company'] == 'Examplebrand'
    assert 'Software Engineer' in result['headline']


def test_competing_jobs_and_remote_label_are_not_recovered():
    for text in [
        'Software Engineer | Remote | Pune | 2023 - Present',
        'Software Engineer | Examplebrand | Pune | 2023 - Present\n'
        'Software Engineer | Otherbrand | Mumbai | 2024 - Present',
    ]:
        assert not resume_column_values(profile(), sample({'raw_text': 'EXPERIENCE\n' + text}))


def test_complete_saved_columns_do_not_reparse_resume(monkeypatch):
    saved = profile()
    saved.current_company = 'Saved employer'
    saved.headline = 'Saved designation'
    saved.education = ['Saved degree']

    def unexpected_parse(*args):
        raise AssertionError('Complete saved columns must not parse resume text')

    monkeypatch.setattr('talent.admin_resume_columns.trusted_rows', unexpected_parse)
    assert resume_column_values(saved, sample({'raw_text': 'Unneeded text'})) == {}


def test_heading_patterns_are_reused_without_caching_resume_text(monkeypatch):
    from talent import services

    services._section_heading_patterns.cache_clear()
    assert services._heading_and_tail('Education: Example University') == (
        'education', 'Example University'
    )

    def unexpected_compile(*args, **kwargs):
        raise AssertionError('Fixed headings must be compiled only once')

    monkeypatch.setattr(services.re, 'escape', unexpected_compile)
    assert services._heading_and_tail('Work Experience') == ('work experience', '')
    assert services._heading_and_tail('Ordinary resume content') == ('', '')
