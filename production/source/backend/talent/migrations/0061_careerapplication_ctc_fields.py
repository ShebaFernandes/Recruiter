from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('talent', '0060_alter_candidatestatus_options'),
    ]

    operations = [
        migrations.AddField(
            model_name='careerapplication',
            name='current_ctc',
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name='careerapplication',
            name='expected_ctc',
            field=models.CharField(blank=True, max_length=100),
        ),
    ]
