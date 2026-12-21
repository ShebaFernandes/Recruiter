from django import forms
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group, User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html, format_html_join
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from rest_framework.authtoken.models import Token

from .models import (
    CandidateProfile,
    CandidateStatus,
    CandidateUpdateNotification,
    CareerApplication,
    EmployeeTransitionEnquiry,
    ExternalIdentity,
    GoogleSignupEvidence,
    HiringEnquiry,
    LegalAcceptance,
    OpportunityApplication,
    ProfileView,
    Project,
    RecruiterProfile,
    Resume,
    ResumeProcessingJob,
    Search,
    UserRole,
    WorkExperience,
)
from .throttling import LoginRateThrottle

admin.site.site_header = "ENTER Administration"
admin.site.site_title = "ENTER Admin"
admin.site.index_title = "Staff workspace"


@sensitive_post_parameters("password")
@csrf_protect
def protected_admin_login(request):
    # Reuse the public login quota; changing login URLs must not evade it.
    if request.method == "POST":
        throttle = LoginRateThrottle()
        if not throttle.allow_request(request, None):
            response = HttpResponse(
                "Too many login attempts. Please wait before trying again.",
                status=429,
                content_type="text/plain",
            )
            response["Retry-After"] = str(throttle.wait())
            return response
    return admin.site.login(request)


class SuperuserOnlyAdminMixin:
    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    has_add_permission = has_view_permission
    has_change_permission = has_view_permission
    has_delete_permission = has_view_permission


class EnquiryFollowUpAdminMixin:
    @admin.display(description="Alert")
    def alert_status(self, obj):
        alert = getattr(obj, "alert", None)
        if alert is None:
            return "Not queued"
        if alert.sent_at:
            return "Sent"
        if alert.attempts:
            return "Retrying"
        return "Queued"

    def save_model(self, request, obj, form, change):
        if obj.status == "contacted" and obj.contacted_at is None:
            obj.contacted_at = timezone.now()
        super().save_model(request, obj, form, change)


@admin.register(EmployeeTransitionEnquiry)
class EmployeeTransitionEnquiryAdmin(
    EnquiryFollowUpAdminMixin,
    SuperuserOnlyAdminMixin,
    admin.ModelAdmin,
):
    list_display = [
        "created_at",
        "company",
        "full_name",
        "work_email",
        "reach_method",
        "status",
        "follow_up_due_at",
        "alert_status",
    ]
    list_filter = ["reach_method", "status", "created_at"]
    search_fields = ["company", "full_name", "work_email"]
    fieldsets = (
        (
            "Company and contact",
            {"fields": ("company", "full_name", "work_email", "phone", "role")},
        ),
        (
            "Submitted request",
            {
                "fields": (
                    "people_impacted",
                    "last_working_day",
                    "reach_method",
                    "situation",
                    "consent_confirmed_at",
                    "original_filename",
                    "download_list",
                )
            },
        ),
        (
            "Follow-up",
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
    readonly_fields = [
        field.name
        for field in EmployeeTransitionEnquiry._meta.fields
        if field.name
        not in {
            "employee_list",
            "status",
            "internal_note",
            "follow_up_due_at",
        }
    ] + ["download_list", "alert_status"]

    def get_urls(self):
        custom = [
            path(
                "<int:object_id>/list/",
                self.admin_site.admin_view(self.download_employee_list),
                name="talent_employeetransitionenquiry_list",
            ),
        ]
        return custom + super().get_urls()

    @admin.display(description="Employee list")
    def download_list(self, obj):
        if not obj.employee_list:
            return "No list uploaded"
        url = reverse("admin:talent_employeetransitionenquiry_list", args=[obj.pk])
        return format_html('<a href="{}">Download {}</a>', url, obj.original_filename)

    def download_employee_list(self, request, object_id):
        if not self.has_view_permission(request):
            raise PermissionDenied
        obj = self.get_object(request, object_id)
        if not obj or not obj.employee_list:
            raise Http404
        return FileResponse(
            obj.employee_list.open("rb"),
            as_attachment=True,
            filename=obj.original_filename or "employee-list",
        )

    def has_add_permission(self, request):
        return False


@admin.register(HiringEnquiry)
class HiringEnquiryAdmin(
    EnquiryFollowUpAdminMixin,
    SuperuserOnlyAdminMixin,
    admin.ModelAdmin,
):
    list_display = [
        "created_at",
        "kind",
        "company",
        "full_name",
        "work_email",
        "status",
        "follow_up_due_at",
        "alert_status",
    ]
    list_filter = ["kind", "status", "created_at"]
    search_fields = ["company", "full_name", "work_email"]
    readonly_fields = [
        "kind",
        "company",
        "full_name",
        "work_email",
        "details",
        "notes",
        "created_at",
        "updated_at",
        "contacted_at",
        "download_links",
        "alert_status",
    ]

    fieldsets = (
        ("Company and contact", {"fields": ("company", "full_name", "work_email")}),
        ("Submitted request", {"fields": ("kind", "details", "notes", "download_links")}),
        (
            "Follow-up",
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

    def get_urls(self):
        custom = [
            path(
                "<int:object_id>/attachment/<int:attachment_id>/",
                self.admin_site.admin_view(self.download_attachment),
                name="talent_hiringenquiry_attachment",
            ),
        ]
        return custom + super().get_urls()

    @admin.display(description="Attachments")
    def download_links(self, obj):
        attachments = list(obj.attachments.all())
        if not attachments:
            return "No attachment uploaded"
        links = [
            (
                reverse("admin:talent_hiringenquiry_attachment", args=[obj.pk, item.pk]),
                item.original_filename,
            )
            for item in attachments
        ]
        return format_html_join("", '<div><a href="{}">Download {}</a></div>', links)

    def download_attachment(self, request, object_id, attachment_id):
        if not self.has_view_permission(request):
            raise PermissionDenied
        obj = self.get_object(request, object_id)
        if not obj:
            raise Http404
        attachment = obj.attachments.filter(pk=attachment_id).first()
        if not attachment:
            raise Http404
        return FileResponse(
            attachment.file.open("rb"),
            as_attachment=True,
            filename=attachment.original_filename,
        )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ReadOnlyForStaffAdminMixin:
    """Allow delegated staff to view records, while reserving mutations for superusers."""

    def has_add_permission(self, request):
        return request.user.is_superuser and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_delete_permission(request, obj)

    def get_actions(self, request):
        return super().get_actions(request) if request.user.is_superuser else {}

    def history_view(self, request, object_id, extra_context=None):
        if not request.user.is_superuser:
            raise PermissionDenied
        return super().history_view(request, object_id, extra_context)


class RecruiterAdminForm(forms.ModelForm):
    email = forms.EmailField(
        required=False, max_length=150, help_text="For a new recruiter account only."
    )
    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(render_value=False),
        help_text="Set an initial password for a new account. Never send it by email.",
    )

    class Meta:
        model = RecruiterProfile
        fields = ["user", "email", "password", "full_name", "company", "is_approved"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["user"].required = False
        if self.instance.pk:
            self.fields["user"].disabled = True
            self.fields.pop("email")
            self.fields.pop("password")

    def clean(self):
        data = super().clean()
        user = data.get("user")
        if user:
            if hasattr(user, "candidate_profile") or (
                hasattr(user, "role_profile") and user.role_profile.role != UserRole.Role.RECRUITER
            ):
                raise forms.ValidationError("Candidate accounts cannot be converted to recruiters.")
            if not self.instance.pk and (data.get("email") or data.get("password")):
                raise forms.ValidationError("Select an existing user OR enter new account details.")
        elif not self.instance.pk:
            email = (data.get("email") or "").lower()
            password = data.get("password")
            if not email or not password:
                raise forms.ValidationError(
                    "Enter an email and password, or select an existing user."
                )
            if User.objects.filter(username__iexact=email).exists():
                raise forms.ValidationError("This account exists. Select its user instead.")
            validate_password(password, User(username=email, email=email))
            data["email"] = email
        return data


@admin.register(RecruiterProfile)
class RecruiterProfileAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    form = RecruiterAdminForm
    list_display = [
        "full_name",
        "user",
        "company",
        "account_active",
        "is_approved",
        "approved_at",
        "approved_by",
    ]
    list_filter = ["is_approved", "user__is_active"]
    search_fields = ["full_name", "user__email"]
    readonly_fields = ["approved_at", "approved_by"]

    def get_fields(self, request, obj=None):
        fields = ["user", "full_name", "company", "is_approved", "approved_at", "approved_by"]
        return fields if obj else ["email", "password", *fields]

    @admin.display(boolean=True, description="Account active")
    def account_active(self, obj):
        return obj.user.is_active

    list_select_related = ("user", "approved_by")

    def get_fieldsets(self, request, obj=None):
        account = ("user",) if obj else ("email", "password", "user")
        return (
            (
                "Account",
                {
                    "fields": account,
                    "description": (
                        "Use an existing recruiter user or create a new account. "
                        "Approval is required for access."
                    ),
                },
            ),
            ("Recruiter", {"fields": ("full_name", "company")}),
            (
                "Access approval",
                {
                    "fields": ("is_approved", "approved_at", "approved_by"),
                    "description": "Clear approval to revoke access while preserving saved work.",
                },
            ),
        )

    def has_delete_permission(self, request, obj=None):
        # Revoke rather than cascading away saved recruiter work.
        return False

    def save_model(self, request, obj, form, change):
        old_approval = RecruiterProfile.objects.get(pk=obj.pk).is_approved if change else False
        if not obj.user_id:
            obj.user = User.objects.create_user(
                username=form.cleaned_data["email"],
                email=form.cleaned_data["email"],
                password=form.cleaned_data["password"],
            )
        UserRole.objects.get_or_create(user=obj.user, defaults={"role": UserRole.Role.RECRUITER})
        if obj.is_approved and not old_approval:
            obj.approved_by = request.user
            obj.approved_at = timezone.now()
        elif not obj.is_approved:
            obj.approved_by = None
            obj.approved_at = None
            Token.objects.filter(user=obj.user).delete()
        super().save_model(request, obj, form, change)


@admin.register(UserRole)
class UserRoleAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    pass


# Prevent delegated staff from acquiring approval privileges via User/Group edits.
admin.site.unregister(User)
admin.site.unregister(Group)


@admin.register(User)
class EnterUserAdmin(ReadOnlyForStaffAdminMixin, UserAdmin):
    def has_delete_permission(self, request, obj=None):
        return False

    list_display = ["username", "email", "is_active", "date_joined", "last_login"]
    list_filter = ["is_active", "date_joined"]
    search_fields = ["username", "email"]

    management_fields = (
        "username",
        "email",
        "first_name",
        "last_name",
        "is_active",
        "date_joined",
        "last_login",
    )

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.user.is_superuser:
            return queryset
        return queryset.filter(role_profile__role=UserRole.Role.CANDIDATE)

    def get_fields(self, request, obj=None):
        if request.user.is_superuser:
            return super().get_fields(request, obj)
        return self.management_fields

    def get_fieldsets(self, request, obj=None):
        if request.user.is_superuser:
            return tuple(
                (title, {**options, "fields": tuple(
                    field for field in options["fields"] if field != "password"
                )})
                for title, options in super().get_fieldsets(request, obj)
            )
        return ((None, {"fields": self.management_fields}),)

    def get_readonly_fields(self, request, obj=None):
        if request.user.is_superuser:
            return super().get_readonly_fields(request, obj)
        return self.management_fields


@admin.register(Group)
class EnterGroupAdmin(SuperuserOnlyAdminMixin, GroupAdmin):
    pass


@admin.register(CandidateProfile)
class CandidateProfileAdmin(ReadOnlyForStaffAdminMixin, admin.ModelAdmin):
    list_display = [
        "full_name",
        "profile_status",
        "visibility",
        "email_verified_at",
        "submission_consent_at",
        "submitted_at",
        "profile_updated_at",
    ]
    list_filter = ["profile_status", "visibility"]
    search_fields = ["full_name", "email", "user__email", "headline"]

    readonly_fields = (
        "candidate_preferences_summary",
        "email_verified_at",
        "submitted_at",
        "submission_consent_at",
        "submission_consent_version",
        "profile_updated_at",
    )
    list_select_related = ("user",)

    @admin.display(description="Saved candidate preferences")
    def candidate_preferences_summary(self, obj):
        if not obj:
            return "No saved preferences yet."
        preferences = obj.career_preferences or {}
        labels = {
            "availability": "Job search status",
            "desired_role": "Desired role",
            "standout_signal": "What stood out",
            "strongest_skills": "Strongest skills",
            "motivators": "Reasons to consider a new role",
            "custom_motivators": "Custom motivations",
            "exclusions": "Do not contact for",
            "custom_exclusions": "Custom exclusions",
            "preferred_locations": "Preferred locations",
            "portfolio_url": "Portfolio",
        }
        rows = []
        for key, value in preferences.items():
            if value in (None, "", []):
                continue
            display = (
                ", ".join(str(item) for item in value)
                if isinstance(value, list) else str(value)
            )
            rows.append((labels.get(key, key.replace("_", " ").capitalize()), display))
        if not rows:
            return "No saved preferences yet."
        return format_html("<table>{}</table>", format_html_join(
            "", "<tr><th style='text-align:left;vertical-align:top'>{}</th><td>{}</td></tr>", rows
        ))

    def get_fieldsets(self, request, obj=None):
        groups = {
            "Identity and contact": (
                "user",
                "full_name",
                "email",
                "phone",
                "registration_country_code",
            ),
            "Profile and experience": (
                "headline",
                "current_company",
                "location",
                "total_experience",
                "experience_provenance",
                "company_type",
                "industry",
                "summary",
                "skills",
                "education",
            ),
            "Application details": (
                "notice_period_days", "current_salary_lpa", "expected_salary_lpa",
                "work_preferences", "employment_type",
            ),
            "Personalised profile": (
                "meaningful_work", "build_lead_preference", "linkedin_url", "github_url",
                "candidate_preferences_summary", "career_preferences",
            ),
            "Sharing and submission": (
                "profile_status",
                "visibility",
                "email_verified_at",
                "submitted_at",
                "submission_consent_at",
                "submission_consent_version",
                "profile_updated_at",
            ),
        }
        used = {field for fields in groups.values() for field in fields}
        remaining = [
            field.name
            for field in CandidateProfile._meta.fields
            if field.name not in used and not field.primary_key
        ]
        return tuple((title, {"fields": fields}) for title, fields in groups.items()) + (
            ("Additional profile information", {"fields": remaining, "classes": ("collapse",)}),
        )


@admin.register(WorkExperience)
class WorkExperienceAdmin(ReadOnlyForStaffAdminMixin, admin.ModelAdmin):
    list_display = [
        "candidate",
        "company",
        "role",
        "date_label",
        "is_current",
        "confidence_status",
    ]
    list_filter = ["is_current", "confidence_status"]
    search_fields = ["candidate__full_name", "candidate__user__email", "company", "role"]
    management_fields = (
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
    )

    def get_fields(self, request, obj=None):
        if request.user.is_superuser:
            return super().get_fields(request, obj)
        return self.management_fields


@admin.register(Resume)
class ResumeAdmin(ReadOnlyForStaffAdminMixin, admin.ModelAdmin):
    list_display = [
        "candidate",
        "original_name",
        "version",
        "processing_status",
        "scan_status",
        "uploaded_at",
        "processing_updated_at",
    ]
    list_filter = ["processing_status", "scan_status", "uploaded_at"]
    search_fields = ["candidate__full_name", "candidate__user__email", "original_name"]
    management_fields = (
        "candidate",
        "original_name",
        "version",
        "processing_status",
        "scan_status",
        "uploaded_at",
        "processing_updated_at",
    )

    def get_fields(self, request, obj=None):
        if request.user.is_superuser:
            return super().get_fields(request, obj)
        return self.management_fields


admin.site.register(
    [
        Project,
        Search,
        ProfileView,
        CandidateStatus,
        CandidateUpdateNotification,
    ]
)


@admin.register(CareerApplication)
class CareerApplicationAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = ["name", "email", "created_at"]
    search_fields = ["name", "email"]
    readonly_fields = [
        "name",
        "email",
        "phone",
        "linkedin",
        "motivation",
        "original_filename",
        "created_at",
        "download_resume",
    ]
    exclude = ["resume"]

    def has_add_permission(self, request):
        return False

    def get_urls(self):
        return [
            path(
                "<int:object_id>/resume/",
                self.admin_site.admin_view(self.resume_download),
                name="talent_careerapplication_resume",
            )
        ] + super().get_urls()

    @admin.display(description="Resume")
    def download_resume(self, obj):
        url = reverse("admin:talent_careerapplication_resume", args=[obj.pk])
        return format_html('<a href="{}">Download {}</a>', url, obj.original_filename)

    def resume_download(self, request, object_id):
        if not self.has_view_permission(request):
            raise PermissionDenied
        obj = self.get_object(request, object_id)
        if not obj:
            raise Http404
        response = FileResponse(
            obj.resume.open("rb"), as_attachment=True, filename=obj.original_filename
        )
        response["Cache-Control"] = "no-store"
        return response


@admin.register(OpportunityApplication)
class OpportunityApplicationAdmin(ReadOnlyForStaffAdminMixin, admin.ModelAdmin):
    list_display = ("id", "candidate_name", "candidate_email", "opportunity_id", "created_at")
    list_display_links = ("id", "candidate_name")
    list_filter = ("opportunity_id", "created_at")
    search_fields = ("candidate__full_name", "candidate__email", "opportunity_id")
    readonly_fields = (
        "candidate_details",
        "candidate_email",
        "opportunity_id",
        "note",
        "created_at",
    )
    list_select_related = ("candidate",)
    ordering = ("-created_at",)
    fieldsets = (
        (
            "Submitted application",
            {"fields": ("candidate_details", "candidate_email", "opportunity_id", "note")},
        ),
        ("Submission date", {"fields": ("created_at",)}),
    )

    @admin.display(description="Candidate", ordering="candidate__full_name")
    def candidate_name(self, obj):
        return obj.candidate.full_name or obj.candidate.email or f"Candidate #{obj.candidate_id}"

    @admin.display(description="Email", ordering="candidate__email")
    def candidate_email(self, obj):
        return obj.candidate.email or "Not provided"

    @admin.display(description="Candidate profile")
    def candidate_details(self, obj):
        return format_html(
            '<a href="{}">{} — View candidate profile</a>',
            reverse("admin:talent_candidateprofile_change", args=[obj.candidate_id]),
            self.candidate_name(obj),
        )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ResumeProcessingJob)
class ResumeProcessingJobAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "state",
        "attempts",
        "max_attempts",
        "safe_error",
        "created_at",
        "updated_at",
    )
    list_filter = ("state", "created_at")
    search_fields = ("=id", "=resume_id")
    ordering = ("-updated_at",)
    actions = None
    fields = (
        "id",
        "resume_id",
        "state",
        "phase",
        "attempts",
        "max_attempts",
        "safe_error",
        "available_at",
        "locked_at",
        "enqueued_at",
        "completed_at",
        "created_at",
        "updated_at",
    )
    readonly_fields = fields

    @admin.display(description="Error category")
    def safe_error(self, obj):
        # Never render raw exceptions, which may contain document or provider data.
        if not obj.last_error:
            return "None recorded"
        if obj.last_error == "Resume processing attempt limit reached.":
            return "Attempt limit reached"
        return "Processing error — restricted diagnostic review required"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(ExternalIdentity)
class ExternalIdentityAdmin(ReadOnlyForStaffAdminMixin, admin.ModelAdmin):
    list_display = ("id", "user", "provider", "created_at")
    list_filter = ("provider",)
    search_fields = ("user__email", "subject")
    ordering = ("-created_at",)
    readonly_fields = ("user", "provider", "issuer", "subject", "created_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LegalAcceptance)
class LegalAcceptanceAdmin(ReadOnlyForStaffAdminMixin, admin.ModelAdmin):
    list_display = ("id", "user", "purpose", "version", "accepted_at", "account_closed_at")
    list_filter = ("purpose", "unpublished", "accepted_at")
    search_fields = ("user__email", "version", "purpose")
    ordering = ("-accepted_at",)
    readonly_fields = (
        "user",
        "subject_user_id",
        "subject_joined_at",
        "purpose",
        "version",
        "document_sha256",
        "accepted_at",
        "account_closed_at",
        "earliest_disposition_at",
        "unpublished",
    )
    exclude = ("document_text",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(GoogleSignupEvidence)
class GoogleSignupEvidenceAdmin(ReadOnlyForStaffAdminMixin, admin.ModelAdmin):
    list_display = (
        "action_id",
        "subject_user",
        "method",
        "received_at",
        "age_self_declared",
        "country_code",
        "notice_version",
    )
    list_filter = ("method", "age_self_declared", "received_at")
    search_fields = ("subject_user__email", "action_id", "notice_version", "privacy_version")
    ordering = ("-received_at",)
    readonly_fields = (
        "subject_user",
        "action_id",
        "terms_acceptance",
        "age_acceptance",
        "method",
        "received_at",
        "account_created_at",
        "committed_at",
        "notice_version",
        "notice_sha256",
        "privacy_version",
        "privacy_sha256",
        "country_code",
        "age_self_declared",
        "approval_sha256",
    )
    exclude = ("notice_text", "privacy_text")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


# Install the permission-scoped workspace after legacy registration helpers are available.
from .admin_workspace import install_workspace  # noqa: E402

install_workspace(admin.site)

from .staff_team import install_team  # noqa: E402

install_team(admin.site)

from .job_publishing import install_job_publishing  # noqa: E402

install_job_publishing(admin.site)

from .staff_sections import install_section_guards  # noqa: E402

install_section_guards(admin.site)

from .candidate_import import install_candidate_import  # noqa: E402

install_candidate_import(admin.site)
