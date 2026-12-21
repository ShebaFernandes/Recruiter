import pytest
from django.contrib.auth.models import User
from django.test import Client
from django.urls import reverse
from talent.models import CareerApplication

pytestmark = pytest.mark.django_db


def test_searchable_role_choices_deduplicate_formatting_and_match_exact_applications(settings):
    settings.STORAGES = {**settings.STORAGES, "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    }}
    client = Client()
    client.force_login(User.objects.create_superuser("career-admin", "admin@example.test", "test"))
    first = CareerApplication.objects.create(
        name="First", email="first@example.test",
        position="Senior Strategic Partnership – Lead · Business · Mumbai",
        review_status="shortlisted",
    )
    second = CareerApplication.objects.create(
        name="Second", email="second@example.test",
        position=" senior  strategic partnership - lead · Business · Delhi",
        review_status="new",
    )
    abbreviated = CareerApplication.objects.create(
        name="Abbreviated", email="abbreviated@example.test",
        position="Sr. Strategic Partnership · Business · Bengaluru",
    )
    other = CareerApplication.objects.create(
        name="Other", email="other@example.test",
        position="Senior Strategic Partnership Manager · Business · Mumbai",
        review_status="shortlisted",
    )
    designation = CareerApplication.objects.create(
        name="Analyst", email="analyst@example.test", headline="Financial Analyst",
    )
    url = reverse("admin:talent_careerapplication_changelist")
    initial = client.get(url)
    assert initial.status_code == 200
    options = initial.context["career_role_options"]
    assert len([value for value in options if "partnership" in value.casefold()]) == 2
    assert "Financial Analyst" in options
    assert b'list="enter-career-role-options"' in initial.content
    assert b'<datalist id="enter-career-role-options">' in initial.content

    lead = "Sr. Strategic Partnership"
    assert lead in options
    selected = client.get(url, {"role_term": lead})
    assert selected.context["cl"].result_count == 3
    assert {row.pk for row in selected.context["cl"].result_list} == {
        first.pk, second.pk, abbreviated.pk,
    }
    combined = client.get(url, {"role_term": lead, "sheet_status": "shortlisted", "q": "First"})
    assert [row.pk for row in combined.context["cl"].result_list] == [first.pk]
    assert other.pk not in {row.pk for row in selected.context["cl"].result_list}
    assert [row.pk for row in client.get(url, {"role_term": "Financial Analyst"})
            .context["cl"].result_list] == [designation.pk]
    invalid = client.get(url, {"role_term": "made-up title"})
    assert invalid.context["candidate_filters"].errors
    assert invalid.context["cl"].result_count == 0


def test_career_clear_all_removes_native_custom_search_and_sort_filters(settings):
    settings.STORAGES = {**settings.STORAGES, "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    }}
    client = Client()
    client.force_login(User.objects.create_superuser("career-clear", "clear@example.test", "test"))
    CareerApplication.objects.create(
        name="Example", email="example@test.invalid", position="Engineer",
    )
    url = reverse("admin:talent_careerapplication_changelist")
    response = client.get(url, {"role_term": "Engineer", "review_status__exact": "new",
                                "sheet_status": "new", "q": "Example", "p": "1"})
    assert response.status_code == 200
    assert response.context["candidate_filter_clear"] == url
