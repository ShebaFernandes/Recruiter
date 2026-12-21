"""Permission-scoped business review. Never edit candidate consent or run cleanup here."""

import json
from types import MethodType

from django.contrib import admin
from django.contrib.admin.models import CHANGE, LogEntry
from django.core.exceptions import PermissionDenied
from django.db.models import Exists, OuterRef, Prefetch, Subquery
from django.db.models.functions import Coalesce
from django.http import FileResponse, Http404, HttpResponse, HttpResponseRedirect
from django.template.loader import render_to_string
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import formats, timezone
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_GET

from . import models
from .admin import (
    CareerApplicationAdmin as OriginalCareerAdmin,
)
from .admin import (
    EmployeeTransitionEnquiryAdmin as OriginalTransitionAdmin,
)
from .admin import (
    HiringEnquiryAdmin as OriginalHiringAdmin,
)
from .admin import (
    OpportunityApplicationAdmin as OriginalApplicationAdmin,
)
from .admin_compact_columns import compact_column
from .admin_email_copy import EmailCopyAdminMixin
from .admin_resume_columns import resume_column_values
from .admin_resume_extraction import ExtractionReviewAdminMixin
from .admin_role_chips import role_chip_context
from .admin_sheet_editing import SpreadsheetEditingMixin
from .candidate_admin_filters import (
    SIDEBAR_FILTER_KEYS,
    CandidateChangeList,
    CandidateFilterForm,
    CareerApplicationFilterForm,
    applied_filter_chips,
    career_role_catalog,
    career_role_label,
)
from .contact_fields import display_lpa
from .employment_reconciliation import trusted_rows
from .serializers import CandidateProfileSerializer
from .staff_sections import candidate_scope


def permitted(request, model, action="view"):
    opts = model._meta
    return request.user.has_perm(f"{opts.app_label}.{action}_{opts.model_name}")


def record_access(request, obj):
    # Deliberately omit names, notes, filenames, object keys and document contents.
    LogEntry.objects.log_actions(
        user_id=request.user.pk,
        queryset=type(obj).objects.filter(pk=obj.pk),
        action_flag=CHANGE,
        change_message="Authorized private attachment accessed.",
    )


def attachment_response(request, obj, field, filename, *, preview=False):
    try:
        handle = field.open("rb")
    except FileNotFoundError:
        raise Http404("Attachment unavailable") from None
    except Exception:
        # Storage/provider errors must not leak keys, credentials or document contents.
        return HttpResponse("Attachment temporarily unavailable.", status=503)
    if preview:
        if handle.read(5) != b"%PDF-":
            handle.close()
            raise Http404("PDF preview unavailable")
        handle.seek(0)
    record_access(request, obj)
    response = FileResponse(
        handle, as_attachment=not preview, filename=filename,
        content_type="application/pdf" if preview else None,
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


class ImmutableAdmin(admin.ModelAdmin):
    change_form_template = "admin/enter/change_form.html"
    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def history_view(self, request, object_id, extra_context=None):
        if not request.user.is_superuser:
            raise PermissionDenied
        return super().history_view(request, object_id, extra_context)


class GoogleLinkedFilter(admin.SimpleListFilter):
    title = "Google account linked"
    parameter_name = "google_linked"

    def lookups(self, request, model_admin):
        return (("yes", "Yes"), ("no", "No"))

    def queryset(self, request, queryset):
        linked = models.ExternalIdentity.objects.filter(
            user_id=OuterRef("user_id"), provider="google"
        )
        if self.value() in {"yes", "no"}:
            return queryset.annotate(has_google=Exists(linked)).filter(
                has_google=self.value() == "yes"
            )
        return queryset


class JourneyInline(admin.TabularInline):
    model = models.WorkExperience
    fields = ("company", "role", "start_date", "end_date", "is_current")
    verbose_name_plural = "Work history"
    readonly_fields = fields
    extra = 0
    can_delete = False
    show_change_link = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class CompactListAdminMixin:
    """Keep list pages small; detail views still load the complete stored record."""

    list_per_page = 25
    show_full_result_count = False

    def is_list_request(self, request):
        return request.path_info == reverse(
            f"admin:{self.opts.app_label}_{self.opts.model_name}_changelist"
        )


class CandidateApplicationPathFilter(admin.SimpleListFilter):
    title = "Application path"
    parameter_name = "application_path"

    def lookups(self, request, model_admin):
        return (
            ("network", "Opportunities not listed"),
            ("opportunity", "Applied to a listed opportunity"),
        )

    def queryset(self, request, queryset):
        if self.value() == "network":
            return queryset.exclude(talent_network_role="")
        if self.value() == "opportunity":
            return queryset.filter(Exists(models.OpportunityApplication.objects.filter(
                candidate_id=OuterRef("pk"),
            )))
        return queryset


class CandidateAdmin(
    ExtractionReviewAdminMixin,
    EmailCopyAdminMixin,
    SpreadsheetEditingMixin,
    CompactListAdminMixin,
    ImmutableAdmin,
):
    list_per_page = 500
    list_max_show_all = 500
    empty_value_display = ""
    list_editable = ("recruiter_comments", "change_reason", "screening_status")
    change_list_template = "admin/enter/candidate_change_list.html"

    def has_change_permission(self, request, obj=None):
        return admin.ModelAdmin.has_change_permission(self, request, obj)

    def get_changelist_formset(self, request, **kwargs):
        from django import forms
        kwargs["widgets"] = {
            "recruiter_comments": forms.Textarea(attrs={"rows": 2, "cols": 24}),
            "change_reason": forms.Textarea(attrs={"rows": 2, "cols": 24}),
        }
        return super().get_changelist_formset(request, **kwargs)


    def get_urls(self):
        return [path("<int:object_id>/resumes/",
                     self.admin_site.admin_view(require_GET(self.resumes_view)),
                     name="talent_candidateprofile_resumes")] + super().get_urls()

    @admin.display(description="Full name", ordering="full_name")
    def resume_name(self, obj):
        return format_html('<a href="{}?open=1" target="_blank" rel="noopener">{}</a>',
                           reverse("admin:talent_candidateprofile_resumes", args=[obj.pk]),
                           obj.full_name or "Unnamed candidate")

    def resumes_view(self, request, object_id):
        obj = self.get_object(request, str(object_id))
        if obj is None:
            raise Http404
        if not self.has_view_permission(request, obj):
            raise PermissionDenied
        if not (permitted(request, models.Resume)
                and request.user.has_perm("talent.download_candidate_resume")):
            raise PermissionDenied
        resume_admin = self.admin_site._registry[models.Resume]
        available = []
        for resume in obj.resumes.order_by("-uploaded_at", "-pk"):
            try:
                available.append(resume_admin.authorized_resume(request, str(resume.pk)))
            except (Http404, PermissionDenied):
                continue
        if request.GET.get("open") == "1":
            if not available:
                return HttpResponse("No available resume for this candidate.", status=404)
            return HttpResponseRedirect(reverse(
                "admin:talent_resume_private", args=[available[0].pk]
            ) + "?preview=1")
        context = {**self.admin_site.each_context(request), "candidate": obj,
                   "title": "Candidate resumes",
                   "latest_resume": available[0] if available else None,
                   "older_resumes": available[1:], "opts": self.opts}
        template = ("admin/enter/candidate_resumes_panel.html" if request.GET.get("panel") == "1"
                    else "admin/enter/candidate_resumes.html")
        response = TemplateResponse(request, template, context)
        response["Cache-Control"] = "private, no-store"
        return response

    def get_changelist(self, request, **kwargs):
        return CandidateChangeList

    def changelist_view(self, request, extra_context=None):
        from .staff_sections import can_import_candidates

        form = CandidateFilterForm(request.GET)
        form.is_valid()
        preserved = [(key, value) for key, values in request.GET.lists()
                     if key not in ("skill_terms", "min_years", "max_years", "p", "e")
                     for value in values]
        context = {
            **(extra_context or {}), **role_chip_context(request), "candidate_filters": form,
            "can_import_candidates": can_import_candidates(request.user),
            "candidate_filter_preserved": preserved,
            "candidate_filter_clear": request.path,
            "candidate_sidebar_preserved": [
                (k, v) for k, values in request.GET.lists() for v in values
                if k not in (*SIDEBAR_FILTER_KEYS, "p", "e")
            ],
            "candidate_applied_chips": applied_filter_chips(request.GET),
            "candidate_sidebar_filters": CandidateFilterForm(request.GET, auto_id="sidebar_%s"),
        }
        response = super().changelist_view(request, extra_context=context)
        if getattr(response, "context_data", None) and "cl" in response.context_data:
            for obj in response.context_data["cl"].result_list:
                obj._admin_visible_preferences = (
                    obj.career_preferences
                    if request.user.has_perm("talent.view_private_career_preferences")
                    else CandidateProfileSerializer().get_search_preferences(obj)
                )
        return response

    @admin.display(description="What is the most meaningful thing you've built? (optional)")
    def meaningful_work_answer(self, obj):
        if not obj.meaningful_work.strip():
            return ""
        return format_html('<div style="white-space:pre-wrap">{}</div>', obj.meaningful_work)

    @admin.display(description="Application path")
    def application_path(self, obj):
        paths = []
        if obj.talent_network_role:
            paths.append("Opportunities not listed")
        if obj.latest_applied_opportunity:
            paths.append("Applied to a listed opportunity")
        return " / ".join(paths) or "No recorded application path"

    @admin.display(description="Job the candidate is looking for")
    def network_job(self, obj):
        if obj.talent_network_role.strip() in ("", "Not specified"):
            return "—"
        return obj.talent_network_role

    @admin.display(description="Jobs applied for")
    def applied_jobs(self, obj):
        return format_html_join(
            "", "<div>{}</div>",
            [(catalog_title(row.opportunity_id),) for row in obj.admin_applications],
        ) or ""

    @admin.display(description="Job applied for (latest)")
    def latest_opportunity(self, obj):
        if obj.latest_applied_opportunity:
            return catalog_title(obj.latest_applied_opportunity)
        return "No application yet"

    @admin.display(description="Current CTC", ordering="current_salary_lpa")
    def current_ctc_display(self, obj):
        return display_lpa(obj.current_salary_lpa) if obj.current_salary_lpa is not None else ""

    @admin.display(description="Expected CTC", ordering="expected_salary_lpa")
    def expected_ctc_display(self, obj):
        return display_lpa(obj.expected_salary_lpa) if obj.expected_salary_lpa is not None else ""

    change_form_template = "admin/enter/candidate_change_form.html"
    list_display = (
        "resume_name", "profile_links", "company_display", "designation_display",
        "application_locations", "experience_display", "current_ctc_display",
        "expected_ctc_display", "notice_display",
        "skills_display", "education_display",
        "profile_status", "submission_or_import_date", "latest_opportunity",
        "recruiter_comments", "change_reason", "screening_status",
    )
    def get_list_display(self, request):
        columns = list(super().get_list_display(request))
        if not request.user.is_superuser:
            columns.remove("profile_status")
            columns.remove("submission_or_import_date")
        application_path = (
            request.GET.get("application_type") or request.GET.get("application_path")
        )
        if application_path == "opportunity":
            columns.insert(columns.index("profile_links") + 1, "applied_jobs")
        elif application_path == "network":
            columns.insert(columns.index("notice_display") + 1, "work_preferences_display")
        if request.user.has_perm("talent.view_private_career_preferences"):
            columns.append("meaningful_work_answer")
        return tuple(columns)

    list_display_links = None
    list_filter = (
        "profile_status",
        "visibility",
        "user__is_active",
        "email_verified_at",
        "submitted_at",
        GoogleLinkedFilter,
        CandidateApplicationPathFilter,
    )
    def get_list_filter(self, request):
        filters = super().get_list_filter(request)
        return filters if request.user.is_superuser else tuple(
            item for item in filters if item not in {"profile_status", "submitted_at"}
        )

    search_fields = (
        "=id", "=user__id", "full_name", "email", "user__email", "phone", "headline",
        "talent_network_role", "skills", "location",
    )
    list_select_related = ("user",)
    ordering = ("-profile_updated_at", "-pk")
    inlines = ()

    @staticmethod
    def filled(value):
        return (value not in (None, "", [], {})
                and not (isinstance(value, str) and not value.strip()))

    @staticmethod
    def readable(value):
        if isinstance(value, bool):
            return "Yes" if value else "No"
        if isinstance(value, list):
            return ", ".join(str(item) for item in value)
        return str(value)

    @admin.display(description="Profiles")
    def profile_links(self, obj):
        icons = {
            "email": ('<svg viewBox="0 0 24 24" aria-hidden="true">'
                      '<rect x="3" y="5" width="18" height="14" rx="2"/>'
                      '<path d="m3 6 9 7 9-7"/></svg>'),
            "phone": ('<svg viewBox="0 0 24 24" aria-hidden="true">'
                      '<path d="M7 3H4a1 1 0 0 0-1 1c0 9.4 7.6 17 17 17a1 1 0 0 0 1-1'
                      'v-3l-5-2-2 2a14 14 0 0 1-7-7l2-2-2-5Z"/></svg>'),
            "linkedin": '<span class="enter-linkedin-mark" aria-hidden="true">in</span>',
            "github": ('<svg viewBox="0 0 24 24" aria-hidden="true">'
                       '<path style="fill:currentColor;stroke:none" d="'
                       'M12 .8a11.2 11.2 0 0 0-3.54 21.83c.56.1.76-.24.76-.54v-2.1c-3.12.68-3.'
                       '78-1.32-3.78-1.32-.51-1.3-1.24-1.64-1.24-1.64-1.02-.7.08-.68.08-.68 1.'
                       '13.08 1.73 1.16 1.73 1.16 1 1.73 2.63 1.23 3.27.94.1-.73.39-1.23.71-1.'
                       '51-2.49-.28-5.1-1.24-5.1-5.54 0-1.22.44-2.22 1.16-3-.12-.28-.5-1.42.11'
                       '-2.96 0 0 .94-.3 3.08 1.15A10.72 10.72 0 0 1 12 6.2c.95 0 1.9.13 2.8.3'
                       '8 2.14-1.45 3.08-1.15 3.08-1.15.61 1.54.23 2.68.11 2.96.72.78 1.15 1.7'
                       '8 1.15 3 0 4.32-2.62 5.26-5.12 5.54.4.35.76 1.03.76 2.08v3.08c0 .3.2.6'
                       '5.77.54A11.2 11.2 0 0 0 12 .8Z'
                       '"/></svg>'),
        }
        links = []
        if obj.email:
            links.append(("mailto:" + obj.email, "Email: " + obj.email, "email"))
        if obj.phone:
            links.append(("tel:" + obj.phone, "Phone: " + obj.phone, "phone"))
        for field, label, icon in (("linkedin_url", "LinkedIn", "linkedin"),
                                   ("github_url", "GitHub", "github")):
            value = getattr(obj, field)
            if value and value.lower().startswith(("https://", "http://")):
                links.append((value, label + ": " + value, icon))
        return format_html('<div class="enter-profile-links">{}</div>', format_html_join(
            "", '<a href="{}" title="{}" aria-label="{}" target="_blank" rel="noopener">{}</a>',
            [(url, label, label, mark_safe(icons[icon]))
             for url, label, icon in links],
        )) if links else "—"

    @staticmethod
    def resume_value(obj, field):
        if not hasattr(obj, '_admin_resume_columns'):
            resumes = getattr(obj, 'admin_column_resumes', [])
            obj._admin_resume_columns = resume_column_values(obj, resumes[0] if resumes else None)
        return getattr(obj, field) or obj._admin_resume_columns.get(field)

    @admin.display(description="Current company", ordering="current_company")
    def company_display(self, obj):
        return self.resume_value(obj, 'current_company') or ""

    @admin.display(description="Current designation", ordering="headline")
    def designation_display(self, obj):
        return self.resume_value(obj, 'headline') or ""

    @admin.display(description="Email", ordering="email")
    def contact_email(self, obj):
        return obj.email or ""

    @admin.display(description="Current location", ordering="location")
    def application_locations(self, obj):
        return obj.location or ""

    @admin.display(description="Total experience", ordering="total_experience")
    def experience_display(self, obj):
        years = obj.known_total_experience
        if years is None:
            return ""
        value = format(years, "f")
        return f"{value.rstrip('0').rstrip('.') if '.' in value else value} years"

    @admin.display(description="Notice period", ordering="notice_period_days")
    def notice_display(self, obj):
        if obj.notice_period_days is None:
            return ""
        if obj.notice_period_days == 0:
            return "Immediately available"
        return f"{obj.notice_period_days} days"

    @admin.display(description="Submitted / imported at", ordering="recorded_at")
    def submission_or_import_date(self, obj):
        if obj.submitted_at:
            return formats.date_format(timezone.localtime(obj.submitted_at), "DATETIME_FORMAT")
        imported_at = getattr(obj, "import_completed_at", None)
        if imported_at:
            date = formats.date_format(timezone.localtime(imported_at), "DATETIME_FORMAT")
            return f"Imported {date}"
        return ""

    @admin.display(description="Work preferences")
    def work_preferences_display(self, obj):
        return self.readable(obj.work_preferences) if obj.work_preferences else ""

    @admin.display(description="Skills")
    def skills_display(self, obj):
        strongest = getattr(obj, '_admin_visible_preferences', {}).get('strongest_skills', [])
        data = column_resume_data(obj)
        quality = data.get('_field_quality') or {}
        rejected = quality.get('rejected') or {}
        cv_skills = data.get('skills') if 'skills' not in rejected else []
        cv_skills = [skill for skill in cv_skills if isinstance(skill, str)] if isinstance(
            cv_skills, list
        ) else []
        current_work = [
            row for row in trusted_rows(data)
            if row.get('is_current') is True and not row.get('end_date')
            and row.get('confidence_status') == 'supported'
        ]
        experience_text = ' '.join(
            str(row.get(field) or '') for row in current_work
            for field in ('role', 'description', 'detail_evidence', 'source_evidence')
        )
        return compact_column(obj.skills, kind='skills', designation=self.designation_display(obj),
                              strongest=strongest, max_skills=5, cv_skills=cv_skills,
                              experience_text=experience_text)

    @admin.display(description="Education")
    def education_display(self, obj):
        values = self.resume_value(obj, "education") or []
        return compact_column(values, kind='education', extracted=column_resume_data(obj))

    @admin.display(description="Skills")
    def skills_full_display(self, obj):
        return self.readable(obj.skills) if obj.skills else ""

    @admin.display(description="Education")
    def education_full_display(self, obj):
        return format_html_join("", "<div>{}</div>", [(item,) for item in obj.education]) or ""

    @admin.display(description="Candidate preferences")
    def preferences_display(self, obj):
        labels = {
            "preferred_locations": "Location preference", "desired_role": "Desired role",
            "availability": "Availability", "strongest_skills": "Strongest skills",
            "motivators": "What motivates them", "custom_motivators": "Other motivations",
            "contact_preferences": "Preferred contact methods", "portfolio_url": "Portfolio",
        }
        rows = [
            (labels.get(key, key.replace("_", " ").capitalize()), self.readable(value))
            for key, value in getattr(obj, "_admin_visible_preferences", {}).items()
            if key not in {"share_search_preferences", "preferred_locations"} and self.filled(value)
        ]
        return format_html(
            '<dl class="enter-candidate-preferences">{}</dl>',
            format_html_join("", "<div><dt>{}</dt><dd>{}</dd></div>", rows),
        )

    def get_inline_instances(self, request, obj=None):
        if not obj or not obj.work_experiences.exists():
            return []
        return super().get_inline_instances(request, obj)

    @admin.display(description="Original import details")
    def imported_submission(self, obj):
        from .candidate_import import original_submission
        return original_submission(obj)

    def get_fieldsets(self, request, obj=None):
        private_answers = request.user.has_perm("talent.view_private_career_preferences")
        preferences = (
            (obj.career_preferences if private_answers else
             CandidateProfileSerializer().get_search_preferences(obj)) if obj else {}
        )
        if obj:
            obj._admin_visible_preferences = preferences
        groups = [
            ("Identity and contact", {"fields": ("full_name", "contact_email", "phone")}),
        ]
        if private_answers and obj and self.filled(obj.meaningful_work):
            groups.append(("Candidate's answer", {"fields": ("meaningful_work_answer",)}))
        if private_answers and obj and obj.sheet_imports.filter(state="imported").exists():
            groups.append(("Original import details", {"fields": ("imported_submission",)}))
        profile_fields = ["experience_display", "application_locations"]
        for field in ("headline", "current_company", "summary", "skills",
                      "education", "company_type", "industry", "linkedin_url", "github_url"):
            if obj and self.filled(getattr(obj, field)):
                display_field = {
                    "skills": "skills_full_display", "education": "education_full_display",
                }
                profile_fields.append(display_field.get(field, field))
        groups.append(("Profile and Career Journey", {"fields": tuple(profile_fields)}))
        preference_fields = [
            "current_ctc_display", "expected_ctc_display", "notice_display",
            "work_preferences_display",
        ]
        if any(self.filled(v) for k, v in preferences.items()
               if k not in {"share_search_preferences", "preferred_locations"}):
            preference_fields.append("preferences_display")
        if obj and obj.build_lead_preference is not None:
            preference_fields.append("build_lead_preference")
        groups.append(("Preferences and compensation", {"fields": tuple(preference_fields)}))
        application_fields = ["profile_status"] if request.user.is_superuser else []
        if request.user.is_superuser and obj and obj.submitted_at:
            application_fields.append("submitted_at")
        if obj and obj.talent_network_role.strip() not in ("", "Not specified"):
            application_fields.append("network_job")
        if (obj and permitted(request, models.OpportunityApplication)
                and obj.opportunityapplication_set.exists()):
            application_fields.append("application_records")
        if application_fields:
            groups.append(("Applications", {"fields": tuple(application_fields)}))
        groups.append(("System and consent records", {
            "fields": ("id", "login_email", "registered_at", "account_active", "email_verified_at",
                       "google_status", "experience_provenance", "visibility", "employment_type",
                       "submission_consent_at", "submission_consent_version",
                       "registration_country_code",
                       "legal_summary", "profile_updated_at"),
            "classes": ("collapse",),
        }))
        if (
            obj and permitted(request, models.Resume)
            and request.user.has_perm("talent.download_candidate_resume")
        ):
            resume_admin = self.admin_site._registry[models.Resume]
            available = []
            for resume in obj.resumes.order_by("-uploaded_at", "-pk"):
                try:
                    available.append(resume_admin.authorized_resume(request, str(resume.pk)))
                except (Http404, PermissionDenied):
                    continue
            obj._admin_available_resumes = available
            groups.insert(0, ("Resume", {"fields": ("resume_actions",)}))
        if self.can_review_extraction(request,obj):
            groups.append(
                ("Resume extraction", {"fields": ("extraction_status",), "classes": ("collapse",)})
            )
        return groups

    def get_readonly_fields(self, request, obj=None):
        return tuple(
            field for _, opts in self.get_fieldsets(request, obj) for field in opts["fields"]
        )

    def get_queryset(self, request):
        if not request.user.is_superuser and any(
            key.startswith("profile_status") for key in request.GET
        ):
            raise PermissionDenied
        queryset = super().get_queryset(request).annotate(
            latest_applied_opportunity=Subquery(
                models.OpportunityApplication.objects.filter(candidate_id=OuterRef("pk"))
                .order_by("-created_at", "-pk").values("opportunity_id")[:1]
            ),
            import_completed_at=Subquery(
                models.CandidateImportRow.objects.filter(
                    candidate_id=OuterRef("pk"), state="imported",
                ).order_by("-completed_at", "-pk").values("completed_at")[:1]
            ),
        ).annotate(
            recorded_at=Coalesce("submitted_at", "import_completed_at"),
        )
        if self.is_list_request(request):
            queryset = CandidateFilterForm(request.GET).filter_queryset(queryset)
            queryset = queryset.prefetch_related(Prefetch(
                'resumes',
                queryset=models.Resume.objects.only(
                    'id', 'candidate_id', 'processing_status', 'scan_status', 'extracted_data',
                ).order_by('-uploaded_at', '-pk')[:1],
                to_attr='admin_column_resumes',
            ))
            if request.GET.get("application_path") == "opportunity":
                queryset = queryset.prefetch_related(Prefetch(
                    "opportunityapplication_set",
                    queryset=models.OpportunityApplication.objects.only(
                        "id", "candidate_id", "opportunity_id",
                    ).order_by("-created_at", "-pk"),
                    to_attr="admin_applications",
                ))
            return queryset.only(
                "id", "full_name", "user", "user__email", "user__is_active",
                "profile_status", "visibility", "submitted_at", "profile_updated_at",
                "current_salary_lpa", "expected_salary_lpa", "talent_network_role",
                "email", "career_preferences", "total_experience", "experience_provenance",
                "phone", "location", "current_company", "headline", "notice_period_days",
                "work_preferences", "skills", "education", "linkedin_url", "github_url",
                "summary", "industry", "company_type", "build_lead_preference",
                "meaningful_work", "employment_type",
                "recruiter_comments", "change_reason", "screening_status",
            )
        return queryset.prefetch_related("user__external_identities")

    @admin.display(description="Login email", ordering="user__email")
    def login_email(self, obj):
        return obj.user.email

    @admin.display(description="Registered", ordering="user__date_joined")
    def registered_at(self, obj):
        return obj.user.date_joined

    @admin.display(description="Account active", boolean=True, ordering="user__is_active")
    def account_active(self, obj):
        return obj.user.is_active

    @admin.display(description="Google authentication")
    def google_status(self, obj):
        return (
            "Google linked"
            if any(x.provider == "google" for x in obj.user.external_identities.all())
            else "No linked Google identity"
        )

    @admin.display(description="Profile completion")
    def completion(self, obj):
        report = CandidateProfileSerializer().get_profile_completion(obj)
        return f"{report['percent']}% — {report['required_missing']} required fields missing"

    @admin.display(description="Recorded legal acceptances")
    def legal_summary(self, obj):
        rows = models.LegalAcceptance.objects.filter(user_id=obj.user_id).order_by("accepted_at")
        return (
            format_html_join(
                "",
                "<div>{}: {} — {}</div>",
                [(row.purpose, row.version, row.accepted_at) for row in rows],
            )
            or "No separate legal acceptance recorded"
        )

    @admin.display(description="Shared career preferences")
    def shared_preferences(self, obj):
        return json.dumps(
            CandidateProfileSerializer().get_search_preferences(obj), ensure_ascii=False
        )

    def get_fields(self, request, obj=None):
        return [f for _, opts in self.get_fieldsets(request, obj) for f in opts["fields"]]

    @admin.display(description="View and download")
    def resume_actions(self, obj):
        resumes = getattr(obj, "_admin_available_resumes", [])
        if not resumes:
            return "No resume is currently available for viewing."

        return render_to_string("admin/enter/resume_actions.html", {
            "latest_resume": resumes[0],
            "older_resumes": resumes[1:],
        })

    @admin.display(description="Candidate resumes")
    def resume_records(self, obj):
        # Links independently enforce model/file permissions; metadata navigation is not a file URL.
        return (
            format_html_join(
                "",
                '<div><a href="{}">Resume #{} — {}</a></div>',
                [
                    (
                        reverse("admin:talent_resume_change", args=[r.pk]),
                        r.pk,
                        r.get_processing_status_display(),
                    )
                    for r in obj.resumes.all()
                ],
            )
            or "No resumes"
        )

    @admin.display(description="Opportunity applications")
    def application_records(self, obj):
        return (
            format_html_join(
                "",
                '<div><a href="{}">{} — Application #{} — {}</a></div>',
                [
                    (
                        reverse("admin:talent_opportunityapplication_change", args=[r.pk]),
                        catalog_title(r.opportunity_id),
                        r.pk,
                        r.get_review_status_display(),
                    )
                    for r in obj.opportunityapplication_set.all().order_by("-created_at")
                ],
            )
            or "No opportunity applications"
        )


class ExperienceAdmin(ImmutableAdmin):
    def has_module_permission(self, request):
        # Navigate through the candidate Career Journey instead of a duplicate section.
        return False

    list_display = ("id", "candidate", "company", "role", "date_label", "confidence_status")
    list_filter = ("is_current", "confidence_status")
    search_fields = (
        "=candidate__id",
        "candidate__full_name",
        "candidate__user__email",
        "company",
        "role",
    )
    fields = (
        "candidate",
        "company",
        "role",
        "start_date",
        "end_date",
        "is_current",
        "date_label",
        "employment_type",
        "location",
        "description",
        "confidence_status",
        "gap_reason",
        "origin",
    )
    readonly_fields = fields
    list_select_related = ("candidate",)


class CandidateResumeAdmin(CompactListAdminMixin, ImmutableAdmin):
    @admin.display(description="Candidate", ordering="candidate__full_name")
    def candidate_record(self, obj):
        return format_html(
            '<a href="{}">{} (#{})</a>',
            reverse("admin:talent_candidateprofile_change", args=[obj.candidate_id]),
            obj.candidate.full_name or "Candidate",
            obj.candidate_id,
        )

    list_display = (
        "id",
        "candidate_record",
        "original_name",
        "version",
        "processing_status",
        "scan_status",
        "uploaded_at",
    )
    list_filter = ("processing_status", "scan_status", "uploaded_at")
    search_fields = (
        "=id",
        "=candidate__id",
        "candidate__full_name",
        "candidate__user__email",
        "original_name",
    )
    list_select_related = ("candidate",)
    fields = (
        "id",
        "candidate_record",
        "original_name",
        "version",
        "processing_status",
        "scan_status",
        "safe_error",
        "uploaded_at",
        "processing_updated_at",
        "private_download",
    )
    readonly_fields = fields

    def get_queryset(self, request):
        queryset = super().get_queryset(request).filter(candidate__isnull=False)
        if self.is_list_request(request):
            return queryset.only(
                "id", "candidate", "candidate__full_name", "original_name", "version",
                "processing_status", "scan_status", "uploaded_at",
            )
        return queryset

    @admin.display(description="Processing error")
    def safe_error(self, obj):
        return (
            "None recorded"
            if not obj.processing_error
            else "Processing failed — restricted support review required"
        )

    @admin.display(description="Private resume")
    def private_download(self, obj):
        # Display of this field is permission-gated below, including for metadata-only staff.
        url = reverse("admin:talent_resume_private", args=[obj.pk])
        return format_html(
            '<a class="button" href="{}?preview=1" target="_blank" '
            'rel="noopener">View resume</a> '
            '<a class="button" href="{}">Download resume</a>', url, url,
        )

    def get_fields(self, request, obj=None):
        return [
            f
            for f in self.fields
            if f != "private_download" or request.user.has_perm("talent.download_candidate_resume")
        ]

    def get_urls(self):
        return [
            path(
                "<int:object_id>/private/",
                self.admin_site.admin_view(self.download),
                name="talent_resume_private",
            )
        ] + super().get_urls()

    def authorized_resume(self, request, object_id):
        if not self.has_view_permission(request) or not request.user.has_perm(
            "talent.download_candidate_resume"
        ):
            raise PermissionDenied
        obj = self.get_object(request, object_id)
        if (
            not obj
            or not obj.candidate.user.is_active
            or obj.scan_status != "clean"
            or obj.processing_status != "completed"
        ):
            raise Http404
        from .candidate_experience import resume_identity_issue

        if resume_identity_issue(obj, obj.candidate):
            raise Http404
        if models.DeletionRequest.objects.filter(
            subject_user_id=obj.candidate.user_id, subject_joined_at=obj.candidate.user.date_joined
        ).exists():
            raise Http404
        from .account_recovery import recovery_quarantined

        if recovery_quarantined():
            raise PermissionDenied
        return obj

    def download(self, request, object_id):
        obj = self.authorized_resume(request, object_id)
        if request.GET.get("preview") == "1" and obj.original_name.lower().endswith(".docx"):
            from .career_resume_preview import docx_paragraphs

            try:
                handle = obj.file.open("rb")
            except FileNotFoundError:
                raise Http404("Attachment unavailable") from None
            except Exception:
                return HttpResponse("Attachment temporarily unavailable.", status=503)
            try:
                paragraphs = docx_paragraphs(handle)
            finally:
                handle.close()
            record_access(request, obj)
            response = TemplateResponse(
                request, "admin/enter/candidate_resume_preview.html", {
                    **self.admin_site.each_context(request), "title": "Resume preview",
                    "opts": self.model._meta, "paragraphs": paragraphs,
                    "profile_url": reverse(
                        "admin:talent_candidateprofile_change", args=[obj.candidate_id]
                    ),
                    "download_url": reverse("admin:talent_resume_private", args=[obj.pk]),
                },
            )
            response["Cache-Control"] = "private, no-store"
            response["X-Content-Type-Options"] = "nosniff"
            response["Referrer-Policy"] = "no-referrer"
            return response
        return attachment_response(
            request, obj, obj.file, obj.original_name,
            preview=request.GET.get("preview") == "1",
        )



class ReviewAdmin(admin.ModelAdmin):
    change_form_template = "admin/enter/change_form.html"
    """Only internal review fields are writable; original submissions stay immutable."""

    actions = None

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def history_view(self, request, object_id, extra_context=None):
        if not self.has_change_permission(request):
            raise PermissionDenied
        return super().history_view(request, object_id, extra_context)

    def save_model(self, request, obj, form, change):
        if {"review_status", "internal_note"}.intersection(form.changed_data):
            obj.reviewed_at = timezone.now()
        super().save_model(request, obj, form, change)


class AppliedJobFilter(admin.SimpleListFilter):
    title = "Job applied for"
    parameter_name = "applied_job"

    def lookups(self, request, model_admin):
        references = model_admin.get_queryset(request).order_by().values_list(
            "opportunity_id", flat=True,
        ).distinct()
        return sorted(((ref, catalog_title(ref)) for ref in references), key=lambda row: row[1])

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(opportunity_id=self.value())
        return queryset


class ApplicationAdmin(ReviewAdmin, OriginalApplicationAdmin):
    list_display = (
        "id",
        "candidate_name",
        "login_email",
        "opportunity_title",
        "review_status",
        "created_at",
    )
    list_filter = ("review_status", AppliedJobFilter, "created_at")
    search_fields = (
        "=id",
        "=candidate__id",
        "candidate__full_name",
        "candidate__email",
        "candidate__user__email",
        "opportunity_id",
    )
    list_select_related = ("candidate__user",)
    readonly_fields = (
        *OriginalApplicationAdmin.readonly_fields,
        "opportunity_title",
        "reviewed_at",
        "resume_context",
    )
    fieldsets = (
        (
            "Submitted application",
            {
                "fields": (
                    "candidate_details",
                    "candidate_email",
                    "opportunity_title",
                    "opportunity_id",
                    "note",
                    "resume_context",
                    "created_at",
                )
            },
        ),
        ("Internal review", {"fields": ("review_status", "internal_note", "reviewed_at")}),
    )

    @admin.display(description="Login email", ordering="candidate__user__email")
    def login_email(self, obj):
        return obj.candidate.user.email

    @admin.display(description="Job applied for", ordering="opportunity_id")
    def opportunity_title(self, obj):
        return catalog_title(obj.opportunity_id)

    @admin.display(description="Resume context")
    def resume_context(self, obj):
        if obj.submitted_resume_id:
            return format_html(
                '<a href="{}">Submitted resume #{} (authorized metadata)</a>',
                reverse("admin:talent_resume_change", args=[obj.submitted_resume_id]),
                obj.submitted_resume_id,
            )
        return (
            "Legacy application: the application-time resume was not recorded. "
            "The candidate profile contains current authorized resume metadata."
        )

    # Override the legacy superuser-only change restriction with Django model permissions.
    def has_change_permission(self, request, obj=None):
        return admin.ModelAdmin.has_change_permission(self, request, obj)


def career_position_title(value):
    title, separator, details = value.partition(" · ")
    return career_role_label(title) + separator + details


class CareerPositionFilter(admin.SimpleListFilter):
    title = "Applied position"
    parameter_name = "career_position"

    def lookups(self, request, model_admin):
        positions = model_admin.get_queryset(request).exclude(position="").order_by().values_list(
            "position", flat=True,
        ).distinct()
        return [(value, value) for value in sorted({career_position_title(p) for p in positions})]

    def queryset(self, request, queryset):
        value = self.value()
        title = "Sr. Strategic Partnership"
        if value and (value == title or value.startswith(title + " · ")):
            suffix = value[len(title):]
            return queryset.filter(position__in=[
                value, "Senior Strategic Partnership – Lead" + suffix,
                "Strategic Partnership – Lead" + suffix,
            ])
        return queryset.filter(position=value) if value else queryset


class CareersAdmin(
    ExtractionReviewAdminMixin,
    EmailCopyAdminMixin,
    SpreadsheetEditingMixin,
    ReviewAdmin,
    OriginalCareerAdmin,
):
    def get_list_display(self, request):
        columns = super().get_list_display(request)
        return columns if request.user.is_superuser else tuple(
            column for column in columns if column != "created_at"
        )

    def get_list_filter(self, request):
        filters = super().get_list_filter(request)
        return filters if request.user.is_superuser else tuple(
            item for item in filters if item != "created_at"
        )

    list_per_page = 50
    list_max_show_all = 50
    empty_value_display = ""
    change_list_template = "admin/enter/candidate_change_list.html"
    list_editable = ("internal_note", "change_reason", "review_status")

    def get_changelist(self, request, **kwargs):
        return CandidateChangeList

    def available_roles(self, request):
        if not hasattr(request, "_enter_career_role_catalog"):
            request._enter_career_role_catalog = career_role_catalog(
                super().get_queryset(request)
            )
        return request._enter_career_role_catalog

    def get_queryset(self, request):
        if not request.user.is_superuser and any(
            key.startswith("profile_status") for key in request.GET
        ):
            raise PermissionDenied
        queryset = super().get_queryset(request)
        if request.path_info == reverse("admin:talent_careerapplication_changelist"):
            queryset = queryset.prefetch_related(Prefetch(
                'resume_versions', queryset=models.Resume.objects.only(
                    'id', 'career_application_id', 'processing_status', 'scan_status',
                    'extracted_data',
                ).order_by('-uploaded_at', '-pk')[:1], to_attr='admin_column_resumes',
            ))
            queryset = CareerApplicationFilterForm(
                request.GET, role_catalog=self.available_roles(request),
            ).filter_careers_queryset(
                queryset, can_view_profiles=request.user.has_perm("talent.view_candidateprofile"),
                submitted_only=not request.user.is_superuser
            )
        return queryset

    def changelist_view(self, request, extra_context=None):
        catalog = self.available_roles(request)
        form = CareerApplicationFilterForm(
            request.GET, auto_id="sidebar_%s", role_catalog=catalog,
        )
        form.is_valid()
        context = {"candidate_filters": form, "candidate_sidebar_filters": form,
                   "career_role_options": sorted(
                       (entry["label"] for entry in catalog.values()), key=str.casefold,
                   ),
                   "candidate_sidebar_preserved": [(k, v) for k, vs in request.GET.lists()
                       for v in vs if k not in (*SIDEBAR_FILTER_KEYS, "p", "e")],
                   "candidate_applied_chips": applied_filter_chips(request.GET),
                   "candidate_filter_clear": request.path, **(extra_context or {})}
        response = super().changelist_view(request, extra_context=context)
        if getattr(response, "context_data", None) and "cl" in response.context_data:
            from .candidate_discovery import catalog
            roles = {}
            for role in catalog():
                key = role['title'].casefold()
                roles[key] = None if key in roles else role
            for row in response.context_data['cl'].result_list:
                row._admin_skill_role = roles.get(self.applied_position(row).casefold()) or {}
        if (getattr(response, "context_data", None) and "cl" in response.context_data
                and request.user.has_perm("talent.view_candidateprofile")):
            rows = list(response.context_data["cl"].result_list)
            profiles = models.CandidateProfile.objects.filter(
                email__in=[row.email for row in rows]).prefetch_related(Prefetch(
                    "resumes", queryset=models.Resume.objects.order_by("-uploaded_at", "-pk")[:1],
                    to_attr="admin_column_resumes",
                ))
            profiles = candidate_scope(request.user, profiles)
            mapping = {profile.email.casefold(): profile for profile in profiles}
            for row in rows:
                row._sheet_profile = mapping.get(row.email.casefold())
        return response

    def get_changelist_form(self, request, **kwargs):
        form = super().get_changelist_form(request, **kwargs)
        class SheetForm(form):
            def __init__(self, *args, **kw):
                super().__init__(*args, **kw)
                self.fields["internal_note"].label = "Comments"
                self.fields["review_status"].label = "Screening status"
        return SheetForm

    def get_changelist_formset(self, request, **kwargs):
        from django import forms
        kwargs["widgets"] = {key: forms.Textarea(attrs={"rows": 2, "cols": 24})
                             for key in ("internal_note", "change_reason")}
        return super().get_changelist_formset(request, **kwargs)

    @admin.display(description="Profiles")
    def profile_links(self, obj):
        from types import SimpleNamespace
        return CandidateAdmin.profile_links(self, SimpleNamespace(
            email=obj.email, phone=obj.phone, linkedin_url=obj.linkedin, github_url=""))

    def profile_column(self, obj, method):
        profile = getattr(obj, "_sheet_profile", None)
        if not profile:
            return ""
        return getattr(self.admin_site._registry[models.CandidateProfile], method)(profile)

    @admin.display(description="Current company")
    def company_display(self, obj):
        return obj.current_company or self.profile_column(obj, "company_display")

    @admin.display(description="Current designation")
    def designation_display(self, obj):
        return obj.headline or ""

    @admin.display(description="Current location")
    def application_locations(self, obj):
        return obj.current_location or self.profile_column(obj, "application_locations")

    @admin.display(description="Total experience")
    def experience_display(self, obj):
        return (f"{obj.total_experience:g} years" if obj.total_experience is not None
                else self.profile_column(obj, "experience_display"))

    @admin.display(description="Notice period")
    def notice_display(self, obj):
        if obj.notice_period_days is None:
            return self.profile_column(obj, "notice_display")
        return ("Immediately available" if obj.notice_period_days == 0
                else f"{obj.notice_period_days} days")

    @admin.display(description="Skills")
    def skills_display(self, obj):
        role = getattr(obj, '_admin_skill_role', {})
        return compact_column(obj.skills, kind='skills', designation=obj.headline,
                              applied_role=self.applied_position(obj),
                              applied_skills=role.get('skills', []))

    @admin.display(description="Education")
    def education_display(self, obj):
        return compact_column(obj.education, kind='education', extracted=column_resume_data(obj))

    @admin.display(description="Current CTC")
    def current_ctc_lpa(self, obj):
        return display_lpa(obj.current_ctc) if obj.current_ctc is not None else ""

    @admin.display(description="Expected CTC")
    def expected_ctc_lpa(self, obj):
        return display_lpa(obj.expected_ctc) if obj.expected_ctc is not None else ""

    list_display = (
        "name_link", "profile_links", "applied_position", "company_display",
        "designation_display", "application_locations", "experience_display",
        "current_ctc_lpa", "expected_ctc_lpa", "notice_display", "skills_display",
        "education_display", "internal_note", "change_reason", "review_status", "created_at",
    )
    list_display_links = None
    list_filter = ("review_status", "created_at", CareerPositionFilter)
    search_fields = ("=id", "name", "email", "phone", "position", "motivation")
    readonly_fields = (
        *OriginalCareerAdmin.readonly_fields,
        "extraction_status",
        "current_ctc_lpa", "expected_ctc_lpa",
        "position",
        "applied_position",
        "reviewed_at",
    )
    fields = (
        "name",
        "email",
        "phone",
        "applied_position",
        "linkedin",
        "current_company", "current_location", "total_experience", "notice_period_days",
        "headline", "skills", "education",
        "current_ctc_lpa",
        "expected_ctc_lpa",
        "motivation",
        "original_filename",
        "download_resume",
        "created_at",
        "review_status",
        "internal_note",
        "reviewed_at",
    )

    class Media:
        js = ("admin/enter/filter_toggle.js",)

    def has_module_permission(self, request):
        return admin.ModelAdmin.has_module_permission(self, request)

    def has_view_permission(self, request, obj=None):
        return admin.ModelAdmin.has_view_permission(self, request, obj)

    def has_change_permission(self, request, obj=None):
        return admin.ModelAdmin.has_change_permission(self, request, obj)

    def get_fields(self, request, obj=None):
        fields = [
            f
            for f in self.fields
            if (f != "download_resume" or request.user.has_perm("talent.download_career_resume"))
            and (f != "created_at" or request.user.is_superuser)
        ]

        if self.can_review_extraction(request,obj):
            fields.append("extraction_status")
        return fields

    @admin.display(description="Name", ordering="name")
    def name_link(self, obj):
        return format_html('<a href="{}?preview=1" target="_blank" rel="noopener">{}</a>',
                           reverse("admin:talent_careerapplication_resume", args=[obj.pk]),
                           obj.name)

    @admin.display(description="Applied position")
    def applied_position(self, obj):
        # Legacy text remains untouched; only display its existing position prefix.
        return career_position_title(obj.position or (
            obj.motivation.splitlines()[0][10:]
            if obj.motivation.startswith("Position: ")
            else ""
        ))

    @admin.display(description="Resume")
    def download_resume(self, obj):
        if not obj.resume.name:
            return "No resume uploaded"
        url = reverse("admin:talent_careerapplication_resume", args=[obj.pk])
        return format_html(
            '<a class="button" href="{}?preview=1" target="_blank" '
            'rel="noopener">View resume</a> '
            '<a class="button" href="{}">Download resume</a>', url, url,
        )

    def resume_download(self, request, object_id):
        from pathlib import Path

        from .career_resume_preview import docx_paragraphs

        if not self.has_view_permission(request) or not request.user.has_perm(
            "talent.download_career_resume"
        ):
            raise PermissionDenied
        obj = self.get_object(request, object_id)
        if not obj or not obj.resume:
            raise Http404
        version = obj.resume_versions.filter(file=obj.resume.name).order_by("-version").first()
        if version and version.scan_status != "clean":
            raise PermissionDenied
        preview = request.GET.get("preview") == "1"
        filename = obj.original_filename or Path(obj.resume.name).name
        if preview and Path(filename).suffix.lower() == ".docx":
            try:
                handle = obj.resume.open("rb")
            except FileNotFoundError:
                raise Http404("Attachment unavailable") from None
            except Exception:
                return HttpResponse("Attachment temporarily unavailable.", status=503)
            try:
                paragraphs = docx_paragraphs(handle)
            finally:
                handle.close()
            record_access(request, obj)
            response = TemplateResponse(
                request, "admin/talent/careerapplication/resume_preview.html", {
                    **self.admin_site.each_context(request), "title": "Resume preview",
                    "opts": self.model._meta, "original": obj, "paragraphs": paragraphs,
                    "download_url": reverse("admin:talent_careerapplication_resume", args=[obj.pk]),
                },
            )
            response["Cache-Control"] = "private, no-store"
            response["X-Content-Type-Options"] = "nosniff"
            response["Referrer-Policy"] = "no-referrer"
            return response
        return attachment_response(request, obj, obj.resume, filename, preview=preview)


def submitted_value_table(value):
    if isinstance(value, dict):
        rows = format_html_join(
            "", '<tr><th scope="row">{}</th><td>{}</td></tr>',
            [(str(key).replace("_", " ").capitalize(), submitted_value_table(item))
             for key, item in value.items()],
        )
        return format_html('<table class="enter-submitted-details"><tbody>{}</tbody></table>', rows)
    if isinstance(value, list):
        return format_html_join("", "<div>{}</div>", [(submitted_value_table(v),) for v in value])
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value) if value is not None and value != "" else "Not provided"




class HiringAdmin(EmailCopyAdminMixin, CompactListAdminMixin, ReviewAdmin, OriginalHiringAdmin):
    list_filter = ()
    email_copy_field = "work_email"
    list_select_related = ("alert",)
    search_fields = ("=id", "company", "full_name", "work_email", "details__phone", "details__role")
    readonly_fields = (*OriginalHiringAdmin.readonly_fields, "contact_phone", "submitted_details")
    fieldsets = (
        (
            "Company and contact",
            {"fields": ("company", "full_name", "work_email", "contact_phone")},
        ),
        (
            "Original submitted request",
            {"fields": ("kind", "submitted_details", "notes", "download_links")},
        ),
        (
            "Internal follow-up",
            {
                "fields": (
                    "status",
                    "internal_note",
                    "follow_up_due_at",
                    "contacted_at",
                    "alert_status",
                )
            },
        ),
        ("Dates", {"fields": ("created_at", "updated_at")}),
    )

    def has_module_permission(self, request):
        return admin.ModelAdmin.has_module_permission(self, request)

    def has_view_permission(self, request, obj=None):
        return admin.ModelAdmin.has_view_permission(self, request, obj)

    def has_change_permission(self, request, obj=None):
        return admin.ModelAdmin.has_change_permission(self, request, obj)

    @admin.display(description="Submitted requirements")
    def submitted_details(self, obj):
        return submitted_value_table(obj.details)

    @admin.display(description="Phone (submitted)")
    def contact_phone(self, obj):
        return obj.details.get("phone", "") or "Not provided"

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if self.model is models.HiringEnquiry:
            return queryset.none()
        if self.is_list_request(request):
            return queryset.defer("details", "notes", "internal_note")
        return queryset.prefetch_related("attachments")

    @admin.display(description="Attachments")
    def download_links(self, obj):
        links = []
        for item in obj.attachments.all():
            url = reverse("admin:talent_hiringenquiry_attachment", args=[obj.pk, item.pk])
            if item.original_filename.lower().endswith(".pdf"):
                links.append(format_html(
                    '<div>{} — <a href="{}?preview=1" target="_blank" '
                    'rel="noopener">View JD</a> · <a href="{}">Download JD</a></div>',
                    item.original_filename, url, url,
                ))
            else:
                links.append(format_html(
                    '<div>{} — <a href="{}">Download JD</a></div>',
                    item.original_filename, url,
                ))
        return format_html_join("", "{}", ((link,) for link in links)) if links else (
            "No attachment uploaded"
        )

    def download_attachment(self, request, object_id, attachment_id):
        if not self.has_view_permission(request) or not request.user.has_perm(
            "talent.download_hiring_attachment"
        ):
            raise PermissionDenied
        obj = self.get_object(request, object_id)
        item = obj.attachments.filter(pk=attachment_id).first() if obj else None
        if not item:
            raise Http404
        return attachment_response(
            request, item, item.file, item.original_filename,
            preview=request.GET.get("preview") == "1",
        )

    def save_model(self, request, obj, form, change):
        # Follow-up timestamps must not imply contacted merely by entering review.
        if obj.status == "contacted" and obj.contacted_at is None:
            obj.contacted_at = timezone.now()
        admin.ModelAdmin.save_model(self, request, obj, form, change)


class TransitionAdmin(HiringAdmin, OriginalTransitionAdmin):
    list_display = OriginalTransitionAdmin.list_display
    list_filter = ()
    search_fields = ("=id", "company", "full_name", "work_email", "phone")
    fieldsets = OriginalTransitionAdmin.fieldsets
    readonly_fields = OriginalTransitionAdmin.readonly_fields
    list_select_related = ("alert",)

    def get_queryset(self, request):
        queryset = admin.ModelAdmin.get_queryset(self, request)
        if self.is_list_request(request):
            return queryset.defer("situation", "internal_note")
        return queryset

    def get_urls(self):
        return self.email_copy_urls() + [
            path(
                "<int:object_id>/list/",
                self.admin_site.admin_view(self.download_employee_list),
                name="talent_employeetransitionenquiry_list",
            )
        ] + admin.ModelAdmin.get_urls(self)

    def download_employee_list(self, request, object_id):
        if not self.has_view_permission(request) or not request.user.has_perm(
            "talent.download_employee_list"
        ):
            raise PermissionDenied
        obj = self.get_object(request, object_id)
        if not obj or not obj.employee_list:
            raise Http404
        return attachment_response(request, obj, obj.employee_list, obj.original_filename)

    download_list = OriginalTransitionAdmin.download_list


class TechnicalAdmin(ImmutableAdmin):
    def get_list_display(self, request):
        fields = self.get_fields(request)
        return fields or ("__str__",)

    """Support-only metadata. Never expose raw JSON documents, errors or storage keys."""

    def get_fields(self, request, obj=None):
        return tuple(
            f.name
            for f in self.model._meta.fields
            if f.name
            in {
                "id",
                "state",
                "status",
                "attempts",
                "available_at",
                "created_at",
                "updated_at",
                "last_seen_at",
                "worker_id",
                "subject_user_id",
                "subject_joined_at",
                "requested_at",
                "account_deleted_at",
                "storage_cleanup_verified_at",
                "purge_storage_versions",
                "storage_verification_attempted_at",
                "sent_at",
                "follow_up_due_at",
            }
        )

    def get_readonly_fields(self, request, obj=None):
        return self.get_fields(request, obj)


class InternalAdmin(TechnicalAdmin):
    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser


# Opportunity listings are a published source catalog, not a mutable DB model.
# Reuse a generated, test-verified display map; never synthesize titles from candidate data.
def catalog_title(reference):
    from .opportunity_catalog import opportunity_title

    return opportunity_title(reference)


def install_workspace(site):
    registry = {
        models.CandidateProfile: CandidateAdmin,
        models.WorkExperience: ExperienceAdmin,
        models.Resume: CandidateResumeAdmin,
        models.OpportunityApplication: ApplicationAdmin,
        models.CareerApplication: CareersAdmin,
        models.HiringEnquiry: HiringAdmin,
        models.EmployeeTransitionEnquiry: TransitionAdmin,
    }
    for model, model_admin in registry.items():
        site.unregister(model)
        site.register(model, model_admin)
    for model in (
        models.Project,
        models.Search,
        models.ProfileView,
        models.CandidateStatus,
        models.CandidateUpdateNotification,
    ):
        site.unregister(model)
        site.register(model, InternalAdmin)
    for model in (
        models.DeletionRequest,
        models.FileCleanupJob,
        models.WorkerHeartbeat,
        models.EnquiryNotification,
    ):
        site.register(model, TechnicalAdmin)
    # Authentication tokens must not be visible even to ordinary view-token staff.
    from rest_framework.authtoken.models import TokenProxy

    if site.is_registered(TokenProxy):
        site.unregister(TokenProxy)

    original_urls = site.get_urls

    def workspace_urls():
        return [
            path("opportunities/", site.admin_view(opportunities), name="enter_opportunities")
        ] + original_urls()

    @require_GET
    def opportunities(request):
        from .candidate_discovery import catalog
        if not permitted(request, models.OpportunityApplication):
            raise PermissionDenied
        return TemplateResponse(
            request,
            "admin/enter/opportunities.html",
            {
                **site.each_context(request),
                "title": "Opportunities (published catalog)",
                "rows": [(row["id"], row["title"]) for row in catalog()],
            },
        )

    site.get_urls = workspace_urls
    original_list = site.get_app_list
    daily = [
        "CandidateProfile",
        "Resume",
        "OpportunityApplication",
        "CareerApplication",
        "HiringEnquiry",
        "EmployeeTransitionEnquiry",
    ]
    ops = [
        "ResumeProcessingJob",
        "WorkerHeartbeat",
        "EnquiryNotification",
        "DeletionRequest",
        "FileCleanupJob",
    ]
    labels = {
        "CandidateProfile": "Candidates",
        "Resume": "Candidate Resumes",
        "HiringEnquiry": "Company Enquiries",
        "EmployeeTransitionEnquiry": "Employee Layoff Support Enquiries",
        "CareerApplication": "Career applications",
        "OpportunityApplication": "Listed job applications",
    }

    def app_list(self, request, app_label=None):
        result = []
        for app in original_list(request, app_label):
            if app["app_label"] != "talent":
                result.append(app)
                continue
            for title, names in [
                ("Recruitment workspace", daily),
                ("Operational monitoring", ops),
                ("Restricted technical records", None),
            ]:
                items = [
                    dict(m)
                    for m in app["models"]
                    if (
                        m["object_name"] in names
                        if names is not None
                        else m["object_name"] not in daily + ops
                    )
                ]
                if not items:
                    continue
                if names:
                    items.sort(key=lambda m: names.index(m["object_name"]))
                for item in items:
                    item["name"] = labels.get(item["object_name"], item["name"])
                if title == "Recruitment workspace" and permitted(
                    request, models.CandidateProfile
                ):
                    candidates = next(
                        (item for item in items if item["object_name"] == "CandidateProfile"), None
                    )
                    if candidates:
                        candidates["name"] = "Candidates"
                if title == "Recruitment workspace" and permitted(
                    request, models.OpportunityApplication
                ):
                    items.append(
                        {
                            "name": "Opportunities (published catalog)",
                            "object_name": "OpportunityCatalog",
                            "perms": {"view": True},
                            "admin_url": reverse("admin:enter_opportunities"),
                            "add_url": None,
                            "view_only": True,
                        }
                    )
                result.append(
                    {
                        **app,
                        "name": title,
                        "models": items,
                        "app_label": "talent_" + title.split()[0].lower(),
                    }
                )
        priority = {
            "Recruitment workspace": 0,
            "Operational monitoring": 1,
            "Authentication and Authorization": 2,
            "Restricted technical records": 3,
        }
        return sorted(result, key=lambda app: priority.get(app["name"], 4))

    site.get_app_list = MethodType(app_list, site)


def column_resume_data(obj):
    """Only this row's clean completed evidence, already in its authorized queryset."""
    versions = getattr(obj, 'admin_column_resumes', [])
    if not versions:
        return {}
    resume = versions[0]
    owned = (resume.candidate_id == obj.pk if isinstance(obj, models.CandidateProfile)
             else resume.career_application_id == obj.pk)
    data = resume.extracted_data if isinstance(resume.extracted_data, dict) else {}
    if (not owned or resume.scan_status != 'clean' or resume.processing_status != 'completed'
            or data.get('_identity_issue') or data.get('_blocked_proposals')):
        return {}
    return data
