from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('talent', '0074_enquiry_plural_labels')]

    operations = [
        migrations.AlterField(
            model_name='resume', name='file',
            field=models.FileField(max_length=512, upload_to='quarantine/%Y/%m/'),
        ),
    ]
