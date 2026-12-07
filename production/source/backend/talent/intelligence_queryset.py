"""Safe scalar pushdown; unknown fields survive for the verification group."""

from django.db.models import Q


def apply_profile_constraints(queryset, criteria):
    for key, field, lookup in [
        ("location", "location", "iexact"),
        ("role", "headline", "icontains"),
        ("company", "current_company", "icontains"),
        ("industry", "industry", "icontains"),
        ("employment_type", "employment_type", "icontains"),
    ]:
        wanted = criteria.get(key)
        if wanted:
            queryset = queryset.filter(Q(**{field + "__" + lookup: wanted}) | Q(**{field: ""})
                | Q(**{field + "__regex": r"[^ -~]"}))
    for key, field in [
        ("max_salary_lpa", "expected_salary_lpa"),
        ("max_current_salary_lpa", "current_salary_lpa"),
        ("notice_period_days", "notice_period_days"),
    ]:
        wanted = criteria.get(key)
        if wanted is not None:
            queryset = queryset.filter(
                Q(**{field + "__lte": wanted}) | Q(**{field + "__isnull": True})
            )
    company_type = criteria.get("company_type")
    if company_type:
        values = [company_type, ""] + (["both"] if company_type in {"product", "services"} else [])
        queryset = queryset.filter(company_type__in=values)
    return queryset
