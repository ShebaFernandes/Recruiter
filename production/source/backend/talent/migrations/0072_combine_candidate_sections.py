from django.db import migrations


def merge_candidate_access(apps, schema_editor):
    Membership = apps.get_model("talent", "StaffMembership")
    Permission = apps.get_model("auth", "Permission")
    bundles = {
        "candidates": {
            "view_candidateprofile",
            "change_candidateprofile",
            "view_workexperience",
            "view_resume",
            "download_candidate_resume",
            "view_opportunityapplication",
            "change_opportunityapplication",
        },
        "careers": {"view_careerapplication", "change_careerapplication", "download_career_resume"},
        "company": {"view_hiringenquiry", "change_hiringenquiry", "download_hiring_attachment"},
        "layoffs": {
            "view_employeetransitionenquiry",
            "change_employeetransitionenquiry",
            "download_employee_list",
        },
    }
    for membership in Membership.objects.all().select_related("user"):
        sections = set(membership.sections)
        if sections & {"all_candidates", "network", "listed"}:
            sections.add("candidates")
        sections -= {"all_candidates", "network", "listed"}
        membership.sections = sorted(sections)
        membership.save(update_fields=["sections"])
        if membership.role == "member":
            names = set().union(*(bundles.get(key, set()) for key in sections))
            membership.user.user_permissions.set(
                Permission.objects.filter(
                    content_type__app_label="talent",
                    codename__in=names,
                )
            )


class Migration(migrations.Migration):
    dependencies = [("talent", "0071_staff_sections")]
    operations = [migrations.RunPython(merge_candidate_access, migrations.RunPython.noop)]
