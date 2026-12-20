"""Keep owner deletion safe on the retained pre-permission API during rollback.

Only new child-table FKs change. Actions match existing Django on_delete semantics;
no existing owner rows are updated and rollback never requires deleting audit tables.
"""

from django.db import migrations

RELATIONS = (
    ("ResumeAIRestriction", "candidate", "CASCADE"),
    ("ResumeAIRestriction", "career_application", "CASCADE"),
    ("ResumeAIRestriction", "recorded_by", "SET NULL"),
    ("ResumeServiceRequest", "resume", "CASCADE"),
    ("ResumeServiceRequest", "actor", "SET NULL"),
)


def configure(apps, schema_editor, reverse=False):
    if schema_editor.connection.vendor != "postgresql":
        return
    quote = schema_editor.quote_name
    with schema_editor.connection.cursor() as cursor:
        for model_name, field_name, action in RELATIONS:
            model = apps.get_model("talent", model_name)
            field = model._meta.get_field(field_name)
            table = model._meta.db_table
            target = field.remote_field.model._meta.db_table
            cursor.execute(
                """
                SELECT c.conname FROM pg_constraint c
                JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=ANY(c.conkey)
                WHERE c.contype='f' AND c.conrelid=%s::regclass AND a.attname=%s
            """,
                [table, field.column],
            )
            names = cursor.fetchall()
            if len(names) != 1:
                raise RuntimeError("Expected exactly one permission-table foreign key")
            name = names[0][0]
            cursor.execute(f"ALTER TABLE {quote(table)} DROP CONSTRAINT {quote(name)}")
            chosen = "NO ACTION" if reverse else action
            cursor.execute(
                f"ALTER TABLE {quote(table)} ADD CONSTRAINT {quote(name)} "
                f"FOREIGN KEY ({quote(field.column)}) REFERENCES {quote(target)} "
                f"({quote(field.target_field.column)}) ON DELETE {chosen} "
                "DEFERRABLE INITIALLY DEFERRED"
            )


def forwards(apps, schema_editor):
    configure(apps, schema_editor)


def backwards(apps, schema_editor):
    configure(apps, schema_editor, reverse=True)


class Migration(migrations.Migration):
    dependencies = [("talent", "0080_resume_service_request")]
    operations = [migrations.RunPython(forwards, backwards)]
