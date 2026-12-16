"""Permission-scoped spreadsheet edits with per-cell conflict checks and admin audit."""
import hashlib
import json

from django import forms
from django.contrib.admin.models import CHANGE, LogEntry
from django.core.exceptions import PermissionDenied
from django.core.validators import URLValidator
from django.db import connection, transaction
from django.http import Http404, JsonResponse
from django.urls import path
from django.utils import timezone
from django.utils.html import escape
from django.utils.safestring import SafeData

from .models import CandidateProfile, CareerApplication
from .staff_sections import candidate_scope

PROFILE_FIELDS = {
    'resume_name': 'full_name', 'company_display': 'current_company',
    'designation_display': 'headline', 'experience_display': 'total_experience',
    'current_ctc_display': 'current_salary_lpa', 'expected_ctc_display': 'expected_salary_lpa',
    'notice_display': 'notice_period_days', 'skills_display': 'skills',
    'education_display': 'education', 'work_preferences_display': 'work_preferences',
    'recruiter_comments': 'recruiter_comments', 'change_reason': 'change_reason',
    'screening_status': 'screening_status', 'application_locations': 'location',
    'profile_links': 'contacts',
}
CAREER_FIELDS = {
    "designation_display": "headline",
    "skills_display": "skills",
    "education_display": "education",
    "company_display": "current_company",
    "application_locations": "current_location",
    "experience_display": "total_experience",
    "notice_display": "notice_period_days",
    "name_link": "name",
    "profile_links": "contacts",
    "current_ctc_lpa": "current_ctc",
    "expected_ctc_lpa": "expected_ctc",
    "internal_note": "internal_note",
    "change_reason": "change_reason",
    "review_status": "review_status",
}
LIST_FIELDS = {'skills', 'education', 'work_preferences', 'preferred_locations'}
CONTACT_FIELDS = ('email', 'phone', 'linkedin_url', 'github_url')
STATUS = [('', 'Choose status'), ('new', 'New'), ('under_review', 'Under Review'),
          ('shortlisted', 'Shortlisted'), ('rejected', 'Rejected')]


def stored_value(obj, field):
    if field == 'contacts':
        keys = (CONTACT_FIELDS if isinstance(obj, CandidateProfile)
                else ('email', 'phone', 'linkedin'))
        return {key: getattr(obj, key) for key in keys}
    if field == 'preferred_locations':
        return (obj.career_preferences or {}).get(field, [])
    value = getattr(obj, field)
    return str(value) if value is not None and field in {
        'total_experience', 'current_salary_lpa', 'expected_salary_lpa'} else value


def version(obj, field):
    data = json.dumps(stored_value(obj, field), sort_keys=True, default=str)
    return hashlib.sha256(data.encode()).hexdigest()


def widget(field, obj):
    labels = {f.name: f.verbose_name.capitalize() for f in obj._meta.fields}
    label = labels.get(field, 'Location' if field == 'preferred_locations' else 'Contact details')
    spec = {'name': 'value', 'label': label, 'type': 'text'}
    if field in {'screening_status', 'review_status'}:
        return {**spec, 'type': 'select', 'options': STATUS[1:]}
    if field in LIST_FIELDS or field in {'recruiter_comments', 'internal_note', 'change_reason'}:
        return {**spec, 'type': 'textarea',
                'help': 'One item per line' if field in LIST_FIELDS else ''}
    if field in {'total_experience', 'current_salary_lpa', 'expected_salary_lpa',
                 'current_ctc', 'expected_ctc', 'notice_period_days'}:
        return {**spec, 'type': 'number', 'step': '1' if field == 'notice_period_days'
                else '0.1' if field == 'total_experience' else '0.01'}
    return spec


def clean(field, value, obj):
    if field == 'contacts':
        if not isinstance(value, dict):
            raise forms.ValidationError('Enter contact details.')
        keys = (CONTACT_FIELDS if isinstance(obj, CandidateProfile)
                else ('email', 'phone', 'linkedin'))
        result = {}
        for key in keys:
            raw = value.get(key, '')
            required = key == 'email' and isinstance(obj, CareerApplication)
            maximum = obj._meta.get_field(key).max_length or 500
            f = forms.EmailField(required=required, max_length=maximum) if key == 'email' else (
                forms.CharField(required=False, max_length=maximum))
            text = f.clean(raw)
            if key == 'phone' and text:
                from rest_framework.exceptions import ValidationError

                from .contact_fields import normalize_phone
                try:
                    text = normalize_phone(text)
                except ValidationError as error:
                    raise forms.ValidationError('Enter a valid 10-digit phone number.') from error
            if key not in {'phone', 'email'} and text:
                URLValidator(schemes=['https', 'http'])(text)
            result[key] = text
        return result
    if field in LIST_FIELDS:
        text = forms.CharField(required=False, max_length=10000).clean(value)
        items = list(dict.fromkeys(x.strip() for x in text.splitlines() if x.strip()))
        if field != 'skills' and len(items) > 50:
            raise forms.ValidationError('Use up to 50 short entries, one per line.')
        if any(len(x) > (1000 if field == 'education' else 200) for x in items):
            raise forms.ValidationError('Use short entries, one per line.')
        return items
    if field in {'screening_status', 'review_status'}:
        return forms.ChoiceField(choices=STATUS[1:]).clean(value)
    if field == 'notice_period_days':
        return forms.IntegerField(required=False, min_value=0, max_value=365).clean(value)
    if field == 'total_experience':
        return forms.DecimalField(min_value=0, max_value=70, decimal_places=1).clean(value)
    if field in {'current_salary_lpa', 'expected_salary_lpa', 'current_ctc', 'expected_ctc'}:
        result = forms.DecimalField(required=False, min_value=0, max_digits=7,
                                    decimal_places=2).clean(value)
        return (str(result) if result is not None else '') if isinstance(
            obj, CareerApplication) else result
    if field in {'location', 'current_location'}:
        from .current_location import validate_current_location
        text = forms.CharField(required=False, max_length=120).clean(value)
        if text:
            from rest_framework.exceptions import ValidationError
            try:
                validate_current_location(text)
            except ValidationError as error:
                raise forms.ValidationError('Enter one current city.') from error
        return text
    maximum = 10000 if field in {'recruiter_comments', 'internal_note', 'change_reason'} else (
        240 if field == 'headline' else 180)
    return forms.CharField(required=field in {'name', 'full_name'}, max_length=maximum).clean(value)


def target(model_admin, request, object_id, column, *, lock=False):
    qs = model_admin.model.objects.all()
    if model_admin.model == CandidateProfile:
        qs = candidate_scope(request.user, qs)
    if lock:
        qs = qs.select_for_update()
    obj = qs.filter(pk=object_id).first()
    if obj is None:
        raise Http404
    if not model_admin.has_view_permission(request, obj):
        raise PermissionDenied
    mapping = PROFILE_FIELDS if isinstance(obj, CandidateProfile) else CAREER_FIELDS
    if column in mapping:
        return obj, mapping[column], model_admin
    if isinstance(obj, CareerApplication) and column in PROFILE_FIELDS:
        profile_admin = model_admin.admin_site._registry[CandidateProfile]
        if not profile_admin.has_view_permission(request):
            raise PermissionDenied
        profiles = candidate_scope(request.user, CandidateProfile.objects.filter(email__iexact=obj.email))
        if lock:
            profiles = profiles.select_for_update()
        profiles = list(profiles[:2])
        if len(profiles) == 1:
            return profiles[0], PROFILE_FIELDS[column], profile_admin
    raise forms.ValidationError('This cell is read-only.')


def sheet_cell(model_admin, request, object_id):
    if request.method not in {'GET', 'POST'}:
        return JsonResponse({'detail': 'Method not allowed.'}, status=405)
    if request.method == 'POST':
        try:
            if len(request.body) > 24000:
                raise ValueError
            data = json.loads(request.body)
            if (not isinstance(data, dict) or 'value' not in data
                    or not isinstance(data.get('version'), str)):
                raise ValueError
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({'detail': 'Enter a valid cell value.'}, status=400)
    else:
        data = request.GET
    column = data.get('column', '')
    if not isinstance(column, str):
        return JsonResponse({'detail': 'Choose a valid column.'}, status=400)
    try:
        with transaction.atomic():
            obj, field, owner = target(model_admin, request, object_id, column,
                                       lock=request.method == 'POST')
            if not model_admin.has_change_permission(request) or not owner.has_change_permission(
                request, obj
            ):
                raise PermissionDenied
            if request.method == 'POST':
                if data.get('version') != version(obj, field):
                    return JsonResponse({'detail': 'Another recruiter changed this cell. '
                                         'Cancel and reopen it to see the latest value.'},
                                        status=409)
                value = clean(field, data.get('value'), obj)
                current = stored_value(obj, field)
                if field in LIST_FIELDS and isinstance(current, list):
                    if data['value'] == '\n'.join(str(x) for x in current):
                        value = current
                changed = []
                if field == 'contacts':
                    if isinstance(obj, CareerApplication) and value['email'] != obj.email:
                        key = int.from_bytes(hashlib.sha256((value['email'].lower() + '\0'
                            + obj.position.casefold()).encode()).digest()[:8], 'big', signed=True)
                        with connection.cursor() as cursor:
                            cursor.execute('SELECT pg_advisory_xact_lock(%s)', [key])
                        if CareerApplication.objects.filter(email__iexact=value['email'],
                            position__iexact=obj.position).exclude(pk=obj.pk).exists():
                            raise forms.ValidationError(
                                'This candidate already applied for this job.')
                    for key, item in value.items():
                        if getattr(obj, key) != item:
                            setattr(obj, key, item)
                            changed.append(key)
                elif field == 'preferred_locations':
                    if stored_value(obj, field) != value:
                        obj.career_preferences = {**(obj.career_preferences or {}), field: value}
                        changed.append('career_preferences')
                elif getattr(obj, field) != value or (
                    field in {'current_company', 'headline', 'education'} and not value
                ):
                    setattr(obj, field, value)
                    changed.append(field)
                    if field == 'total_experience' and isinstance(obj, CandidateProfile):
                        obj.experience_provenance = 'admin_review'
                        changed.append('experience_provenance')
                if changed:
                    if isinstance(obj, CandidateProfile):
                        changed.append('profile_updated_at')
                    elif field in {'internal_note', 'change_reason', 'review_status'}:
                        obj.reviewed_at = timezone.now()
                        changed.append('reviewed_at')
                    obj.save(update_fields=changed)
                    if isinstance(obj, CareerApplication):
                        from .resume_field_jobs import protect_career_fields
                        protect_career_fields(obj, changed)
                    if isinstance(obj, CandidateProfile):
                        from .candidate_experience import record_candidate_edits
                        record_candidate_edits(obj, changed)
                    LogEntry.objects.log_actions(user_id=request.user.pk,
                        queryset=type(obj).objects.filter(pk=obj.pk), action_flag=CHANGE,
                        change_message=[{'changed': {'fields': [field]}}])
            value = stored_value(obj, field)
            if isinstance(obj, CandidateProfile) and field in {'current_company', 'headline', 'education'} and not value:
                obj.admin_column_resumes = list(obj.resumes.order_by('-uploaded_at', '-pk')[:1])
                value = owner.resume_value(obj, field) or ([] if field == 'education' else '')
            if field in LIST_FIELDS:
                value = '\n'.join(str(x) for x in value or [])
            if field == 'contacts':
                fields = [{'name': key, 'label': key.replace('_url', '').capitalize(),
                           'type': ('email' if key == 'email' else
                                    'tel' if key == 'phone' else 'url')}
                          for key in value]
            else:
                fields = [widget(field, obj)]
            display = getattr(owner, column, None)
            if callable(display):
                rendered = display(obj)
                html = str(rendered if isinstance(rendered, SafeData) else escape(rendered))
            else:
                getter = getattr(obj, 'get_' + field + '_display', None)
                html = str(escape(getter() if getter else value or ''))
            return JsonResponse({'value': value, 'html': html,
                                 'version': version(obj, field), 'fields': fields,
                                 'column': column, 'saved': request.method == 'POST'})
    except forms.ValidationError as error:
        return JsonResponse({'detail': ' '.join(error.messages)}, status=400)


class SpreadsheetEditingMixin:
    def get_urls(self):
        opts = self.model._meta
        return [path('<int:object_id>/sheet-cell/', self.admin_site.admin_view(self.sheet_cell),
                     name=f'{opts.app_label}_{opts.model_name}_sheet_cell')] + super().get_urls()

    def sheet_cell(self, request, object_id):
        return sheet_cell(self, request, object_id)
