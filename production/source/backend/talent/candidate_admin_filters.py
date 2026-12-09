"""Read-only candidate list filters, separate from private career preferences."""
import re

from django import forms
from django.contrib.admin.views.main import ChangeList
from django.db.models import Q

FILTER_KEYS = ("skill_terms", "min_years", "max_years", "college", "notice", "location_term",
               "role_term", "ctc_kind", "min_ctc", "max_ctc", "profile_status__exact")


class CandidateFilterForm(forms.Form):
    profile_status__exact = forms.ChoiceField(
        required=False, label="Profile status",
        choices=(("", "All candidates"), ("draft", "Draft"), ("submitted", "Submitted")),
    )
    skill_terms = forms.CharField(
        required=False, max_length=200, label="Skills",
        widget=forms.TextInput(attrs={"placeholder": "Java or React Native, iOS"}),
    )
    min_years = forms.DecimalField(
        required=False, min_value=0, max_value=99, decimal_places=1,
        label="Min. experience", widget=forms.NumberInput(attrs={"step": "0.1"}),
    )
    max_years = forms.DecimalField(
        required=False, min_value=0, max_value=99, decimal_places=1,
        label="Max. experience", widget=forms.NumberInput(attrs={"step": "0.1"}),
    )

    college = forms.CharField(required=False, max_length=150, label="College",
                              widget=forms.TextInput(
                                  attrs={"placeholder": "College or university"}))
    notice = forms.ChoiceField(required=False, label="Notice period", choices=(
        ("", "Any notice period"), ("0", "Immediate"), ("15", "Up to 15 days"),
        ("30", "Up to 30 days"), ("60", "Up to 60 days"), ("90", "Up to 90 days"),
        ("90plus", "Over 90 days"),
    ))
    location_term = forms.CharField(required=False, max_length=150, label="Location",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Bengaluru"}))
    role_term = forms.CharField(required=False, max_length=150, label="Roles",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Backend Engineer"}))
    ctc_kind = forms.ChoiceField(required=False, label="CTC type", choices=(
        ("current", "Current CTC"), ("expected", "Expected CTC"),
    ))
    min_ctc = forms.DecimalField(required=False, min_value=0, max_value=10000,
        decimal_places=2, label="Minimum",
        widget=forms.NumberInput(attrs={"step": "0.01", "placeholder": "Min"}))
    max_ctc = forms.DecimalField(required=False, min_value=0, max_value=10000,
        decimal_places=2, label="Maximum",
        widget=forms.NumberInput(attrs={"step": "0.01", "placeholder": "Max"}))

    def clean(self):
        data = super().clean()
        low, high = data.get("min_years"), data.get("max_years")
        if low is not None and high is not None and low > high:
            raise forms.ValidationError("Minimum experience must not exceed maximum experience.")
        low, high = data.get("min_ctc"), data.get("max_ctc")
        if low is not None and high is not None and low > high:
            raise forms.ValidationError("Minimum CTC must not exceed maximum CTC.")
        return data

    def filter_queryset(self, queryset):
        if not self.is_valid():
            return queryset.none()
        data = self.cleaned_data
        if data["profile_status__exact"]:
            queryset = queryset.filter(profile_status=data["profile_status__exact"])
        for skill in data["skill_terms"].split(","):
            if skill.strip():
                # Escape user input; whole words exclude JavaScript when searching Java.
                pattern = r"\m" + r"[[:space:]-]+".join(
                    re.escape(word) for word in skill.strip().split()
                ) + r"\M"
                queryset = queryset.filter(skills__iregex=pattern)
        if data["min_years"] is not None or data["max_years"] is not None:
            queryset = queryset.filter(
                Q(total_experience__gt=0) | ~Q(experience_provenance="unknown")
            )
        if data["min_years"] is not None:
            queryset = queryset.filter(total_experience__gte=data["min_years"])
        if data["max_years"] is not None:
            queryset = queryset.filter(total_experience__lte=data["max_years"])
        if data["college"]:
            queryset = queryset.filter(education__icontains=data["college"])
        if data["location_term"]:
            queryset = queryset.filter(
                career_preferences__preferred_locations__icontains=data["location_term"]
            )
        if data["notice"] == "90plus":
            queryset = queryset.filter(notice_period_days__gt=90)
        elif data["notice"]:
            queryset = queryset.filter(notice_period_days__lte=int(data["notice"]))
        if data["role_term"]:
            from .models import OpportunityApplication
            from .opportunity_catalog import OPPORTUNITY_TITLES

            term = data["role_term"]
            references = [key for key, title in OPPORTUNITY_TITLES.items()
                          if term.casefold() in title.casefold()]
            applicants = OpportunityApplication.objects.filter(
                opportunity_id__in=references
            ).values("candidate_id")
            queryset = queryset.filter(Q(headline__icontains=term)
                | Q(talent_network_role__icontains=term) | Q(pk__in=applicants))
        ctc_field = ("expected_salary_lpa" if data["ctc_kind"] == "expected"
                     else "current_salary_lpa")
        if data["min_ctc"] is not None:
            queryset = queryset.filter(**{ctc_field + "__gte": data["min_ctc"]})
        if data["max_ctc"] is not None:
            queryset = queryset.filter(**{ctc_field + "__lte": data["max_ctc"]})
        return queryset


class CandidateChangeList(ChangeList):
    def get_filters_params(self, params=None):
        result = super().get_filters_params(params)
        for key in FILTER_KEYS:
            result.pop(key, None)
        return result


def applied_filter_chips(query):
    """Build removal links without dropping search, ordering or application-path context."""
    chips = []

    def add(label, keys, remaining_skill=None):
        updated = query.copy()
        for key in (*keys, 'p', 'e'):
            updated.pop(key, None)
        if remaining_skill:
            updated['skill_terms'] = ', '.join(remaining_skill)
        chips.append({'label': label, 'url': '?' + updated.urlencode()})

    skills = list(dict.fromkeys(x.strip() for x in query.get('skill_terms', '').split(',')
                               if x.strip()))
    for index, skill in enumerate(skills):
        add(skill, ['skill_terms'], skills[:index] + skills[index + 1:])
    for key, label in [('profile_status__exact', 'Status'), ('role_term', 'Role'),
                       ('location_term', 'Location'), ('notice', 'Notice'), ('college', 'College')]:
        value = query.get(key, '')
        if value:
            if key in ('notice', 'profile_status__exact'):
                value = dict(CandidateFilterForm.base_fields[key].choices).get(value, value)
            add(f'{label}: {value}', [key])
    for low, high, label, unit in [('min_years', 'max_years', 'Experience', 'years'),
                                  ('min_ctc', 'max_ctc',
                                   'Expected CTC' if query.get('ctc_kind') == 'expected'
                                   else 'Current CTC', '₹ LPA')]:
        lower, upper = query.get(low, ''), query.get(high, '')
        if lower or upper:
            interval = f'{lower}–{upper}' if lower and upper else (
                f'{lower}+' if lower else f'≤ {upper}')
            add(f'{label}: {interval} {unit}', [low, high] + (
                ['ctc_kind'] if low == 'min_ctc' else []))
    return chips
