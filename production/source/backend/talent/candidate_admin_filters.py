"""Read-only candidate list filters, separate from private career preferences."""
import re
from collections import Counter

from django import forms
from django.contrib.admin.views.main import ChangeList
from django.db.models import Q

SIDEBAR_FILTER_KEYS = (
    "skill_terms", "min_years", "max_years", "college", "notice", "location_term",
    "role_term", "application_type", "ctc_kind", "min_ctc", "max_ctc", "profile_status__exact",
)
COLUMN_FILTER_KEYS = ("sheet_name", "sheet_contact", "sheet_company", "sheet_designation",
                      "sheet_comments", "sheet_reason", "sheet_status", "sheet_job",
                      "sheet_date_from", "sheet_date_to")
FILTER_KEYS = SIDEBAR_FILTER_KEYS + COLUMN_FILTER_KEYS + ("role_group", "role_specialty")


def career_role_label(value):
    """Use established role aliases, retaining different titles and seniority."""
    title = re.split(r"\s+·\s+", value or "", maxsplit=1)[0]
    title = re.sub(r"\s+", " ", title).strip()
    key = re.sub(r"\s*[–—-]\s*", "-", title).casefold()
    if key in {
        "senior strategic partnership-lead", "strategic partnership-lead",
        "sr. strategic partnership",
    }:
        return "Sr. Strategic Partnership"
    return title


def career_role_key(value):
    """Collapse formatting duplicates without collapsing different role families."""
    return re.sub(r"\s*[–—-]\s*", "-", career_role_label(value)).casefold()


def career_role_catalog(queryset):
    """One scoped database read supplies searchable role choices and exact match aliases."""
    catalog = {}
    for position, headline in queryset.order_by().values_list("position", "headline"):
        for field, raw in (("position", position), ("headline", headline)):
            label = career_role_label(raw)
            if not label:
                continue
            key = career_role_key(label)
            entry = catalog.setdefault(key, {
                "labels": Counter(), "positions": set(), "headlines": set(),
            })
            entry["labels"][label] += 1
            entry["positions" if field == "position" else "headlines"].add(raw)
    for entry in catalog.values():
        entry["label"] = sorted(
            entry["labels"], key=lambda label: (-entry["labels"][label], label.casefold()),
        )[0]
    return catalog



class CandidateFilterForm(forms.Form):
    role_group = forms.CharField(required=False, max_length=40)
    role_specialty = forms.CharField(required=False, max_length=60)
    application_type = forms.ChoiceField(required=False, label="Application type", choices=(
        ("", "All types"), ("network", "Opportunities not listed"),
        ("opportunity", "Opportunities listed"),
    ))
    sheet_name = forms.CharField(required=False, max_length=180, label="Name")
    sheet_contact = forms.CharField(required=False, max_length=200, label="Contact")
    sheet_company = forms.CharField(required=False, max_length=180, label="Current company")
    sheet_designation = forms.CharField(required=False, max_length=240, label="Designation")
    sheet_comments = forms.CharField(required=False, max_length=200, label="Comments")
    sheet_reason = forms.CharField(required=False, max_length=200, label="Reason for change")
    sheet_job = forms.CharField(required=False, max_length=200, label="Job applied for")
    sheet_status = forms.ChoiceField(required=False, label="Screening status", choices=(
        ("", "Any"), ("new", "New"), ("under_review", "Under Review"),
        ("shortlisted", "Shortlisted"), ("rejected", "Rejected"),
    ))
    sheet_date_from = forms.DateField(required=False, label="From date")
    sheet_date_to = forms.DateField(required=False, label="To date")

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
        ("", "Any"), ("0", "Immediate"), ("15", "15 days"),
        ("30", "30 days"), ("60", "60 days"), ("90", "90 days"),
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
        from .admin_role_chips import role_pattern
        if (data.get("role_group") or data.get("role_specialty")) and role_pattern(
            data.get("role_group", ""), data.get("role_specialty", "")
        ) is None:
            raise forms.ValidationError("Choose a valid role category and specialty.")
        low, high = data.get("min_years"), data.get("max_years")
        if low is not None and high is not None and low > high:
            raise forms.ValidationError("Minimum experience must not exceed maximum experience.")
        low, high = data.get("min_ctc"), data.get("max_ctc")
        if low is not None and high is not None and low > high:
            raise forms.ValidationError("Minimum CTC must not exceed maximum CTC.")
        start, end = data.get("sheet_date_from"), data.get("sheet_date_to")
        if start and end and start > end:
            raise forms.ValidationError("From date must not be after to date.")
        return data

    def filter_queryset(self, queryset):
        if not self.is_valid():
            return queryset.none()
        data = self.cleaned_data
        from .admin_role_chips import filter_roles
        queryset = filter_roles(queryset, data["role_group"], data["role_specialty"])
        if data["application_type"] == "network":
            queryset = queryset.exclude(talent_network_role="")
        elif data["application_type"] == "opportunity":
            from .models import OpportunityApplication
            queryset = queryset.filter(pk__in=OpportunityApplication.objects.values("candidate_id"))
        for key, field in (("sheet_name", "full_name"),
                           ("sheet_comments", "recruiter_comments"),
                           ("sheet_reason", "change_reason")):
            if data[key]:
                queryset = queryset.filter(**{field + "__icontains": data[key]})
        if data["sheet_contact"]:
            term = data["sheet_contact"]
            queryset = queryset.filter(Q(email__icontains=term) | Q(phone__icontains=term)
                | Q(linkedin_url__icontains=term) | Q(github_url__icontains=term))
        if data["sheet_status"]:
            queryset = queryset.filter(screening_status=data["sheet_status"])
        if data["sheet_date_from"]:
            queryset = queryset.filter(recorded_at__date__gte=data["sheet_date_from"])
        if data["sheet_date_to"]:
            queryset = queryset.filter(recorded_at__date__lte=data["sheet_date_to"])
        if data["sheet_job"]:
            from .opportunity_catalog import all_opportunity_titles
            references = [key for key, title in all_opportunity_titles().items()
                          if data["sheet_job"].casefold() in title.casefold()]
            queryset = queryset.filter(latest_applied_opportunity__in=references)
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
        if data["location_term"]:
            queryset = queryset.filter(
                location__icontains=data["location_term"]
            )
        if data["notice"]:
            queryset = queryset.filter(notice_period_days=int(data["notice"]))
        if data["role_term"]:
            from .models import OpportunityApplication
            from .opportunity_catalog import all_opportunity_titles

            term = data["role_term"]
            references = [key for key, title in all_opportunity_titles().items()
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
        if data["sheet_company"] or data["sheet_designation"] or data["college"]:
            queryset = self.filter_display_columns(queryset)
        return queryset


    def filter_display_columns(self, queryset):
        """Match the same saved or evidence-supported text shown in the sheet."""
        from django.db.models import Prefetch

        from .admin_resume_columns import resume_column_values
        from .models import Resume

        terms = [(key, field) for key, field in (
            ("sheet_company", "current_company"), ("sheet_designation", "headline"),
            ("college", "education")) if self.cleaned_data[key]]
        matching = []
        rows = queryset.only("id", "current_company", "headline", "education")
        rows = rows.prefetch_related(Prefetch(
            "resumes", queryset=Resume.objects.only(
                "id", "candidate_id", "processing_status", "scan_status", "extracted_data",
            ).order_by("-uploaded_at", "-pk")[:1],
            to_attr="filter_column_resumes"))
        for profile in rows.iterator(chunk_size=250):
            resume = next(iter(profile.filter_column_resumes), None)
            values = resume_column_values(profile, resume)
            if all(self.cleaned_data[key].casefold() in str(
                getattr(profile, field) or values.get(field) or "").casefold()
                   for key, field in terms):
                matching.append(profile.pk)
        return queryset.filter(pk__in=matching)


    def filter_careers_queryset(self, queryset, *, can_view_profiles, submitted_only=False):
        from django.db.models import Case, DecimalField, Value, When
        from django.db.models.functions import Cast

        from .models import CandidateProfile

        if not self.is_valid():
            return queryset.none()
        data = self.cleaned_data
        for key, field in (("sheet_name", "name"), ("sheet_comments", "internal_note"),
                           ("sheet_reason", "change_reason"), ("sheet_job", "position")):
            if data[key]:
                queryset = queryset.filter(**{field + "__icontains": data[key]})
        if data["sheet_contact"]:
            term = data["sheet_contact"]
            queryset = queryset.filter(Q(email__icontains=term) | Q(phone__icontains=term)
                                       | Q(linkedin__icontains=term))
        if data["sheet_status"]:
            queryset = queryset.filter(review_status=data["sheet_status"])
        if data["sheet_date_from"]:
            queryset = queryset.filter(created_at__date__gte=data["sheet_date_from"])
        if data["sheet_date_to"]:
            queryset = queryset.filter(created_at__date__lte=data["sheet_date_to"])
        if data["min_ctc"] is not None or data["max_ctc"] is not None:
            field = "expected_ctc" if data["ctc_kind"] == "expected" else "current_ctc"
            number = DecimalField(max_digits=12, decimal_places=2)
            queryset = queryset.annotate(sheet_ctc_value=Case(
                When(**{field + "__regex": r"^[0-9]+([.][0-9]+)?$"},
                     then=Cast(field, number)), default=Value(None), output_field=number))
            if data["min_ctc"] is not None:
                queryset = queryset.filter(sheet_ctc_value__gte=data["min_ctc"])
            if data["max_ctc"] is not None:
                queryset = queryset.filter(sheet_ctc_value__lte=data["max_ctc"])
        # These fields belong to the application itself, never an email-linked profile.
        for key, field in (("college", "education"),
                           ("sheet_designation", "headline")):
            if data[key]:
                queryset = queryset.filter(**{field + "__icontains": data[key]})
        if data["role_term"]:
            entry = getattr(self, "role_catalog", {}).get(career_role_key(data["role_term"]))
            if entry is None:
                queryset = queryset.none()
            else:
                queryset = queryset.filter(
                    Q(position__in=entry["positions"]) | Q(headline__in=entry["headlines"])
                )
        for skill in data["skill_terms"].split(","):
            if skill.strip():
                pattern = r"(?i)(?<![a-z0-9])" + re.escape(skill.strip()) + r"(?![a-z0-9])"
                queryset = queryset.filter(skills__iregex=pattern)
        profile_keys = ("profile_status__exact", "location_term", "notice", "min_years",
                        "max_years", "sheet_company")
        if any(data.get(key) not in (None, "") for key in profile_keys):
            if not can_view_profiles:
                return queryset.none()
            profile_form = CandidateFilterForm(
                {key: self.data.get(key, "") for key in profile_keys}
            )
            profiles = profile_form.filter_queryset(CandidateProfile.objects.all())
            if submitted_only:
                profiles = profiles.filter(profile_status="submitted")
            queryset = queryset.filter(email__in=profiles.values("email"))
        return queryset


class CareerApplicationFilterForm(CandidateFilterForm):
    role_term = forms.ChoiceField(
        required=False, label="Role / designation",
        widget=forms.TextInput(attrs={
            "list": "enter-career-role-options", "placeholder": "Search and choose a role",
            "role": "combobox", "aria-autocomplete": "list",
            "aria-controls": "enter-career-role-options",
        }),
    )

    def __init__(self, *args, role_catalog=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.role_catalog = role_catalog or {}
        self.fields["role_term"].choices = [
            ("", "Any role"),
            *((entry["label"], entry["label"]) for entry in sorted(
                self.role_catalog.values(), key=lambda entry: entry["label"].casefold()
            )),
        ]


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
    for key, label in [('application_type', 'Application type'),
                       ('profile_status__exact', 'Status'), ('role_term', 'Role'),
                       ('location_term', 'Location'), ('notice', 'Notice'), ('college', 'College'),
                       ('sheet_name', 'Name'), ('sheet_contact', 'Contact'),
                       ('sheet_company', 'Company'), ('sheet_designation', 'Designation'),
                       ('sheet_comments', 'Comments'), ('sheet_reason', 'Reason'),
                       ('sheet_status', 'Screening'), ('sheet_job', 'Job'),
                       ('sheet_date_from', 'From date'), ('sheet_date_to', 'To date')]:
        value = query.get(key, '')
        if value:
            if key in ('notice', 'profile_status__exact', 'sheet_status'):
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
