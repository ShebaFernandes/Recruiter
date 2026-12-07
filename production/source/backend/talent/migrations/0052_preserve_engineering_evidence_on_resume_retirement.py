from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("talent", "0051_candidate_company_context")]
    operations = [
        migrations.AlterField(model_name="engineeringsource", name="resume",
            field=models.ForeignKey(blank=True, null=True,
                on_delete=django.db.models.deletion.SET_NULL, to="talent.resume")),
        migrations.AlterField(model_name="engineeringassertion", name="extraction_job",
            field=models.ForeignKey(blank=True, null=True, related_name="assertions",
                on_delete=django.db.models.deletion.SET_NULL, to="talent.engineeringextractionjob")),
    ]
