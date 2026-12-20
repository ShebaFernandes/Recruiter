"""Evidence-bound regressions for the three Education corrections."""

from copy import deepcopy
from unittest.mock import Mock

import pytest
from django.test import override_settings
from talent.resume_fields import extract_fields, private_payload, rules_fields, validate_ai


def rules(text):
    return {"raw_text": text, "work_experiences": []}


@pytest.mark.parametrize(
    "degree",
    [
        "MRes in Climate Informatics",
        "M.Res. in Computing",
        "Master of Research in Computing",
        "MPhil in Statistics",
        "M.Phil. in Statistics",
        "DPhil in Mathematics",
        "MBBS",
        "BDS",
        "HND in Computing",
        "HNC in Engineering",
        "PGCert in Analytics",
        "PGDip in Computing",
    ],
)
def test_supported_qualification_keeps_identity(degree):
    text = f"Education\n{degree}\nFictional North University\n2020 - 2022"
    result = rules_fields(rules(text))
    assert result["assessments"]["education"]["status"] == "accepted"
    row = result["education"][0]
    assert row["degree"] == degree
    assert (row["institution"], row["graduation_year"]) == ("Fictional North University", "2022")
    assert row["evidence"] in text


@pytest.mark.parametrize(
    ("wrapped", "degree"),
    [
        ("Bachelor of\nEngineering", "Bachelor of Engineering"),
        ("Master of\nResearch", "Master of Research"),
        ("Bachelor of Science in\nComputer Science", "Bachelor of Science in Computer Science"),
        ("Master\nof Built Environment", "Master of Built Environment"),
        ("MRes\nin Climate Informatics", "MRes in Climate Informatics"),
    ],
)
def test_wrapped_degree_preserves_contiguous_evidence(wrapped, degree):
    text = f"Education\n{wrapped}\nFictional East University\n2016 - 2020"
    result = rules_fields(rules(text))
    assert result["education"][0]["degree"] == degree
    assert result["education"][0]["evidence"].startswith(wrapped)
    assert result["education"][0]["evidence"] in text
    assert result["assessments"]["education"]["status"] == "accepted"


def test_incomplete_degree_never_borrows_institution_or_becomes_confident():
    result = rules_fields(rules("Education\nBachelor of\nFictional East University\n2020"))
    assert result["education"][0]["degree"] == "Bachelor of"
    assert result["assessments"]["education"]["status"] == "review"


def test_each_qualification_keeps_own_dates_and_institution():
    text = (
        "Education\nBachelor of Science\nFictional West University\n2010 - 2014\n"
        "MRes in Climate Informatics\nFictional North University\n2020 - 2022"
    )
    first, second = rules_fields(rules(text))["education"]
    assert (first["degree"], first["institution"], first["graduation_year"]) == (
        "Bachelor of Science",
        "Fictional West University",
        "2014",
    )
    assert (second["degree"], second["institution"], second["graduation_year"]) == (
        "MRes in Climate Informatics",
        "Fictional North University",
        "2022",
    )
    assert first["start_year"] == "2010" and second["start_year"] == "2020"
    assert "MRes" not in first["evidence"]


def test_unknown_later_credential_cannot_change_first_graduation_year():
    text = (
        "Education\nBachelor of Science\nFictional West University\n2010 - 2014\n"
        "Unresolved qualification\nFictional North University\n2020 - 2022"
    )
    result = rules_fields(rules(text))
    assert result["education"][0]["graduation_year"] == "2014"
    assert result["assessments"]["education"]["status"] == "review"


def test_expected_completion_is_not_a_graduation_year():
    text = (
        "Education\nBachelor of Science\nFictional West University\n2016 - 2020\n"
        "MRes in Computing\nFictional North University\n2025 - Present\nExpected June 2027"
    )
    first, second = rules_fields(rules(text))["education"]
    assert first["graduation_year"] == "2020"
    assert second["ongoing"] and second["graduation_year"] is None
    assert second["expected_graduation_year"] == "2027"


@override_settings(RESUME_AI_ENABLED=True, RESUME_HYBRID_AI_ENABLED=True)
def test_confident_corrected_education_never_calls_provider():
    provider = Mock()
    result = extract_fields(
        rules("Education\nMRes in Computing"),
        ai_allowed=True,
        provider=provider,
        ai_excluded_fields=("headline", "skills"),
    )
    assert result["education"][0]["degree"] == "MRes in Computing"
    provider.generate.assert_not_called()


def test_ai_mres_is_evidence_checked_and_invented_qualification_stays_rejected():
    text = "Education\nMRes in Climate Informatics\nFictional North University\n2020 - 2022"
    before = rules_fields(rules(text))
    response = {
        "education": [
            {
                "degree": "MRes in Climate Informatics",
                "institution": "Fictional North University",
                "specialisation": "Climate Informatics",
                "start_year": "2020",
                "graduation_year": "2022",
                "ongoing": False,
                "evidence": text.split("\n", 1)[1],
            }
        ]
    }
    accepted, rejected = validate_ai(
        response, private_payload(text, ["education"]), before, ["education"]
    )
    assert not rejected and accepted["education"][0]["source"] == "gemini"
    altered = deepcopy(response)
    altered["education"][0]["degree"] = "Doctor of Philosophy"
    unchanged, rejected = validate_ai(
        altered, private_payload(text, ["education"]), before, ["education"]
    )
    assert rejected and unchanged["education"] == before["education"]


@pytest.mark.parametrize(
    ("degree", "institution", "year", "ongoing"),
    [
        ("Bachelor of Science", "Fictional West University", "2022", False),
        ("MRes in Computing", "Fictional West University", "2022", False),
        ("MRes in Computing", "Fictional North University", "2014", False),
    ],
)
def test_ai_cannot_borrow_dates_or_institution_from_another_qualification(
    degree, institution, year, ongoing
):
    text = (
        "Education\nBachelor of Science\nFictional West University\n2010 - 2014\n"
        "MRes in Computing\nFictional North University\n2020 - 2022"
    )
    before = rules_fields(rules(text))
    response = {
        "education": [
            {
                "degree": degree,
                "institution": institution,
                "specialisation": None,
                "start_year": None,
                "graduation_year": year,
                "ongoing": ongoing,
                "evidence": text.split("\n", 1)[1],
            }
        ]
    }
    result, rejected = validate_ai(
        response, private_payload(text, ["education"]), before, ["education"]
    )
    assert rejected and result["education"] == before["education"]


def test_ai_cannot_turn_expected_completion_into_a_graduation():
    text = "Education\nMRes in Computing\nFictional North University\n2025 - Present\nExpected 2027"
    before = rules_fields(rules(text))
    response = {
        "education": [
            {
                "degree": "MRes in Computing",
                "institution": "Fictional North University",
                "specialisation": None,
                "start_year": "2025",
                "graduation_year": "2027",
                "ongoing": False,
                "evidence": text.split("\n", 1)[1],
            }
        ]
    }
    result, rejected = validate_ai(
        response, private_payload(text, ["education"]), before, ["education"]
    )
    assert rejected and result["education"] == before["education"]


def test_ai_separate_specialisation_preserves_full_wrapped_qualification():
    text = (
        "Education\nMaster of\nResearch in Climate Informatics\n"
        "Fictional North University\n2020 - 2022"
    )
    before = rules_fields(rules(text))
    response = {
        "education": [
            {
                "degree": "Master of Research",
                "specialisation": "Climate Informatics",
                "institution": "Fictional North University",
                "start_year": "2020",
                "graduation_year": "2022",
                "ongoing": False,
                "evidence": text.split("\n", 1)[1],
            }
        ]
    }
    output, rejected = validate_ai(
        response, private_payload(text, ["education"]), before, ["education"]
    )
    assert not rejected
    assert output["education"][0]["degree"] == "Master of Research in Climate Informatics"
    assert output["education"][0]["source"] == "gemini"


def test_partial_ai_education_never_discards_rules_qualification():
    text = (
        "Education\nBachelor of Science\nFictional West University\n2016 - 2020\n"
        "MRes in Computing\nFictional North University\n2025 - Present\nExpected June 2027"
    )
    before = rules_fields(rules(text))
    response = {
        "education": [
            {
                "degree": "Bachelor of Science",
                "specialisation": None,
                "institution": "Fictional West University",
                "start_year": "2016",
                "graduation_year": "2020",
                "ongoing": False,
                "evidence": "Bachelor of Science\nFictional West University\n2016 - 2020",
            },
            {
                "degree": "MRes",
                "specialisation": "Computing",
                "institution": "Fictional North University",
                "start_year": "2025",
                "graduation_year": "2027",
                "ongoing": True,
                "evidence": (
                    "MRes in Computing\nFictional North University\n"
                    "2025 - Present\nExpected June 2027"
                ),
            },
        ]
    }
    output, rejected = validate_ai(
        response, private_payload(text, ["education"]), before, ["education"]
    )
    assert rejected
    assert output["education"] == before["education"]
    assert len(output["education"]) == 2
    assert output["education"][1]["graduation_year"] is None
    assert output["education"][1]["expected_graduation_year"] == "2027"


@override_settings(
    RESUME_AI_ENABLED=True,
    RESUME_HYBRID_AI_ENABLED=True,
    RESUME_AI_PROVIDER="gemini",
    RESUME_AI_MODEL="synthetic",
)
def test_rejected_education_cached_without_another_provider_purchase():
    from unittest.mock import patch

    from talent import resume_fields as engine
    from talent.ai_providers import AIProviderResult

    text = "Education\nMRes in Computing\nFictional North University\n2025 - Present\nExpected 2027"
    source = rules(text)
    original = engine.rules_fields

    def uncertain(value):
        result = original(value)
        result["assessments"]["education"]["status"] = "review"
        return result

    provider = Mock()
    provider.generate.return_value = AIProviderResult(
        data={
            "education": [
                {
                    "degree": "MRes",
                    "specialisation": "Computing",
                    "institution": "Fictional North University",
                    "start_year": "2025",
                    "graduation_year": "2027",
                    "ongoing": True,
                    "evidence": text.split("\n", 1)[1],
                }
            ]
        },
        provider="gemini",
        model="synthetic",
    )
    reserve = Mock(return_value=1)
    with patch.object(engine, "rules_fields", side_effect=uncertain):
        first = extract_fields(
            source,
            ai_allowed=True,
            reserve=reserve,
            provider=provider,
            ai_excluded_fields=("headline", "skills"),
        )
        second = extract_fields(
            source,
            ai_allowed=True,
            reserve=reserve,
            provider=provider,
            ai_excluded_fields=("headline", "skills"),
            cached=first,
        )
    assert first["ai_reason"] == "partial_validation"
    assert second["cache_hit"]
    assert second["education"] == original(source)["education"]
    assert second["education"][0]["graduation_year"] is None
    assert reserve.call_count == provider.generate.call_count == 1
