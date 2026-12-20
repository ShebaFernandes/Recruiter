"""Draft/snapshot publication, isolated from the original reviewed source catalog."""

import copy
import re
import uuid
from types import MethodType

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from .account_recovery import recovery_quarantined
from .job_duplicates import DuplicateJobWarning, lock_job_writes, review_duplicates
from .models import OpportunityPosting, OpportunityPublicationEvent
from .staff_team import is_team_admin

CATEGORIES = (
    "Engineering",
    "AI & ML",
    "Product & Design",
    "Business & GTM",
    "Founding & 0→1",
    "Leadership",
)
INDUSTRIES = (
    "Not specified",
    "AI Strategy",
    "Ecommerce",
    "Financial Services",
    "Gaming",
    "Healthcare & Healthtech",
    "Software / SaaS",
    "Wellness & Healthtech",
)
LIST_FIELDS = ("skills", "interviews", "expect", "techEnvironment")
LABELS = {
    "title": "Job title",
    "salary": "Compensation",
    "location": "Location",
    "experience": "Experience",
    "description": "The role",
    "standout": "What will make you stand out",
    "mismatch": "Who this role may not be right for",
    "skills": "Non-negotiables",
    "interviews": "Interviews are likely to go deep on",
    "expect": "Expect to discuss",
    "techEnvironment": "Tech environment (optional)",
}


def require_publisher(user):
    if not user.is_authenticated or not is_team_admin(user) or recovery_quarantined():
        raise PermissionDenied


class JobForm(forms.Form):
    version = forms.IntegerField(min_value=0, widget=forms.HiddenInput, initial=0)
    title = forms.CharField(max_length=200, label=LABELS["title"])
    salary = forms.CharField(
        max_length=100,
        required=False,
        label="Compensation",
        help_text="For example: 70 LPA or ₹40–55 LPA",
    )
    location = forms.CharField(max_length=200, required=False, help_text="For example: Bengaluru")
    experience = forms.CharField(
        max_length=80, required=False, help_text="For example: 7+ Years or 5–8 Years"
    )
    mode = forms.ChoiceField(
        choices=[("", "Choose work mode")]
        + [(v, v) for v in ("WFO", "Hybrid", "Remote", "WFO / Remote")],
        required=False,
        label="Work mode",
    )
    category = forms.ChoiceField(
        choices=[("", "Choose category")] + [(v, v) for v in CATEGORIES], required=False
    )
    industry = forms.ChoiceField(choices=[(v, v) for v in INDUSTRIES], initial="Not specified")
    description = forms.CharField(
        required=False, max_length=12000, widget=forms.Textarea, label=LABELS["description"]
    )
    skills = forms.CharField(
        required=False,
        max_length=8000,
        widget=forms.Textarea,
        label=LABELS["skills"],
        help_text="One tag per line, or separate with ·",
    )
    standout = forms.CharField(
        required=False, max_length=12000, widget=forms.Textarea, label=LABELS["standout"]
    )
    mismatch = forms.CharField(
        required=False, max_length=12000, widget=forms.Textarea, label=LABELS["mismatch"]
    )
    interviews = forms.CharField(
        required=False,
        max_length=8000,
        widget=forms.Textarea,
        label=LABELS["interviews"],
        help_text="One tag per line",
    )
    expect = forms.CharField(
        required=False,
        max_length=12000,
        widget=forms.Textarea,
        label=LABELS["expect"],
        help_text="One bullet point per line",
    )
    techEnvironment = forms.CharField(
        required=False,
        max_length=8000,
        widget=forms.Textarea,
        label=LABELS["techEnvironment"],
        help_text="One tag per line",
    )

    def clean(self):
        values = super().clean()
        for name in LIST_FIELDS:
            items = list(
                dict.fromkeys(
                    line.strip().removeprefix("- ").removeprefix("• ")
                    for line in re.split(r"[\n·]", values.get(name, ""))
                    if line.strip()
                )
            )
            if len(items) > 40 or any(len(v) > 500 for v in items):
                self.add_error(name, "Use up to 40 items, each no longer than 500 characters.")
            values[name] = items
        return values

    def payload(self):
        result = {key: value for key, value in self.cleaned_data.items() if key != "version"}
        result.update(
            domain=result.get("category", ""), mismatchHeading="WHO THIS ROLE MAY NOT BE RIGHT FOR"
        )
        return result

    def validate_publication(self):
        for field in (
            "salary",
            "location",
            "experience",
            "mode",
            "category",
            "description",
            "skills",
            "standout",
            "mismatch",
            "interviews",
            "expect",
        ):
            if not self.cleaned_data.get(field):
                self.add_error(field, "Complete this field before publishing.")
        experience = self.cleaned_data.get("experience", "")
        if experience and not re.fullmatch(
            r"\d+(?:\.\d+)?\s*(?:\+|[–—-]\s*\d+(?:\.\d+)?)?\s+years?", experience, re.I
        ):
            self.add_error("experience", "Use a format such as 7+ Years or 5–8 Years.")
        return not self.errors


def form_initial(posting):
    result = copy.deepcopy(posting.draft)
    for key in LIST_FIELDS:
        result[key] = "\n".join(result.get(key, []))
    result["version"] = posting.version
    return result


def published_additions():
    # Import-time callers use source_catalog(). Runtime callers see a fresh DB snapshot.
    return [
        {**row.published, "id": row.reference}
        for row in OpportunityPosting.objects.filter(
            state="published", published__isnull=False
        ).order_by("created_at", "pk")
    ]


@require_GET
@never_cache
def public_jobs(request):
    return JsonResponse({"jobs": published_additions()})


@require_GET
@never_cache
def preview_job(request, reference):
    require_publisher(request.user)
    try:
        posting = OpportunityPosting.objects.get(reference=reference)
    except OpportunityPosting.DoesNotExist as exc:
        raise Http404 from exc
    return JsonResponse({"job": {**posting.draft, "id": posting.reference}, "preview": True})


@transaction.atomic
def save_job(actor, form, action, reference=None, *, duplicate_confirmation=""):
    # Check fresh authority under a lock; lock the row for stale-write/racing publish protection.
    actor = User.objects.select_for_update().get(pk=actor.pk)
    require_publisher(actor)
    lock_job_writes()
    if action not in {"save", "preview", "publish", "close"}:
        raise forms.ValidationError("Choose a valid job action.")
    if action == "publish" and not form.validate_publication():
        raise forms.ValidationError("Complete all required publication details.")
    if reference:
        try:
            posting = OpportunityPosting.objects.select_for_update().get(reference=reference)
        except OpportunityPosting.DoesNotExist as exc:
            raise Http404 from exc
        if posting.version != form.cleaned_data["version"]:
            raise forms.ValidationError("This job changed in another tab. Reload before saving.")
    else:
        if action == "close":
            raise forms.ValidationError("Save the job first.")
        posting = OpportunityPosting(
            reference="job-"
            + slugify(form.cleaned_data["title"])[:60]
            + "-"
            + uuid.uuid4().hex[:12],
            version=0,
        )
    payload = form.payload()
    reviewed_matches = []
    if action == "publish":
        reviewed_matches = review_duplicates(
            actor, payload, reference, form.cleaned_data["version"], duplicate_confirmation
        )
    posting.draft = payload
    if action == "publish":
        posting.published = copy.deepcopy(posting.draft)
        posting.state = "published"
        posting.published_at = timezone.now()
    elif action == "close":
        posting.state = "closed"
    posting.version += 1
    posting.updated_by = actor
    posting.save()
    audit_payload = copy.deepcopy(posting.draft)
    if reviewed_matches:
        audit_payload["_duplicate_review"] = {
            "matching_references": reviewed_matches,
            "confirmed_by": actor.pk,
        }
    OpportunityPublicationEvent.objects.create(
        posting=posting, actor=actor, action=action, version=posting.version, payload=audit_payload
    )
    return posting


def install_job_publishing(site):
    original_urls, original_context = site.get_urls, site.each_context

    def each_context(request):
        context = original_context(request)
        context["enter_manage_jobs"] = is_team_admin(request.user)
        return context

    @require_GET
    @never_cache
    def listing(request):
        require_publisher(request.user)
        from .candidate_discovery import source_catalog

        return TemplateResponse(
            request,
            "admin/enter/jobs.html",
            {
                **site.each_context(request),
                "title": "Jobs",
                "postings": [
                    {"row": row, "title": row.draft.get("title", "Untitled job")}
                    for row in OpportunityPosting.objects.select_related("updated_by")
                ],
                "original_jobs": source_catalog(),
            },
        )

    @require_http_methods(["GET", "POST"])
    @never_cache
    def editor(request, reference=None):
        require_publisher(request.user)
        posting = None
        duplicate_warning = None
        if reference:
            try:
                posting = OpportunityPosting.objects.get(reference=reference)
            except OpportunityPosting.DoesNotExist as exc:
                raise Http404 from exc
        form = JobForm(
            request.POST if request.method == "POST" else None,
            initial=form_initial(posting) if posting else {"version": 0},
        )
        if request.method == "POST" and form.is_valid():
            action = request.POST.get("intent", "save")
            if action != "publish" or form.validate_publication():
                try:
                    posting = save_job(
                        request.user,
                        form,
                        action,
                        reference,
                        duplicate_confirmation=request.POST.get("duplicate_confirmation", ""),
                    )
                except DuplicateJobWarning as warning:
                    duplicate_warning = warning
                except forms.ValidationError as exc:
                    form.add_error(None, exc)
                else:
                    if action == "preview":
                        return redirect(
                            settings.FRONTEND_URL.rstrip("/")
                            + "/opportunities/"
                            + posting.reference
                            + "?preview-job="
                            + posting.reference
                        )
                    messages.success(
                        request,
                        {
                            "publish": "Job published on Opportunities.",
                            "close": "Job closed. Existing applications are kept.",
                        }.get(action, "Draft saved. The live listing is unchanged."),
                    )
                    return redirect(reverse("admin:enter_job_edit", args=[posting.reference]))
        return TemplateResponse(
            request,
            "admin/enter/job_editor.html",
            {
                **site.each_context(request),
                "title": "Edit job" if posting else "Add job",
                "form": form,
                "posting": posting,
                "duplicate_warning": duplicate_warning,
            },
        )

    def urls(self):
        return [
            path("jobs/", site.admin_view(listing), name="enter_jobs"),
            path("jobs/add/", site.admin_view(editor), name="enter_job_add"),
            path("jobs/<slug:reference>/", site.admin_view(editor), name="enter_job_edit"),
        ] + original_urls()

    site.each_context = each_context
    site.get_urls = MethodType(urls, site)
