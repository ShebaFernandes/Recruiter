"""Restricted field review on existing admin detail pages; no public diagnostics."""

from django.conf import settings
from django.contrib import admin, messages
from django.contrib.admin.models import CHANGE, LogEntry
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import format_html

from .models import CandidateProfile, CareerApplication
from .resume_fields import FIELDS


class ExtractionReviewAdminMixin:
    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if isinstance(obj, CareerApplication):
            from .resume_field_jobs import protect_career_fields

            protect_career_fields(obj, form.changed_data)

    def can_review_extraction(self, request, obj=None):
        return (
            settings.RESUME_HYBRID_ENABLED
            and self.has_view_permission(request, obj)
            and request.user.has_perm("talent.review_resume_extraction")
        )

    def get_urls(self):
        info = (self.model._meta.app_label, self.model._meta.model_name)
        return [
            path(
                "<path:object_id>/extraction/",
                self.admin_site.admin_view(self.extraction_review),
                name="%s_%s_extraction" % info,
            )
        ] + super().get_urls()

    @admin.display(description="Resume extraction")
    def extraction_status(self, obj):
        info = (self.model._meta.app_label, self.model._meta.model_name)
        return format_html(
            '<a href="{}">Review extraction status and sources</a>',
            reverse("admin:%s_%s_extraction" % info, args=[obj.pk]),
        )

    def extraction_review(self, request, object_id):
        obj = self.get_object(request, object_id)
        if obj is None:
            raise Http404
        if not self.can_review_extraction(request, obj):
            raise PermissionDenied
        relation = obj.resumes if isinstance(obj, CandidateProfile) else obj.resume_versions
        resume = relation.order_by("-version", "-pk").first()
        run = resume.field_runs.order_by("-created_at").first() if resume else None
        if request.method == "POST":
            if not self.has_change_permission(request, obj):
                raise PermissionDenied
            from .resume_field_jobs import approve_run, enqueue_reprocess, rollback_run

            action = request.POST.get("action")
            if action in {"missing", "review"}:
                try:
                    expected = int(request.POST.get("resume_version", "1"))
                except ValueError:
                    raise PermissionDenied from None
                outcome = enqueue_reprocess(
                    obj,
                    mode=action,
                    expected_version=expected,
                    retry_failed=request.POST.get("retry_unresolved") == "yes",
                )
                self.message_user(request, "Extraction request: " + outcome, messages.INFO)
            elif (
                action in {"approve", "rollback"}
                and run
                and str(run.pk) == request.POST.get("run_id")
            ):
                changed = (
                    approve_run(run, request.POST.getlist("fields"))
                    if action == "approve"
                    else rollback_run(run)
                )
                self.message_user(
                    request,
                    f"{len(changed)} fields updated; protected or changed fields were preserved.",
                    messages.INFO,
                )
            else:
                raise PermissionDenied
            LogEntry.objects.log_actions(
                user_id=request.user.pk,
                queryset=self.model.objects.filter(pk=obj.pk),
                action_flag=CHANGE,
                change_message="Restricted resume extraction action: " + action,
            )
            return HttpResponseRedirect(request.path)
        data = resume.extracted_data.get("_hybrid_fields", {}) if resume else {}
        labels = {"headline": "Current designation", "skills": "Skills", "education": "Education"}
        rows = []
        for key in FIELDS:
            proposal = run.proposed_values.get(key) if run else None
            values = [data.get("designation", {})] if key == "headline" else data.get(key, [])
            rows.append(
                {
                    "key": key,
                    "label": labels[key],
                    "quality": data.get("assessments", {}).get(key, {}),
                    "proposal": "; ".join(proposal) if isinstance(proposal, list) else proposal,
                    "evidence": list(
                        dict.fromkeys(
                            row.get("evidence", "") for row in values if row.get("evidence")
                        )
                    ),
                }
            )
        return TemplateResponse(
            request,
            "admin/enter/resume_field_review.html",
            {
                **self.admin_site.each_context(request),
                "opts": self.model._meta,
                "title": "Resume extraction review",
                "object": obj,
                "resume": resume,
                "run": run,
                "field_rows": rows,
                "can_change": self.has_change_permission(request, obj),
            },
        )
