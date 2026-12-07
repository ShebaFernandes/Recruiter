# Add career-application notifications to the retryable enquiry alert queue.

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('talent', '0058_admin_review_workspace'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='enquirynotification',
            name='one_enquiry_per_notification',
        ),
        migrations.AddField(
            model_name='enquirynotification',
            name='career_application',
            field=models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='alert', to='talent.careerapplication'),
        ),
        migrations.AddConstraint(
            model_name='enquirynotification',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('career_application__isnull', True), ('hiring_enquiry__isnull', False), ('transition_enquiry__isnull', True)), models.Q(('career_application__isnull', True), ('hiring_enquiry__isnull', True), ('transition_enquiry__isnull', False)), models.Q(('career_application__isnull', False), ('hiring_enquiry__isnull', True), ('transition_enquiry__isnull', True)), _connector='OR'), name='one_enquiry_per_notification'),
        ),
    ]
