from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("talent", "0049_engineering_project_checkpoint")]
    operations = [migrations.AddField(
        model_name="candidateprofile", name="experience_provenance",
        field=models.CharField(default="unknown", max_length=30),
    )]
