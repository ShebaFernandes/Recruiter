"""Recruiter section grants apply to navigation, direct admin URLs, and record queries."""

from functools import wraps
from types import MethodType

from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse

from .models import (
    CandidateProfile,
    OpportunityApplication,
    Resume,
    StaffMembership,
    WorkExperience,
)

SECTION_LABELS = {
    "candidates": "Candidates",
    "careers": "Career applications",
    "company": "Company Enquiries",
    "layoffs": "Employee Layoff Support Enquiries",
}
CANDIDATE_PERMISSIONS = {
    "view_candidateprofile",
    "change_candidateprofile",
    "view_workexperience",
    "view_resume",
    "download_candidate_resume",
}
SECTION_PERMISSIONS = {
    "candidates": CANDIDATE_PERMISSIONS
    | {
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
ALL_PERMISSIONS = set().union(*SECTION_PERMISSIONS.values())


def can_import_candidates(user):
    """Candidates section access includes importing; always recheck current grants."""
    from django.contrib.auth.models import User

    if (not user.is_authenticated or not user.pk
            or not user.is_active or not user.is_staff):
        return False
    fresh = User.objects.filter(pk=user.pk, is_active=True, is_staff=True).first()
    if fresh is None:
        return False
    if fresh.is_superuser:
        return True
    membership = StaffMembership.objects.filter(user=fresh, role="member").first()
    return bool(
        membership and "candidates" in membership.sections
        and fresh.has_perm("talent.view_candidateprofile")
        and fresh.has_perm("talent.download_candidate_resume")
    )


def allowed_sections(user):
    if not user.is_authenticated:
        return set()
    if user.is_superuser:
        return None
    membership = StaffMembership.objects.filter(user=user).first()
    if membership is None or membership.role == "admin":
        return None
    return set(membership.sections)


def candidate_scope(user, queryset):
    if not user.is_superuser:
        queryset = queryset.filter(profile_status="submitted")
    sections = allowed_sections(user)
    if sections is None or "candidates" in sections:
        return queryset
    return queryset.none()


def section_for_model(name):
    return {
        "CandidateProfile": "candidates",
        "TalentNetworkCandidates": "candidates",
        "ListedJobCandidates": "candidates",
        "CareerApplication": "careers",
        "HiringEnquiry": "company",
        "EmployeeTransitionEnquiry": "layoffs",
        "OpportunityApplication": "candidates",
        "OpportunityCatalog": "candidates",
    }.get(name)


def request_allowed(request):
    sections = allowed_sections(request.user)
    if sections is None:
        return True
    path = request.path.removeprefix("/admin/")
    if path in {
        "", "talent/", "team/", "account/", "logout/",
        "password_change/", "password_change/done/",
    }:
        return True
    if path.startswith("candidate-import/"):
        return can_import_candidates(request.user)
    if path == "opportunities/":
        return "candidates" in sections
    model = path.split("/")[1] if path.startswith("talent/") else ""
    if model in {"candidateprofile", "resume", "workexperience"}:
        return "candidates" in sections
    section = {
        "careerapplication": "careers",
        "opportunityapplication": "candidates",
        "hiringenquiry": "company",
        "employeetransitionenquiry": "layoffs",
    }.get(model)
    return section in sections


def install_section_guards(site):
    original_index = site.index

    def index(self, request, extra_context=None):
        if request.GET.get("overview") != "1":
            sections = allowed_sections(request.user)
            for section, model_name in (
                ("candidates", "candidateprofile"),
                ("careers", "careerapplication"),
                ("company", "hiringenquiry"),
                ("layoffs", "employeetransitionenquiry"),
            ):
                if (sections is None or section in sections) and request.user.has_perm(
                    "talent.view_" + model_name
                ):
                    return redirect(reverse("admin:talent_" + model_name + "_changelist"))
            from .staff_team import has_team_access

            if has_team_access(request.user):
                return redirect("admin:enter_team")
        return original_index(request, extra_context=extra_context)

    original_app_index = site.app_index

    def app_index(self, request, app_label, extra_context=None):
        if app_label == "talent":
            return index(self, request, extra_context=extra_context)
        return original_app_index(request, app_label, extra_context=extra_context)

    site.app_index = MethodType(app_index, site)
    site.index = MethodType(index, site)
    original_view = site.admin_view
    original_list = site.get_app_list

    def admin_view(view, cacheable=False):
        @wraps(view)
        def guarded(request, *args, **kwargs):
            if request.user.is_authenticated and request.user.is_staff:
                if not request_allowed(request):
                    raise PermissionDenied
            return view(request, *args, **kwargs)

        return original_view(guarded, cacheable=cacheable)

    def app_list(self, request, app_label=None):
        apps = original_list(request, app_label)
        sections = allowed_sections(request.user)
        result = []
        for app in apps:
            models = [
                model
                for model in app["models"]
                if (
                    model["object_name"] not in {"TalentNetworkCandidates", "ListedJobCandidates"}
                    and (
                        sections is None
                        or section_for_model(model["object_name"]) in sections
                        or (model["object_name"] == "Resume" and "candidates" in sections)
                    )
                )
            ]
            if models:
                result.append({**app, "models": models})
        return result

    site.admin_view = admin_view
    site.get_app_list = MethodType(app_list, site)
    for model in (CandidateProfile, Resume, WorkExperience, OpportunityApplication):
        model_admin = site._registry[model]
        original_queryset = model_admin.get_queryset

        def scoped(self, request, original=original_queryset, target=model):
            queryset = original(request)
            if target == CandidateProfile:
                return candidate_scope(request.user, queryset)
            profiles = candidate_scope(request.user, CandidateProfile.objects.all())
            return queryset.filter(candidate_id__in=profiles.values("pk"))

        model_admin.get_queryset = MethodType(scoped, model_admin)
