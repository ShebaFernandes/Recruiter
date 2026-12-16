from datetime import datetime, timezone
from django.db import migrations, models

HISTORICAL_IDS = [*range(20, 36), *range(41, 45), *range(49, 52), 53, 54, 57, 58, 59]

def hold_historical(apps, schema_editor):
    Notification = apps.get_model("talent", "EnquiryNotification")
    Notification.objects.using(schema_editor.connection.alias).filter(
        pk__in=HISTORICAL_IDS, sent_at__isnull=True
    ).update(held=True)

def keep_legacy_hold(apps, schema_editor):
    Notification = apps.get_model("talent", "EnquiryNotification")
    Notification.objects.using(schema_editor.connection.alias).filter(
        pk__in=HISTORICAL_IDS, sent_at__isnull=True, held=True
    ).update(available_at=datetime(9999, 1, 1, tzinfo=timezone.utc))

class Migration(migrations.Migration):
    dependencies = [("talent", "0075_resume_storage_path_length")]
    operations = [
        migrations.AddField(model_name="enquirynotification", name="held",
                            field=models.BooleanField(default=False, db_default=False, db_index=True)),
        migrations.RunPython(hold_historical, keep_legacy_hold),
    ]
