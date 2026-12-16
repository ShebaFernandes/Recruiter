import importlib
from datetime import timedelta
from types import SimpleNamespace
from django.db import connection
from unittest.mock import patch

import pytest
from django.apps import apps
from django.core import mail
from django.core.mail import EmailMessage
from django.utils import timezone
from talent.enquiry_notifications import MAX_ATTEMPTS, process_pending_notifications
from talent.models import CareerApplication, EnquiryNotification

pytestmark = pytest.mark.django_db


def application():
    obj = CareerApplication.objects.create(
        name="Synthetic Applicant",
        email="applicant@example.test",
        phone="+919999999999",
        linkedin="https://example.test/profile",
        motivation="Synthetic test only",
        resume="career-applications/synthetic.pdf",
        original_filename="synthetic.pdf",
    )
    return obj


def test_new_notification_sends_once_with_stable_message_id(settings):
    settings.ENQUIRY_NOTIFICATION_EMAILS = ["ops@example.test"]
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.DEFAULT_FROM_EMAIL = "no-reply@example.test"
    settings.APP_ENV = "test"
    app = application()
    notification = EnquiryNotification.objects.create(career_application=app)

    assert process_pending_notifications(allow_local_backend=True) == (1, 0)
    assert len(mail.outbox) == 1
    assert mail.outbox[0].extra_headers["Message-ID"] == (
        f"<enquiry-{notification.pk}@example.test>"
    )
    notification.refresh_from_db()
    assert notification.sent_at is not None
    assert notification.attempts == 0
    assert notification.held is False


def test_legacy_notification_is_held_and_never_claimed(settings):
    settings.ENQUIRY_NOTIFICATION_EMAILS = ["ops@example.test"]
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    notification = EnquiryNotification.objects.create(career_application=application(), held=True)

    with patch.object(EmailMessage, "send") as send:
        assert process_pending_notifications(allow_local_backend=True) == (0, 0)
    send.assert_not_called()
    notification.refresh_from_db()
    assert notification.sent_at is None
    assert notification.held is True


def test_forward_migration_holds_only_approved_historical_notifications(settings):
    migration = importlib.import_module(
        "talent.migrations.0076_hold_historical_enquiry_notifications"
    )
    settings.ENQUIRY_NOTIFICATION_EMAILS = ["ops@example.test"]
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    pending = EnquiryNotification.objects.create(pk=20, career_application=application())
    already_sent = EnquiryNotification.objects.create(
        career_application=application(), sent_at=timezone.now()
    )

    migration.hold_historical(apps, SimpleNamespace(connection=connection))
    pending.refresh_from_db()
    already_sent.refresh_from_db()
    with patch.object(EmailMessage, "send") as send:
        assert process_pending_notifications(allow_local_backend=True) == (0, 0)
    send.assert_not_called()
    assert pending.held is True
    assert already_sent.held is False


def test_provider_attribute_error_is_classified_without_exception_text(settings, caplog):
    settings.ENQUIRY_NOTIFICATION_EMAILS = ["ops@example.test"]
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.DEFAULT_FROM_EMAIL = "no-reply@example.test"
    settings.APP_ENV = "test"
    notification = EnquiryNotification.objects.create(career_application=application())
    with patch.object(EmailMessage, "send", side_effect=AttributeError("private provider detail")):
        assert process_pending_notifications(allow_local_backend=True) == (0, 1)
    notification.refresh_from_db()
    assert notification.last_error_code == "email_backend_attribute_error"
    assert notification.attempts == 1
    assert "category=email_backend_attribute_error" in caplog.text
    assert "private provider detail" not in caplog.text


def test_retry_budget_is_bounded_and_does_not_claim_exhausted_rows(settings):
    settings.ENQUIRY_NOTIFICATION_EMAILS = ["ops@example.test"]
    notification = EnquiryNotification.objects.create(
        career_application=application(),
        attempts=MAX_ATTEMPTS,
        available_at=timezone.now(),
    )
    with patch.object(EmailMessage, "send") as send:
        assert process_pending_notifications(allow_local_backend=True) == (0, 0)
    send.assert_not_called()
    notification.refresh_from_db()
    assert notification.sent_at is None
    assert notification.attempts == MAX_ATTEMPTS


def test_migration_rollback_keeps_held_rows_out_of_legacy_notifier():
    migration = importlib.import_module(
        "talent.migrations.0076_hold_historical_enquiry_notifications"
    )
    old_available_at = timezone.now() - timedelta(days=1)
    held = EnquiryNotification.objects.create(
        pk=20, career_application=application(), held=True, available_at=old_available_at
    )
    new = EnquiryNotification.objects.create(
        career_application=application(), held=False, available_at=old_available_at
    )

    migration.keep_legacy_hold(apps, SimpleNamespace(connection=connection))
    held.refresh_from_db()
    new.refresh_from_db()

    assert held.available_at.year == 9999
    assert timezone.localtime(held.available_at).year == 9999
    assert new.available_at == old_available_at


def test_legacy_notification_insert_survives_expanded_schema():
    """Old API omits held; the persistent database default must cover rollback."""
    from django.db.migrations.executor import MigrationExecutor

    legacy_apps = MigrationExecutor(connection).loader.project_state(
        [("talent", "0074_enquiry_plural_labels")]
    ).apps
    legacy_notification = legacy_apps.get_model("talent", "EnquiryNotification")
    obj = application()
    created = legacy_notification.objects.create(career_application_id=obj.pk)
    assert EnquiryNotification.objects.get(pk=created.pk).held is False


def test_hold_migration_keeps_persistent_database_default():
    migration = importlib.import_module(
        "talent.migrations.0076_hold_historical_enquiry_notifications"
    )
    assert migration.Migration.operations[0].field.db_default is False
    assert EnquiryNotification._meta.get_field("held").db_default is False
