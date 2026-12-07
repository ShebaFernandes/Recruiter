import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from talent.job_alert_readiness import check_job_alerts

pytestmark = pytest.mark.django_db


def test_preview_checks_without_real_mail(settings):
    settings.CANDIDATE_JOB_EMAIL_ENABLED = False
    assert check_job_alerts() == []
    call_command("check_candidate_job_alerts")


def test_real_delivery_fails_closed(settings):
    settings.CANDIDATE_JOB_EMAIL_ENABLED = False
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.FRONTEND_URL = "http://127.0.0.1:5174"
    assert len(check_job_alerts(real_delivery=True)) >= 3
    with pytest.raises(CommandError):
        call_command("run_candidate_job_alerts")


def test_ready_config_is_checked_without_connecting_or_sending(settings):
    settings.CANDIDATE_JOB_EMAIL_ENABLED = True
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST = "smtp.synthetic.example"
    settings.EMAIL_HOST_USER = "synthetic"
    settings.EMAIL_HOST_PASSWORD = "synthetic-test-only"
    settings.EMAIL_USE_TLS = True
    settings.EMAIL_USE_SSL = False
    settings.DEFAULT_FROM_EMAIL = "jobs@enter.careers"
    settings.FRONTEND_URL = "https://enter.careers"
    assert check_job_alerts(real_delivery=True) == []


def configure_real(settings):
    settings.CANDIDATE_JOB_EMAIL_ENABLED = True
    settings.EMAIL_BACKEND = "talent.gmail_smtp.EmailBackend"
    settings.EMAIL_HOST = "smtp.synthetic.example"
    settings.EMAIL_HOST_USER = "synthetic"
    settings.EMAIL_HOST_PASSWORD = "synthetic-only"
    settings.EMAIL_USE_TLS = True
    settings.EMAIL_USE_SSL = False
    settings.DEFAULT_FROM_EMAIL = "ENTER <jobs@enter.careers>"
    settings.FRONTEND_URL = "https://enter.careers"


def test_valid_sender_display_name_is_accepted(settings):
    configure_real(settings)
    assert not check_job_alerts(real_delivery=True)


def test_conflicting_tls_and_ssl_are_rejected(settings):
    configure_real(settings)
    settings.EMAIL_USE_SSL = True
    assert any("exactly one" in item for item in check_job_alerts(real_delivery=True))


@pytest.mark.parametrize(
    "origin",
    [
        "https://enter.careers/wrong-path",
        "https://enter.careers?wrong=query",
        "https://user:password@enter.careers",
        "https://[::1]",
    ],
)
def test_invalid_application_origin_is_rejected(settings, origin):
    configure_real(settings)
    settings.FRONTEND_URL = origin
    assert any("FRONTEND_URL" in item for item in check_job_alerts(real_delivery=True))


def test_preview_worker_cannot_run_in_production(settings):
    settings.APP_ENV = "production"
    with pytest.raises(CommandError, match="local environment"):
        call_command("run_candidate_job_alerts", local_preview=True)
