from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("talent", "0072_combine_candidate_sections")]
    operations = [
        migrations.AddField(model_name="careerapplication", name="current_company", field=models.CharField(max_length=180, blank=True, default="", db_default="")),
        migrations.AddField(model_name="careerapplication", name="current_location", field=models.CharField(max_length=120, blank=True, default="", db_default="")),
        migrations.AddField(model_name="careerapplication", name="total_experience", field=models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)),
        migrations.AddField(model_name="careerapplication", name="notice_period_days", field=models.PositiveSmallIntegerField(null=True, blank=True)),
    ]
