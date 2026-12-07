from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("talent", "0055_recruiter_interaction_history")]
    operations = [
        migrations.AlterField(model_name="candidateprofile", name="experience_provenance",
            field=models.CharField(max_length=30, default="unknown", db_default="unknown")),
        migrations.AlterField(model_name="candidateprofile", name="company_type",
            field=models.CharField(max_length=30, blank=True, default="", db_default="")),
        migrations.AlterField(model_name="candidateprofile", name="industry",
            field=models.CharField(max_length=180, blank=True, default="", db_default="")),
    ]
