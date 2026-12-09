"""Read-only candidate list filters, separate from private career preferences."""
import re

from django import forms
from django.contrib.admin.views.main import ChangeList
from django.db.models import Q

FILTER_KEYS = ("skill_terms", "min_years", "max_years")


class CandidateFilterForm(forms.Form):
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

    def clean(self):
        data = super().clean()
        low, high = data.get("min_years"), data.get("max_years")
        if low is not None and high is not None and low > high:
            raise forms.ValidationError("Minimum experience must not exceed maximum experience.")
        return data

    def filter_queryset(self, queryset):
        if not self.is_valid():
            return queryset.none()
        data = self.cleaned_data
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
        return queryset


class CandidateChangeList(ChangeList):
    def get_filters_params(self, params=None):
        result = super().get_filters_params(params)
        for key in FILTER_KEYS:
            result.pop(key, None)
        return result
