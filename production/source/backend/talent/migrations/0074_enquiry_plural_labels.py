from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("talent", "0073_career_application_details")]
    operations = [
        migrations.AlterModelOptions(name="employeetransitionenquiry", options={
            "ordering": ["-created_at"],
            "verbose_name_plural": "employee transition enquiries",
            "permissions": [("download_employee_list", "Download private impacted employee lists")],
        }),
        migrations.AlterModelOptions(name="hiringenquiry", options={
            "ordering": ["-created_at"],
            "verbose_name_plural": "hiring enquiries",
            "permissions": [("download_hiring_attachment", "Download private company attachments")],
        }),
    ]
