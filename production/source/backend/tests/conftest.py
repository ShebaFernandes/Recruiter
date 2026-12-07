import pytest
from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .recruiter_helpers import provision_recruiter


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def candidate_account(client):
    response = client.post(
        "/api/v1/auth/signup/",
        {
            "email": "asha@example.com",
            "password": "strong-pass-123",
            "full_name": "Asha Rao",
            "role": "candidate",
        },
        format="json",
    )
    assert response.status_code == 201
    user = User.objects.get(username="asha@example.com")
    user.is_active = True
    user.save(update_fields=["is_active"])
    user.candidate_profile.email_verified_at = timezone.now()
    user.candidate_profile.save(update_fields=["email_verified_at", "profile_updated_at"])
    token = Token.objects.create(user=user)
    client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
    return {
        "token": token.key,
        "user": {"id": user.id, "email": user.email, "role": "candidate", "full_name": "Asha Rao"},
    }


@pytest.fixture
def recruiter_account(client):
    response = provision_recruiter(client,
        {
            "email": "recruiter@company.example",
            "password": "strong-pass-123",
            "full_name": "Ritu Mehta",
            "company": "Enter Labs",
            "role": "recruiter",
        },
        format="json",
    )
    assert response.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Token {response.data['token']}")
    return response.data


@pytest.fixture(scope="session")
def django_db_modify_db_settings(
    django_db_modify_db_settings_parallel_suffix, tmp_path_factory, request
):
    from django.conf import settings

    database = settings.DATABASES["default"]
    if database["ENGINE"] == "django.db.backends.sqlite3":
        # SQLite is opt-in per isolated compatible test, never an integration fallback.
        incompatible = [item.nodeid for item in request.session.items
                        if item.get_closest_marker("sqlite_compatible") is None]
        if incompatible:
            raise pytest.UsageError(
                "Database tests require an explicit disposable PostgreSQL DATABASE_URL. "
                "SQLite is allowed only when every selected test is marked sqlite_compatible."
            )
        database.setdefault("TEST", {})["NAME"] = str(
            tmp_path_factory.mktemp("worker-db") / "test.sqlite3"
        )
