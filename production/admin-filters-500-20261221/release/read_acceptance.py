"""Read-only live acceptance for Admin filters and 500-row candidate pages."""
import json
import os
import time

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django

django.setup()

from django.contrib import admin
from django.contrib.auth.models import User
from django.db import connection, transaction
from django.db.models import Q
from django.test import RequestFactory
from django.urls import reverse
from talent.models import CandidateProfile, CareerApplication


def listing(model, parameters=None):
    url = reverse(f"admin:talent_{model._meta.model_name}_changelist")
    request = RequestFactory().get(url, data=parameters or {})
    request.user = owner
    changelist = admin.site._registry[model].get_changelist_instance(request)
    started = time.monotonic()
    rows = list(changelist.result_list)
    return changelist, rows, round(time.monotonic() - started, 3)


with transaction.atomic():
    with connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    owner = User.objects.filter(is_superuser=True, is_active=True).first()
    assert owner is not None
    total = CandidateProfile.objects.count()
    submitted = CandidateProfile.objects.filter(profile_status="submitted").count()
    baseline, first, first_seconds = listing(CandidateProfile)
    assert baseline.result_count == total
    assert len(first) == min(total, 500)
    assert len({row.pk for row in first}) == len(first)
    assert baseline.paginator.num_pages == max(1, (total + 499) // 500)
    filtered, submitted_rows, filtered_seconds = listing(
        CandidateProfile, {"profile_status__exact": "submitted"},
    )
    assert filtered.result_count == submitted
    assert len(submitted_rows) == min(submitted, 500)
    if submitted > 500:
        second_page, second_rows, _ = listing(
            CandidateProfile, {"profile_status__exact": "submitted", "p": "1"},
        )
        assert second_page.result_count == submitted
        assert not ({row.pk for row in submitted_rows} & {row.pk for row in second_rows})
    else:
        second_rows = []
    # Select a saved full-list skill, including candidates beyond the first page.
    profile = CandidateProfile.objects.filter(
        profile_status="submitted", skills__0__isnull=False,
    ).order_by("pk").last()
    skill_count = None
    if profile and isinstance(profile.skills, list) and profile.skills:
        skill = next((value for value in profile.skills if isinstance(value, str) and value.strip()), None)
        if skill:
            skill_list, _, _ = listing(CandidateProfile, {
                "profile_status__exact": "submitted", "skill_terms": skill,
            })
            assert skill_list.result_count >= 1
            assert skill_list.queryset.filter(pk=profile.pk).exists()
            skill_count = skill_list.result_count
    career_admin = admin.site._registry[CareerApplication]
    role_request = RequestFactory().get(reverse("admin:talent_careerapplication_changelist"))
    role_request.user = owner
    roles = career_admin.available_roles(role_request)
    assert roles
    career_base, career_rows, _ = listing(CareerApplication)
    assert career_base.result_count == CareerApplication.objects.count()
    role = sorted(roles.values(), key=lambda item: item["label"].casefold())[0]
    selected, selected_rows, _ = listing(CareerApplication, {"role_term": role["label"]})
    assert selected.result_count == CareerApplication.objects.filter(
        Q(position__in=role["positions"])
        | Q(headline__in=role["headlines"])
    ).count()
    assert len(selected_rows) == min(selected.result_count, 50)
    print(json.dumps({
        "database_writes": 0,
        "candidate_total": total,
        "submitted_total": submitted,
        "unfiltered_first_page": len(first),
        "submitted_first_page": len(submitted_rows),
        "submitted_second_page": len(second_rows),
        "unfiltered_page_seconds": first_seconds,
        "submitted_page_seconds": filtered_seconds,
        "full_skill_match_count": skill_count,
        "career_applications": career_base.result_count,
        "career_role_options": len(roles),
        "selected_role_matches": selected.result_count,
    }))
