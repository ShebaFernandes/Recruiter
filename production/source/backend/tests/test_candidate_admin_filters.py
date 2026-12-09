import pytest
from django.contrib.auth.models import Permission, User
from django.test import Client
from django.urls import reverse
from talent.models import CandidateProfile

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
                               "q": "Low", "profile_status__exact": "submitted"})
    assert list(narrowed.context["cl"].queryset) == [low]
    assert ("profile_status__exact", "submitted") in narrowed.context["candidate_filter_preserved"]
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
    for i in range(26):
        candidate(f"Java Person {i}", 3, ["Java"])
    client, url = admin_search
    response = client.get(url, {"skill_terms": "Java", "min_years": 3, "max_years": 6,
                               "p": 2})
    assert response.context["cl"].result_count == 26
    assert len(response.context["cl"].result_list) == 1
    assert "skill_terms=Java" in response.context["cl"].get_query_string({"p": 0})
    client.force_login(User.objects.create_user("no-view", is_staff=True))
    assert client.get(url, {"skill_terms": "Java"}).status_code == 403
