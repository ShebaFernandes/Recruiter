from django.db import migrations, models


def configure_access(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    Membership = apps.get_model("talent", "StaffMembership")
    for group in Group.objects.filter(name="ENTER Workspace Member"):
        group.permissions.clear()
    for membership in Membership.objects.filter(role="member").select_related("user"):
        membership.user.user_permissions.clear()
    permissions = Permission.objects.filter(
        content_type__app_label="talent",
        codename__in=[
            "change_candidateprofile",
            "change_careerapplication",
            "change_employeetransitionenquiry",
            "change_hiringenquiry",
            "change_opportunityapplication",
            "download_candidate_resume",
            "download_career_resume",
            "download_employee_list",
            "download_hiring_attachment",
            "view_candidateprofile",
            "view_careerapplication",
            "view_employeetransitionenquiry",
            "view_hiringenquiry",
            "view_opportunityapplication",
            "view_resume",
            "view_workexperience",
        ],
    )
    for group in Group.objects.filter(name="ENTER Workspace Admin"):
        group.permissions.set(permissions)


class Migration(migrations.Migration):
    dependencies = [("talent", "0070_staff_membership")]
    operations = [
        migrations.AddField(
            model_name="staffmembership",
            name="sections",
            field=models.JSONField(default=list, blank=True),
        ),
        migrations.RunPython(configure_access, migrations.RunPython.noop),
    ]
