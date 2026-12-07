from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("talent", "0061_careerapplication_ctc_fields")]
    operations = [
        migrations.AddField(
            model_name="candidateprofile",
            name="talent_network_role",
            field=models.CharField(blank=True, default="", db_default="", max_length=1000),
        ),
    ]
