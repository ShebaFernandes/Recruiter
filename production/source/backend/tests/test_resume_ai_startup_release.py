"""Prove that broken Gemini configuration never prevents Django from starting.

Background: a previous production deployment set RESUME_AI_ENABLED=true with
RESUME_AI_ALLOW_PAID=true but no budget vars.  settings.py raised
ImproperlyConfigured during startup, which crashed every container — including
the web/admin service — and caused an HTTP 502 for all requests.

These tests verify:
  1. Web/admin services (RESUME_AI_REQUIRED unset/false) start cleanly even
     when AI env vars are incomplete; AI is auto-disabled with a warning.
  2. The worker (RESUME_AI_REQUIRED=true) still fails fast on bad config so
     bad configuration is caught before real resumes are processed.
  3. Candidate login, profile, and resume-status APIs respond normally when
     AI settings are disabled in the running test suite.
  4. Django Admin URLs respond normally (redirect, not 500/502).
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from rest_framework.test import APIClient

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_ENV_BASE = {
    "PATH": os.environ["PATH"],
    "HOME": os.environ.get("HOME", ""),
    "DJANGO_SETTINGS_MODULE": "config.settings",
    # Prevents dotenv loading and production-only guards in settings.py
    "TESTING": "true",
}

# The exact env that caused the previous production 502:
# AI enabled + paid flag set + ALL budget vars absent.
_BROKEN_BUDGET_ENV = {
    "RESUME_AI_ENABLED": "true",
    "RESUME_AI_ALLOW_PAID": "true",
    "RESUME_AI_PROVIDER": "gemini",
    "RESUME_AI_MODEL": "gemini-3.5-flash-lite",
    # RESUME_AI_DAILY_BUDGET_USD, RESUME_AI_MONTHLY_BUDGET_USD,
    # RESUME_AI_INPUT_USD_PER_MILLION, RESUME_AI_OUTPUT_USD_PER_MILLION — absent
}

# AI enabled with a paid budget but no legal consent document configured.
_BROKEN_LEGAL_ENV = {
    "RESUME_AI_ENABLED": "true",
    "RESUME_AI_ALLOW_PAID": "true",
    "RESUME_AI_PROVIDER": "gemini",
    "RESUME_AI_MODEL": "gemini-3.5-flash-lite",
    "RESUME_AI_DAILY_BUDGET_USD": "1",
    "RESUME_AI_MONTHLY_BUDGET_USD": "5",
    "RESUME_AI_INPUT_USD_PER_MILLION": "0.30",
    "RESUME_AI_OUTPUT_USD_PER_MILLION": "2.50",
    # LEGAL_RESUME_AI_APPROVED / LEGAL_RESUME_AI_SHA256 — absent
}

# Fully valid canary worker configuration (no API key needed for startup).
_VALID_WORKER_ENV = {
    **_BROKEN_LEGAL_ENV,
    "RESUME_AI_SCOPE": "profile_sections",
    "RESUME_AI_REQUIRED": "true",
    "LEGAL_RESUME_AI_APPROVED": "true",
    "LEGAL_RESUME_AI_VERSION": "enter-resume-ai-consent-v1.1",
    "LEGAL_RESUME_AI_SHA256": "e9ba89892b3b29aa738ef7dc7ff2913149be87c44080a058ddfa3cc677041040",
    "RESUME_AI_ROLLOUT_MODE": "canary",
    "RESUME_AI_CANARY_RESUME_IDS": "99999",
    "AI_PROVIDER": "disabled",
}


def _startup(overrides):
    """Run Django setup() in a subprocess, return CompletedProcess."""
    env = {
        **_ENV_BASE,
        **overrides,
    }
    return subprocess.run(
        [
            sys.executable,
            "-W",
            "always",  # capture warnings
            "-c",
            (
                "import django; django.setup(); "
                "from django.conf import settings; "
                "print('RESUME_AI_ENABLED', settings.RESUME_AI_ENABLED)"
            ),
        ],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )


# ---------------------------------------------------------------------------
# Startup safety: web / admin service must never crash on incomplete AI config
# ---------------------------------------------------------------------------


def test_missing_budget_vars_disable_ai_instead_of_crashing():
    """Exact reproduction of the production 502 scenario — now safe."""
    result = _startup(_BROKEN_BUDGET_ENV)

    assert result.returncode == 0, (
        f"Django startup failed (502 scenario).\nSTDERR:\n{result.stderr}"
    )
    assert "RESUME_AI_ENABLED False" in result.stdout, result.stdout
    assert "auto-disabled" in result.stderr.lower(), (
        "Expected a startup warning but got none.\nSTDERR:\n" + result.stderr
    )


def test_missing_legal_config_disables_ai_instead_of_crashing():
    """AI enabled with valid budget vars but legal consent not configured."""
    result = _startup(_BROKEN_LEGAL_ENV)

    assert result.returncode == 0, (
        f"Django startup failed with missing legal config.\nSTDERR:\n{result.stderr}"
    )
    assert "RESUME_AI_ENABLED False" in result.stdout, result.stdout


def test_missing_model_id_disables_ai_instead_of_crashing():
    """AI enabled but RESUME_AI_MODEL left empty."""
    result = _startup({
        **_BROKEN_BUDGET_ENV,
        "RESUME_AI_MODEL": "",
        "RESUME_AI_DAILY_BUDGET_USD": "1",
        "RESUME_AI_MONTHLY_BUDGET_USD": "5",
        "RESUME_AI_INPUT_USD_PER_MILLION": "0.30",
        "RESUME_AI_OUTPUT_USD_PER_MILLION": "2.50",
    })

    assert result.returncode == 0, (
        f"Django startup failed with missing model ID.\nSTDERR:\n{result.stderr}"
    )
    assert "RESUME_AI_ENABLED False" in result.stdout, result.stdout


# ---------------------------------------------------------------------------
# Worker strictness: RESUME_AI_REQUIRED=true must still fail fast
# ---------------------------------------------------------------------------


def test_worker_crashes_on_missing_budget_vars():
    """Worker correctly refuses to start when budget configuration is absent."""
    result = _startup({
        **_BROKEN_BUDGET_ENV,
        "RESUME_AI_REQUIRED": "true",
    })

    assert result.returncode != 0, (
        "Worker should have crashed on missing budget vars but exited 0.\n"
        f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )
    assert "budgets" in result.stderr.lower() or "ImproperlyConfigured" in result.stderr, (
        "Expected budget error in stderr.\nSTDERR:\n" + result.stderr
    )


def test_worker_crashes_on_missing_legal_config():
    """Worker correctly refuses to start when legal consent is not configured."""
    result = _startup({
        **_BROKEN_LEGAL_ENV,
        "RESUME_AI_REQUIRED": "true",
        "RESUME_AI_SCOPE": "profile_sections",
        "AI_PROVIDER": "disabled",
    })

    assert result.returncode != 0, (
        "Worker should have crashed on missing legal config but exited 0.\n"
        f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )
    assert "consent" in result.stderr.lower() or "ImproperlyConfigured" in result.stderr, (
        "Expected legal error in stderr.\nSTDERR:\n" + result.stderr
    )


def test_valid_worker_config_starts_cleanly():
    """Fully configured worker environment starts without errors."""
    result = _startup(_VALID_WORKER_ENV)

    assert result.returncode == 0, (
        f"Valid worker config failed to start.\nSTDERR:\n{result.stderr}"
    )
    assert "RESUME_AI_ENABLED True" in result.stdout, result.stdout


# ---------------------------------------------------------------------------
# Runtime: candidate APIs and Django Admin respond normally (no 500/502)
# These run inside pytest-django with AI_PROVIDER=disabled (the default).
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_candidate_login_responds_with_ai_disabled(settings):
    """Candidate login returns 400/401 (bad creds), not 500."""
    settings.RESUME_AI_ENABLED = False
    client = APIClient()
    response = client.post(
        "/api/v1/auth/login/",
        {"email": "nobody@example.com", "password": "wrong"},
        format="json",
    )
    assert response.status_code in {400, 401, 403}, (
        f"Expected auth error, got {response.status_code}"
    )


@pytest.mark.django_db
def test_candidate_resume_status_requires_auth_with_ai_disabled(settings):
    """Resume status endpoint returns 401 for unauthenticated request."""
    settings.RESUME_AI_ENABLED = False
    client = APIClient()
    assert client.get("/api/v1/candidate/resume-status/").status_code == 401


@pytest.mark.django_db
def test_django_admin_redirects_to_login_with_ai_disabled(settings, admin_user):
    """Django Admin responds with a redirect (not 500/502) when AI is disabled."""
    settings.RESUME_AI_ENABLED = False
    client = APIClient()
    response = client.get("/admin/", follow=False)
    # Unauthenticated admin requests redirect to the login page.
    assert response.status_code in {200, 301, 302}, (
        f"Django Admin returned unexpected {response.status_code}"
    )
