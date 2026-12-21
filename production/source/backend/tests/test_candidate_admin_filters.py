import pytest
from django.contrib.auth.models import Permission, User
from django.urls import reverse
from talent.models import CandidateProfile

from tests.workspace_client import WorkspaceClient as Client

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_search(settings):
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    user = User.objects.create_user("filter-staff", is_staff=True)
    user.user_permissions.add(Permission.objects.get(codename="view_candidateprofile"))
    client = Client()
    client.force_login(user)
    return client, reverse("admin:talent_candidateprofile_changelist")


def candidate(name, years, skills, **kwargs):
    return CandidateProfile.objects.create(
        user=User.objects.create_user(name), full_name=name, total_experience=years,
        skills=skills, profile_status="submitted", **kwargs,
    )


def test_java_boundaries_search_and_no_writes(admin_search):
    low = candidate("Java Low", 3, ["Java", "SQL"])
    high = candidate("Java High", 6, ["JAVA 17"])
    candidate("JavaScript Only", 4, ["JavaScript"])
    candidate("Too Senior", 6.1, ["Java"])
    client, url = admin_search
    response = client.get(url, {"skill_terms": "java", "min_years": 3, "max_years": 6})
    assert response.status_code == 200
    assert set(response.context["cl"].queryset.values_list("pk", flat=True)) == {low.pk, high.pk}
    assert b"Apply filters" in response.content
    narrowed = client.get(url, {"skill_terms": "java", "min_years": 3, "max_years": 6,
                               "q": "Low"})
    assert list(narrowed.context["cl"].queryset) == [low]
    low.refresh_from_db()
    assert low.skills == ["Java", "SQL"]


def test_mobile_requires_both_skills_and_literal_input(admin_search):
    match = candidate("Mobile Match", 4, ["React Native", "iOS", "Swift"])
    candidate("React Only", 5, ["React", "iOS"])
    candidate("Android Only", 5, ["React Native", "Android"])
    client, url = admin_search
    response = client.get(url, {"skill_terms": "react native, ios", "min_years": 4,
                               "max_years": 7})
    assert list(response.context["cl"].queryset) == [match]
    assert not client.get(url, {"skill_terms": ".*"}).context["cl"].queryset.exists()


@pytest.mark.parametrize("params", [
    {"min_years": "oops"}, {"min_years": -1}, {"min_years": 7, "max_years": 4},
])
def test_invalid_ranges_show_errors_not_all_candidates(admin_search, params):
    candidate("Sample", 5, ["Java"])
    client, url = admin_search
    response = client.get(url, params)
    assert response.status_code == 200
    assert response.context["candidate_filters"].errors
    assert not response.context["cl"].queryset.exists()


def test_pagination_preserves_filters_and_permissions(admin_search):
    for i in range(101):
        candidate(f"Java Person {i}", 3, ["Java"])
    client, url = admin_search
    response = client.get(url, {"skill_terms": "Java", "min_years": 3, "max_years": 6,
                               "p": 3})
    assert response.context["cl"].result_count == 101
    assert len(response.context["cl"].result_list) == 1
    assert "skill_terms=Java" in response.context["cl"].get_query_string({"p": 0})
    first = client.get(url, {"skill_terms": "Java", "min_years": 3, "max_years": 6})
    assert len(first.context["cl"].result_list) == 50
    ordered_first = client.get(url, {"skill_terms": "Java", "o": "0"})
    ordered_second = client.get(url, {"skill_terms": "Java", "o": "0", "p": "2"})
    ordered_third = client.get(url, {"skill_terms": "Java", "o": "0", "p": "3"})
    actual = [row.full_name for row in ordered_first.context["cl"].result_list]
    actual += [row.full_name for row in ordered_second.context["cl"].result_list]
    actual += [row.full_name for row in ordered_third.context["cl"].result_list]
    assert actual == sorted(actual)
    client.force_login(User.objects.create_user("no-view", is_staff=True))
    assert client.get(url, {"skill_terms": "Java"}).status_code == 403


def test_business_filters_combined_and_candidate_selected_location(admin_search):
    match = candidate('Combined Match', 4, ['Java'], education=['B.Tech, Example University'],
        notice_period_days=15, location='Bengaluru',
        career_preferences={'preferred_locations': ['Mumbai']},
        headline='Backend Engineer', current_salary_lpa=20, expected_salary_lpa=30)
    candidate('Resume Location Only', 4, ['Java'], education=['Example University'],
        location='Pune', notice_period_days=15, headline='Backend Engineer',
        current_salary_lpa=20, expected_salary_lpa=30)
    client, url = admin_search
    params = {'college': 'Example University', 'notice': '15', 'location_term': 'bengaluru',
              'role_term': 'backend', 'min_years': 3, 'max_years': 6,
              'ctc_kind': 'expected', 'min_ctc': 30, 'max_ctc': 30, 'skill_terms': 'Java'}
    response = client.get(url, params)
    assert list(response.context['cl'].queryset) == [match]
    assert ('college', 'Example University') in response.context['candidate_filter_preserved']
    assert ('skill_terms', 'Java') not in response.context['candidate_sidebar_preserved']
    assert b'sidebar_skill_terms' in response.content
    assert b'aria-label="Skills and experience filters"' not in response.content
    drawer = response.content.split(b'class="enter-business-filters"', 1)[1].split(b'</form>', 1)[0]
    assert drawer.count(b'name="skill_terms"') == 1
    assert b'By visibility' not in response.content
    assert b'sidebar_college' in response.content
    assert list(client.get(url, {**params, 'ctc_kind': 'current'}).context['cl'].queryset) == []


def test_notice_immediate_missing_and_ctc_zero(admin_search):
    match = candidate('Immediate Zero', 0, [], experience_provenance='candidate_claim',
                      notice_period_days=0, current_salary_lpa=0)
    candidate('Unknown Notice', 3, [], current_salary_lpa=0)
    client, url = admin_search
    response = client.get(url, {'notice': '0', 'min_ctc': 0, 'max_ctc': 0})
    assert list(response.context['cl'].queryset) == [match]
    assert not client.get(url, {'min_ctc': 30, 'max_ctc': 10}).context['cl'].queryset.exists()
    assert not client.get(url, {'notice': 'bad'}).context['cl'].queryset.exists()


def test_roles_match_job_applications_without_duplicate_candidates(admin_search):
    from talent.models import OpportunityApplication
    from talent.opportunity_catalog import OPPORTUNITY_TITLES

    role_id, title = next(iter(OPPORTUNITY_TITLES.items()))
    match = candidate('Applied Role', 5, [])
    OpportunityApplication.objects.create(candidate=match, opportunity_id=role_id)
    client, url = admin_search
    response = client.get(url, {'role_term': title})
    assert list(response.context['cl'].queryset) == [match]


def test_skills_and_college_filters_use_complete_saved_values(admin_search):
    match = candidate(
        "Deep Skill", 5,
        ["Python", "SQL", "Django", "Docker", "AWS", "Kafka", "Rust"],
        education=["MBA | Higher University | 2024", "B.Tech | Earlier College | 2019"],
        headline="Backend Engineer",
    )
    candidate("Display Only", 5, ["Python", "SQL"], education=["Higher University"])
    client, url = admin_search
    response = client.get(url, {"skill_terms": "Rust", "college": "Earlier College",
                                "min_years": "5", "max_years": "5", "q": "Deep"})
    assert response.context["cl"].result_count == 1
    assert [row.pk for row in response.context["cl"].result_list] == [match.pk]
    summary = response.content.split(b"sheet-institution-summary", 1)[1].split(
        b"<template", 1,
    )[0]
    assert b"Earlier College" not in summary


def test_latest_job_filter_excludes_previous_application_and_clear_all(admin_search):
    from talent.models import OpportunityApplication
    from talent.opportunity_catalog import all_opportunity_titles

    titles = list(all_opportunity_titles().items())
    first_id, first_title = titles[0]
    second_id, second_title = next(
        (key, title) for key, title in titles
        if first_title.casefold() not in title.casefold()
        and title.casefold() not in first_title.casefold()
    )
    match = candidate("Latest Job", 4, ["Java"])
    OpportunityApplication.objects.create(candidate=match, opportunity_id=first_id)
    OpportunityApplication.objects.create(candidate=match, opportunity_id=second_id)
    client, url = admin_search
    assert client.get(url, {"sheet_job": first_title}).context["cl"].result_count == 0
    latest = client.get(url, {"sheet_job": second_title})
    assert [row.pk for row in latest.context["cl"].result_list] == [match.pk]
    filtered = client.get(url, {"application_path": "opportunity", "sheet_job": second_title,
                                "skill_terms": "Java", "q": "Latest", "o": "1"})
    assert filtered.context["cl"].result_count == 1
    assert filtered.context["candidate_filter_clear"] == url


def test_status_filter_combines_with_skills_and_clear_removes_search(admin_search):
    submitted = candidate('Java Submitted', 4, ['Java'])
    draft = candidate('Java Draft', 4, ['Java'])
    draft.profile_status = 'draft'
    draft.save(update_fields=['profile_status'])
    client, url = admin_search
    superuser = User.objects.create_superuser('status-admin', password='synthetic-only')
    client.force_login(superuser)
    base = {'skill_terms': 'Java', 'min_years': 3, 'max_years': 6, 'q': 'Java'}
    for status, matches in [('draft', [draft]), ('submitted', [submitted]),
                            ('', [submitted, draft])]:
        response = client.get(url, {**base, 'profile_status__exact': status})
        assert response.status_code == 200
        assert set(response.context['cl'].queryset) == set(matches)
        form = response.content.split(b'class="enter-business-filters"', 1)[1].split(
            b'</form>', 1)[0]
        assert form.count(b'name="profile_status__exact"') == 1
        assert b'>Draft</option>' in form
        assert b'>Submitted</option>' in form
        if status:
            page_query = response.context['cl'].get_query_string({'p': 1})
            assert f'profile_status__exact={status}' in page_query
        assert response.context['candidate_filter_clear'] == url
        status_field = response.context['candidate_sidebar_filters']['profile_status__exact']
        assert status_field.value() == status
    assert not client.get(url, {'profile_status__exact': 'invalid'}).context['cl'].queryset.exists()


@pytest.mark.parametrize("path", ["", "opportunity", "network"])
def test_candidate_columns_are_scoped_to_application_path(admin_search, path):
    client, url = admin_search
    response = client.get(url, {"application_path": path} if path else {})
    assert response.status_code == 200
    columns = response.context["cl"].list_display
    for removed in ("industry", "company_type", "employment_type", "network_job",
                    "summary", "build_lead_preference"):
        assert removed not in columns
    assert ("work_preferences_display" in columns) == (path == "network")
    assert ("applied_jobs" in columns) == (path == "opportunity")
    assert "application_locations" in columns
    assert "profile_links" in columns


def test_candidate_location_shows_saved_selection_without_resume_fallback(admin_search):
    selected = candidate(
        "Selected Locations", 4, ["Java"], location="Bengaluru",
        career_preferences={"preferred_locations": ["Bengaluru", "Mumbai", "Pune"]},
    )
    legacy = candidate("No Selected Location", 4, ["Java"], location="Resume city")
    client, url = admin_search
    response = client.get(url)
    assert response.status_code == 200
    html = response.content.decode()
    assert "Bengaluru, Mumbai, Pune" not in html
    assert "Bengaluru" in html
    assert "Resume city" in html
    assert "Not provided" not in html
    selected.refresh_from_db()
    legacy.refresh_from_db()
    assert selected.career_preferences["preferred_locations"] == ["Bengaluru", "Mumbai", "Pune"]
    assert legacy.location == "Resume city"


def test_removable_chips_preserve_context_and_results(admin_search):
    from urllib.parse import parse_qs, urlsplit

    both = candidate('Both', 4, ['React Native', 'iOS'])
    native = candidate('Native', 4, ['React Native'])
    client, url = admin_search
    client.force_login(User.objects.create_superuser("chips-admin", password="synthetic-only"))
    params = {'skill_terms': 'React Native, iOS', 'min_years': '3', 'max_years': '6',
              'o': '0', 'profile_status__exact': 'submitted'}
    response = client.get(url, params)
    assert response.context['cl'].result_count == 1
    chips = response.context['candidate_applied_chips']
    assert len(chips) == 4
    ios = next(x for x in chips if x['label'] == 'iOS')
    query = parse_qs(urlsplit(ios['url']).query)
    assert query['o'] == ['0'] and query['skill_terms'] == ['React Native']
    updated = client.get(url + ios['url'])
    assert set(updated.context['cl'].queryset) == {both, native}
    assert updated.context['cl'].result_count == 2


def test_chip_zero_values_escaping_and_pagination_reset(admin_search):
    from django.http import QueryDict
    from talent.candidate_admin_filters import applied_filter_chips

    chips = applied_filter_chips(QueryDict(
        'skill_terms=%3Cscript%3E&notice=0&min_ctc=0&ctc_kind=expected&p=2&q=Java'))
    assert len(chips) == 3
    assert all('p=' not in c['url'] and 'q=Java' in c['url'] for c in chips)
    client, url = admin_search
    response = client.get(url, {'skill_terms': '<script>'})
    assert b'&lt;script&gt;' in response.content
    assert b'>Filters' in response.content
