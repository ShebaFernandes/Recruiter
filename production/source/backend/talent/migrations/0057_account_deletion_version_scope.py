from django.db import migrations, models


def preserve_existing_ledger(apps, schema_editor):
    source = apps.get_model("talent", "DeletionRequest")
    target = apps.get_model("talent", "DeletedAccountTombstone")
    for row in source.objects.using(schema_editor.connection.alias).exclude(
        account_deleted_at=None,
    ).iterator():
        target.objects.using(schema_editor.connection.alias).get_or_create(
            subject_user_id=row.subject_user_id, subject_joined_at=row.subject_joined_at,
        )


class Migration(migrations.Migration):
    dependencies = [("talent", "0056_profile_database_defaults")]

    operations = [
        migrations.CreateModel(
            name="AccountRecoveryGuard",
            fields=[
                ("id", models.PositiveSmallIntegerField(
                    primary_key=True, default=1, editable=False, serialize=False,
                )),
                ("quarantined", models.BooleanField(default=True)),
            ],
        ),
        migrations.CreateModel(
            name="DeletedAccountTombstone",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("subject_user_id", models.PositiveBigIntegerField()),
                ("subject_joined_at", models.DateTimeField()),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=["subject_user_id", "subject_joined_at"], name="unique_deleted_identity",
            )]},
        ),
        migrations.RunPython(preserve_existing_ledger, migrations.RunPython.noop),
        migrations.AddField(
            model_name="deletionrequest", name="purge_storage_versions",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="filecleanupjob", name="purge_versions",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="deletionrequest", name="storage_verification_attempted_at",
            field=models.DateTimeField(null=True, blank=True),
        ),
    ]
