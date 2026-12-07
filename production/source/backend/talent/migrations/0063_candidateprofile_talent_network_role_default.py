from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("talent", "0062_candidateprofile_talent_network_role")]
    operations = [
        # Also repairs local databases where the unreleased 0062 was applied earlier.
        migrations.AlterField(
            model_name="candidateprofile",
            name="talent_network_role",
            field=models.CharField(blank=True, default="", db_default="", max_length=1000),
        ),
    ]
