from unittest.mock import patch

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from talent.enquiry_notifications import process_pending_notifications
from talent.models import CareerApplication, EnquiryNotification


@pytest.mark.django_db(transaction=True)
def test_live_leaf_upgrade_and_rollback_preserve_historical_holds():
    latest = [("talent", "0078_resume_field_result_idempotency")]
    previous = [("talent", "0074_enquiry_plural_labels")]
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(previous)
        state = executor.loader.project_state(previous).apps
        career = state.get_model("talent", "CareerApplication")
        notification = state.get_model("talent", "EnquiryNotification")
        for ident in [20, 1000]:
            application = career.objects.create(
                name="Synthetic", email="synthetic@example.test", phone="9999999999",
                resume="synthetic.pdf", original_filename="synthetic.pdf",
            )
            notification.objects.create(pk=ident, career_application=application)
        executor = MigrationExecutor(connection)
        executor.migrate(latest)
        notification = executor.loader.project_state(latest).apps.get_model(
            "talent", "EnquiryNotification"
        )
        assert notification.objects.get(pk=20).held is True
        assert notification.objects.get(pk=1000).held is False
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT character_maximum_length FROM information_schema.columns "
                "WHERE table_name='talent_resume' AND column_name='file'"
            )
            assert cursor.fetchone()[0] == 512
        rollback = [("talent", "0075_resume_storage_path_length")]
        executor = MigrationExecutor(connection)
        executor.migrate(rollback)
        notification = executor.loader.project_state(rollback).apps.get_model(
            "talent", "EnquiryNotification"
        )
        assert notification.objects.get(pk=20).available_at.year == 9999
        assert notification.objects.get(pk=1000).available_at.year != 9999
    finally:
        MigrationExecutor(connection).migrate(latest)


@pytest.mark.django_db
def test_live_environment_hold_is_preserved(settings, monkeypatch):
    settings.ENQUIRY_NOTIFICATION_EMAILS = ["ops@example.test"]
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    application = CareerApplication.objects.create(
        name="Synthetic", email="synthetic@example.test", phone="9999999999",
        resume="synthetic.pdf", original_filename="synthetic.pdf",
    )
    row = EnquiryNotification.objects.create(career_application=application, held=False)
    monkeypatch.setenv("ENQUIRY_NOTIFICATION_HOLD_IDS", str(row.pk))
    with patch("talent.enquiry_notifications.EmailMessage.send") as send:
        assert process_pending_notifications(allow_local_backend=True) == (0, 0)
    send.assert_not_called()
    row.refresh_from_db()
    assert row.sent_at is None


@pytest.mark.django_db
def test_invalid_environment_hold_fails_closed(settings, monkeypatch):
    settings.ENQUIRY_NOTIFICATION_EMAILS = ["ops@example.test"]
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    monkeypatch.setenv("ENQUIRY_NOTIFICATION_HOLD_IDS", "20,invalid")
    with patch("talent.enquiry_notifications.EmailMessage.send") as send:
        with pytest.raises(ValueError):
            process_pending_notifications(allow_local_backend=True)
    send.assert_not_called()
