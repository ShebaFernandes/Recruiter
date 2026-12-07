from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("talent", "0050_candidate_experience_provenance")]
    operations = [
        migrations.AddField(model_name="candidateprofile", name="company_type",
                            field=models.CharField(max_length=30, blank=True)),
        migrations.AddField(model_name="candidateprofile", name="industry",
                            field=models.CharField(max_length=180, blank=True)),
    ]
