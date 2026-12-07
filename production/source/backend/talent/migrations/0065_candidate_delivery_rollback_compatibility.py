"""Keep old 0063 account/application deletion compatible with new private records."""

import re

from django.db import migrations
from django.db.migrations.exceptions import IrreversibleError

TABLES = (
    "talent_candidaterolewatch",
    "talent_candidatejobemail",
    "talent_candidaterolealert",
    "talent_candidatesubmissionreceipt",
)
PARENTS = ("talent_candidateprofile", "talent_careerapplication", "talent_opportunityapplication")


def deletion_policy(schema_editor, cascade):
    if schema_editor.connection.vendor != "postgresql":
        raise RuntimeError("Candidate production releases require PostgreSQL.")
    changed = 0
    with schema_editor.connection.cursor() as cursor:
        for table in TABLES:
            cursor.execute(
                """
                SELECT c.conname, pg_get_constraintdef(c.oid)
                FROM pg_constraint c JOIN pg_class parent ON parent.oid=c.confrelid
                WHERE c.contype='f' AND c.conrelid=to_regclass(%s)
                  AND parent.relname IN (%s,%s,%s)
                ORDER BY c.conname
            """,
                [table, *PARENTS],
            )
            for name, definition in cursor.fetchall():
                definition = re.sub(
                    r" ON DELETE (?:NO ACTION|RESTRICT|CASCADE|SET NULL)", "", definition
                )
                if cascade:
                    if " DEFERRABLE" in definition:
                        definition = definition.replace(
                            " DEFERRABLE", " ON DELETE CASCADE DEFERRABLE", 1
                        )
                    else:
                        definition += " ON DELETE CASCADE"
                quote = schema_editor.quote_name
                schema_editor.execute(
                    f"ALTER TABLE {quote(table)} DROP CONSTRAINT {quote(name)}, "
                    f"ADD CONSTRAINT {quote(name)} {definition}"
                )
                changed += 1
    if changed != 6:
        raise RuntimeError("Expected exactly six new candidate-delivery ownership constraints.")


def forward(apps, schema_editor):
    deletion_policy(schema_editor, True)


def backward(apps, schema_editor):
    for name in (
        "CandidateRoleWatch",
        "CandidateRoleAlert",
        "CandidateJobEmail",
        "CandidateSubmissionReceipt",
    ):
        if apps.get_model("talent", name).objects.using(schema_editor.connection.alias).exists():
            raise IrreversibleError(
                "Keep candidate consent and delivery history; roll back code only."
            )
    deletion_policy(schema_editor, False)


class Migration(migrations.Migration):
    dependencies = [("talent", "0064_candidate_opportunities_delivery")]
    operations = [migrations.RunPython(forward, backward)]
