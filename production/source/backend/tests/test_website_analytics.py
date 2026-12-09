from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import RequestFactory
from django.utils import timezone
from talent.website_analytics import allowed, business_counts, data, dates, traffic


def test_dates_validate():
    start, end = dates({"period": "7"})
    assert (end - start).days == 6
    for query in [
        {"period": "bad"},
        {"period": "custom", "start": "2026-02-03", "end": "2026-02-01"},
    ]:
        with pytest.raises(ValueError):
            dates(query)


def test_permission_boundary():
    assert not allowed(User(is_staff=True))
    assert allowed(User(is_staff=True, is_superuser=True, is_active=True))


def test_unconfigured_is_unavailable(monkeypatch):
    monkeypatch.delenv("ENTER_ANALYTICS_ENABLED", raising=False)
    cache.clear()
    assert traffic("2026-01-01", "2026-01-02")["state"] == "unavailable"


def test_failure_and_stale(monkeypatch):
    monkeypatch.setenv("ENTER_ANALYTICS_ENABLED", "true")
    cache.clear()
    with patch("talent.website_analytics.google_report", side_effect=RuntimeError("private token")):
        assert traffic("2026-01-01", "2026-01-02")["state"] == "error"
        cache.set("enter-ga-v1:2026-01-01:2026-01-02", {"timestamp": 1, "reports": {}})
        result = traffic("2026-01-01", "2026-01-02")
        assert result["state"] == "stale"
        assert "private token" not in str(result)


@pytest.mark.django_db
def test_counts_and_endpoint():
    from talent.models import CandidateProfile

    user = User.objects.create_user("analytics-candidate")
    CandidateProfile.objects.get_or_create(user=user)
    today = timezone.localdate()
    assert business_counts(today - timedelta(days=1), today)["Candidate registrations"] == 1
    request = RequestFactory().get("/admin/website-analytics/data/?period=invalid")
    request.user = User(is_active=True, is_staff=True, is_superuser=True)
    assert data(request).status_code == 400


def test_live_batches_and_cache(monkeypatch):
    monkeypatch.setenv("ENTER_ANALYTICS_ENABLED", "true")
    cache.clear()
    with patch("talent.website_analytics.google_report") as provider:
        provider.side_effect = [{"reports": [{}] * 5}, {"reports": [{}]}]
        result = traffic("2026-02-01", "2026-02-03")
        assert result["state"] == "live"
        assert len(result["reports"]) == 6
        assert provider.call_count == 2
        assert traffic("2026-02-01", "2026-02-03")["state"] == "cached"
        assert provider.call_count == 2


@pytest.mark.django_db
def test_admin_http_permissions(client, settings):
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    staff = User.objects.create_user("analytics-staff", is_staff=True)
    client.force_login(staff)
    assert client.get("/admin/website-analytics/").status_code == 403
    assert client.get("/admin/website-analytics/data/").status_code == 403
    staff.is_superuser = True
    staff.save()
    assert client.get("/admin/website-analytics/").status_code == 200
    response = client.get("/admin/website-analytics/data/?period=7")
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
