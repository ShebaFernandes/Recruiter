from time import perf_counter

import pytest
from django.contrib.auth.models import User
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from talent.models import CandidateProfile, CareerApplication

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_client(settings):
    settings.STORAGES = {**settings.STORAGES, "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}
    user = User.objects.create_user("performance-admin", is_staff=True, is_superuser=True)
    client = Client()
    client.force_login(user)
    return client


def candidates(count):
    users = User.objects.bulk_create([User(username=f"performance-{i}") for i in range(count)])
    return CandidateProfile.objects.bulk_create([
        CandidateProfile(
            user=user, full_name=f"Performance Person {i:04}", location="Bengaluru",
            current_company="Example Labs", headline="Backend Engineer",
            skills=["Python", "SQL", "Django"],
            education=["Bachelor of Technology, Example University, 2020"],
            profile_status="submitted",
        ) for i, user in enumerate(users)
    ])


def test_candidate_page_has_bounded_database_queries(admin_client):
    candidates(500)
    started = perf_counter()
    with CaptureQueriesContext(connection) as queries:
        response = admin_client.get("/admin/talent/candidateprofile/")
    print(f"candidate_page: {perf_counter() - started:.3f}s, "
          f"{len(queries)} queries, {len(response.content)} bytes")
    assert response.status_code == 200
    assert response.content.count(b"Bengaluru") >= 500
    # Include authentication, permissions, counts and batched resume retrieval;
    # no query should be issued separately for each candidate's visible fields.
    assert len(queries) <= 25


def test_full_database_college_filter_is_bounded_and_finds_last_candidate(admin_client):
    objects = candidates(2628)
    oldest = objects[0]
    CandidateProfile.objects.filter(pk=oldest.pk).update(
        education=["MBA | Latest University | 2024", "B.Tech | Rare College | 2018"],
    )
    started = perf_counter()
    with CaptureQueriesContext(connection) as queries:
        response = admin_client.get(
            "/admin/talent/candidateprofile/", {"college": "Rare College"},
        )
    print(f"all_candidate_college_filter: {perf_counter() - started:.3f}s, "
          f"{len(queries)} queries, {len(response.content)} bytes")
    assert response.status_code == 200
    assert response.context["cl"].result_count == 1
    assert [row.pk for row in response.context["cl"].result_list] == [oldest.pk]
    assert len(queries) <= 25


@pytest.mark.parametrize("model", ["candidateprofile", "careerapplication"])
def test_sheet_pages_keep_every_record_searchable_and_accessible(admin_client, model):
    if model == "candidateprofile":
        objects = candidates(501)
    else:
        objects = CareerApplication.objects.bulk_create([
            CareerApplication(name=f"Performance Person {i:04}", email=f"p{i}@example.test")
            for i in range(51)
        ])
    url = f"/admin/talent/{model}/"
    first = admin_client.get(url)
    second = admin_client.get(url, {"p": "2"})
    assert first.status_code == second.status_code == 200
    page_size = 500 if model == "candidateprofile" else 50
    total = 501 if model == "candidateprofile" else 51
    assert len(first.context["cl"].result_list) == page_size
    assert len(second.context["cl"].result_list) == 1
    assert first.context["cl"].result_count == total
    ids = {row.pk for page in (first, second) for row in page.context["cl"].result_list}
    assert ids == {row.pk for row in objects}
    assert f'data-page-size="{page_size}"'.encode() in second.content
    assert b'data-page-number="2"' in second.content
    last = second.context["cl"].result_list[0]
    name = last.full_name if model == "candidateprofile" else last.name
    searched = admin_client.get(url, {"q": name})
    assert [row.pk for row in searched.context["cl"].result_list] == [last.pk]
    show_all = admin_client.get(url, {"all": "1"})
    assert len(show_all.context["cl"].result_list) == page_size
    assert show_all.context["cl"].result_count == total


def test_filters_find_candidates_beyond_the_first_two_pages_without_writes(admin_client):
    objects = candidates(501)
    target = objects[0]
    CandidateProfile.objects.filter(pk=target.pk).update(
        location="Pune", skills=["Rust"], education=["Last Page University"],
        headline="Infrastructure Architect", current_company="Last Page Labs",
        total_experience=12, notice_period_days=15, current_salary_lpa=40,
        expected_salary_lpa=50, screening_status="shortlisted",
    )
    url = "/admin/talent/candidateprofile/"
    first = admin_client.get(url)
    assert target.pk not in {row.pk for row in first.context["cl"].result_list}
    second = admin_client.get(url, {"p": "2"})
    assert [row.pk for row in second.context["cl"].result_list] == [target.pk]
    before = list(CandidateProfile.objects.order_by("pk").values())
    filters = [
        {"location_term": "Pune"}, {"skill_terms": "Rust"},
        {"college": "Last Page University"}, {"notice": "15"},
        {"min_years": "10", "max_years": "15"},
        {"ctc_kind": "expected", "min_ctc": "50", "max_ctc": "50"},
        {"role_term": "Infrastructure Architect"},
        {"sheet_company": "Last Page Labs"}, {"sheet_status": "shortlisted"},
        {"q": "Rust"}, {"q": "Pune"}, {"q": target.full_name},
        {"skill_terms": "Rust", "location_term": "Pune", "min_years": "10"},
    ]
    for params in filters:
        response = admin_client.get(url, params)
        assert response.status_code == 200, params
        assert [row.pk for row in response.context["cl"].result_list] == [target.pk], params
        assert response.context["cl"].result_count == 1, params
    assert list(CandidateProfile.objects.order_by("pk").values()) == before
