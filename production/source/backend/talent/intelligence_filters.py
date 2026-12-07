"""Explicit filters over available candidate fields and source-backed achievement details."""

from rest_framework import serializers

from .models import EngineeringSignal


class MeasurementCondition(serializers.Serializer):
    unit = serializers.ChoiceField(
        choices=[
            "events",
            "requests",
            "transactions",
            "users",
            "records",
            "tokens",
            "images",
            "gpus",
            "nodes",
            "services",
            "milliseconds",
            "GB",
            "TB",
            "percent",
            "samples",
            "parameters",
            "minutes",
            "hours",
            "USD",
        ]
    )
    period = serializers.ChoiceField(
        choices=["", "second", "day", "month", "hour", "week", "year"], default=""
    )
    minimum = serializers.DecimalField(
        max_digits=24, decimal_places=6, min_value=0, allow_null=True, default=None
    )
    maximum = serializers.DecimalField(
        max_digits=24, decimal_places=6, min_value=0, allow_null=True, default=None
    )
    signal = serializers.SlugField(allow_blank=True, default="")
    context = serializers.CharField(allow_blank=True, max_length=200, default="")

    def validate(self, attrs):
        if attrs["minimum"] is None and attrs["maximum"] is None:
            raise serializers.ValidationError("Enter a minimum or maximum measurement.")
        if (
            attrs["minimum"] is not None
            and attrs["maximum"] is not None
            and attrs["minimum"] > attrs["maximum"]
        ):
            raise serializers.ValidationError("Measurement minimum exceeds maximum.")
        if attrs["signal"] and not EngineeringSignal.objects.filter(key=attrs["signal"]).exists():
            raise serializers.ValidationError("Unknown measurement signal.")
        return attrs


class SkillCondition(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    min_years = serializers.DecimalField(
        max_digits=4, decimal_places=1, min_value=0, allow_null=True, default=None
    )
    recent_months = serializers.IntegerField(
        min_value=1, max_value=120, allow_null=True, default=None
    )
    stack_role = serializers.ChoiceField(choices=["", "primary", "secondary"], default="")


class SignalCondition(serializers.Serializer):
    signal = serializers.SlugField()
    detail = serializers.CharField(max_length=60)
    value = serializers.CharField(max_length=2000)
    operator = serializers.ChoiceField(choices=["exact", "contains"], default="exact")

    def validate(self, data):
        from .engineering_details import FIELDS

        if (
            data["detail"] not in FIELDS
            or not EngineeringSignal.objects.filter(key=data["signal"]).exists()
        ):
            raise serializers.ValidationError("Choose a known signal and supported source detail.")
        return data


class ExtraConditions(serializers.Serializer):
    min_current_tenure_months = serializers.IntegerField(
        min_value=0, max_value=1200, allow_null=True, default=None
    )
    max_current_tenure_months = serializers.IntegerField(
        min_value=0, max_value=1200, allow_null=True, default=None
    )
    career_track = serializers.ChoiceField(choices=["", "ic", "manager"], default="")
    min_direct_reports = serializers.IntegerField(
        min_value=0, max_value=10000, allow_null=True, default=None
    )
    signal_conditions = SignalCondition(many=True, default=list, max_length=30)
    last_contacted_before = serializers.DateField(allow_null=True, default=None)
    has_interview_feedback = serializers.BooleanField(allow_null=True, default=None)
    candidate_interest = serializers.ChoiceField(
        choices=["", "interested", "not_interested"], default=""
    )
    cv_updated_within_months = serializers.IntegerField(
        min_value=1, max_value=120, allow_null=True, default=None
    )
    screened_within_months = serializers.IntegerField(
        min_value=1, max_value=120, allow_null=True, default=None
    )
    validated_within_months = serializers.IntegerField(
        min_value=1, max_value=120, allow_null=True, default=None
    )
    skill_evidence = SkillCondition(many=True, default=list, max_length=30)
    desired_role = serializers.CharField(allow_blank=True, max_length=180, default="")
    preferred_location = serializers.CharField(allow_blank=True, max_length=180, default="")
    company_type = serializers.ChoiceField(choices=["", "product", "services", "both"], default="")
    industry = serializers.CharField(allow_blank=True, max_length=180, default="")
    role = serializers.CharField(allow_blank=True, max_length=180, default="")
    required_skills = serializers.ListField(
        child=serializers.CharField(max_length=100), max_length=30, default=list
    )
    max_salary_lpa = serializers.DecimalField(
        max_digits=7, decimal_places=2, min_value=0, allow_null=True, default=None
    )
    max_current_salary_lpa = serializers.DecimalField(
        max_digits=7, decimal_places=2, min_value=0, allow_null=True, default=None
    )
    notice_period_days = serializers.IntegerField(
        min_value=0, max_value=365, allow_null=True, default=None
    )
    company = serializers.CharField(allow_blank=True, max_length=180, default="")
    previous_company = serializers.CharField(allow_blank=True, max_length=180, default="")
    education = serializers.CharField(allow_blank=True, max_length=200, default="")
    employment_type = serializers.ChoiceField(
        choices=["", "Full-time", "Part-time", "Contract"], default=""
    )
    work_preference = serializers.ChoiceField(
        choices=["", "Remote", "Hybrid", "On-site", "Flexible"], default=""
    )
    project = serializers.CharField(allow_blank=True, max_length=240, default="")
    ownership = serializers.CharField(allow_blank=True, max_length=150, default="")
    production_depth = serializers.CharField(allow_blank=True, max_length=150, default="")
    personal_only = serializers.BooleanField(default=False)
    minimum_status = serializers.ChoiceField(
        choices=["", "supported", "recruiter_assessed", "verified"], default=""
    )
    numeric_filters = MeasurementCondition(many=True, default=list, max_length=12)

    def validate(self, attrs):
        lower, upper = (
            attrs.get("min_current_tenure_months"),
            attrs.get("max_current_tenure_months"),
        )
        if lower is not None and upper is not None and lower > upper:
            raise serializers.ValidationError("Minimum current-job tenure exceeds maximum.")
        unknown = set(self.initial_data) - set(self.fields)
        if unknown:
            raise serializers.ValidationError("Unsupported filters: " + ", ".join(sorted(unknown)))
        return attrs


def evaluate_extra(candidate, criteria, assertions, recruiter=None):
    missing, reasons = [], []
    import re
    from datetime import date

    from .evidence_ranking import fact

    tenure = criteria.get("min_current_tenure_months")
    maximum_tenure = criteria.get("max_current_tenure_months")
    if tenure is not None or maximum_tenure is not None:
        jobs = list(candidate.work_experiences.filter(is_current=True))
        if (
            len(jobs) != 1
            or not jobs[0].start_date
            or not (
                jobs[0].confidence_status == "candidate_confirmed"
                or (
                    jobs[0].confidence_status == "supported"
                    and (
                        jobs[0].start_date.isoformat() in jobs[0].source_evidence
                        or re.search(
                            rf"\b(?:{jobs[0].start_date.strftime('%b')}|"
                            rf"{jobs[0].start_date.strftime('%B')})\s+{jobs[0].start_date.year}\b",
                            jobs[0].source_evidence,
                            re.I,
                        )
                    )
                )
            )
            or jobs[0].start_date > date.today()
        ):
            missing.append("Current-job tenure: Not Established")
        else:
            start, today = jobs[0].start_date, date.today()
            months = (
                (today.year - start.year) * 12 + today.month - start.month - (today.day < start.day)
            )
            if (tenure is not None and months < tenure) or (
                maximum_tenure is not None and months > maximum_tenure
            ):
                return None
            reasons.append(f"Current-job tenure: {months} completed months (context only)")
    scopes = [
        fact(a, "leadership_scope")
        for a in assertions
        if a.signal.key == "universal-team-leadership"
        and a.attribution == "individual"
        and a.status not in {"disputed", "not_established"}
    ]
    tracks, reports = set(), set()
    for scope in scopes:
        if re.search(r"\b(?:not|never|if|would|might|disputed)\b", scope, re.I):
            continue
        if re.search(
            r"\b(?:I am|I work as|my role is) (?:an? )?(?:IC|individual contributor)\b", scope, re.I
        ):
            tracks.add("ic")
        if re.search(
            r"\b(?:I am|I work as|my role is) (?:an? )?(?:engineering |people )?manager\b",
            scope,
            re.I,
        ):
            tracks.add("manager")
        match = re.search(r"\bI (?:manage|managed|have|had) (\d+) direct reports?\b", scope, re.I)
        if match:
            tracks.add("manager")
            reports.add(int(match[1]))
    track = criteria.get("career_track")
    if track:
        if len(tracks) != 1:
            missing.append("IC/manager role: Not Established or conflicting")
        elif track not in tracks:
            return None
        else:
            reasons.append(f"Career track: {track} (source-backed claim; context only)")
    minimum = criteria.get("min_direct_reports")
    if minimum is not None:
        if len(reports) != 1:
            missing.append("Direct-report team size: Not Established or conflicting")
        elif next(iter(reports)) < minimum:
            return None
        else:
            reasons.append(f"Direct reports: {next(iter(reports))} (source-backed claim)")
    # Unknown is a separate review outcome. Established mismatches fail hard constraints.
    for key, actual, title in [
        ("role", candidate.headline, "Current title"),
        ("industry", candidate.industry, "Industry"),
        ("company_type", candidate.company_type, "Company type"),
        ("company", candidate.current_company, "Current company"),
        ("education", " | ".join(candidate.education), "Education"),
        ("employment_type", candidate.employment_type, "Employment type"),
        ("work_preference", " | ".join(candidate.work_preferences), "Work preference"),
    ]:
        wanted = criteria.get(key)
        if not wanted:
            continue
        if not actual:
            missing.append(title + " not established")
        elif key == "company_type" and actual == "both" and wanted in {"product", "services"}:
            reasons.append("Company type: both product and services (context only)")
        elif wanted.casefold() not in actual.casefold():
            return None
        else:
            reasons.append(f"{title}: {actual}")
    previous = criteria.get("previous_company")
    if previous:
        companies = list(
            candidate.work_experiences.filter(is_current=False).values_list("company", flat=True)
        )
        if not companies:
            missing.append("Previous employment not established")
        elif not any(previous.casefold() in company.casefold() for company in companies):
            return None
    for key, actual, title in [
        ("max_salary_lpa", candidate.expected_salary_lpa, "Expected compensation"),
        ("max_current_salary_lpa", candidate.current_salary_lpa, "Current compensation"),
        ("notice_period_days", candidate.notice_period_days, "Notice period"),
    ]:
        wanted = criteria.get(key)
        if wanted is None:
            continue
        if actual is None:
            missing.append(title + " unknown")
        elif actual > wanted:
            return None
        else:
            reasons.append(f"{title}: {actual}")
    shared = candidate.career_preferences.get("share_search_preferences", False) is True
    for key, actual in (
        ("desired_role", candidate.career_preferences.get("desired_role", "")),
        (
            "preferred_location",
            " | ".join(candidate.career_preferences.get("preferred_locations", [])),
        ),
    ):
        wanted = criteria.get(key)
        if not wanted:
            continue
        if not shared or not actual:
            missing.append(key.replace("_", " ").title() + ": Not Established or not shared")
        elif wanted.casefold() not in actual.casefold():
            return None
        else:
            reasons.append(key.replace("_", " ").title() + ": " + actual)
    from .prompt_conditions import match_condition

    for skill in criteria.get("required_skills", []):
        if match_condition(candidate, assertions, {"field": "skill", "value": skill}) is not True:
            missing.append(f"{skill}: required skill not established")
        else:
            reasons.append(f"{skill}: recorded stack; engineering depth still requires evidence")
    relevant = [
        a
        for a in assertions
        if (not criteria.get("signals") or a.signal.key in criteria["signals"])
        and (not criteria.get("domain") or a.signal.domain in {"universal", criteria["domain"]})
    ]
    from .evidence_ranking import fact

    for field in ["ownership", "production_depth"]:
        wanted = criteria.get(field)
        if wanted and not any(
            wanted.casefold() in fact(a, field).casefold()
            for a in relevant
            if a.status not in {"disputed", "not_established"}
        ):
            missing.append(field.replace("_", " ").title() + ": requested evidence not established")
    if criteria.get("personal_only") and not any(
        a.attribution == "individual" and a.status not in {"disputed", "not_established"}
        for a in relevant
    ):
        missing.append("Individual contribution not established")
    status_order = {
        "not_established": 0,
        "disputed": 0,
        "unverified": 1,
        "supported": 2,
        "recruiter_assessed": 3,
        "verified": 4,
    }
    status = criteria.get("minimum_status")
    if status:
        explicit = (
            set(criteria.get("signals", []))
            | {c["signal"] for c in criteria.get("signal_conditions", [])}
            | {c["signal"] for c in criteria.get("numeric_filters", []) if c.get("signal")}
        )
        required_signals = explicit or list({a.signal.key for a in relevant})
        if not required_signals or any(
            not any(
                a.signal.key == key and status_order[a.status] >= status_order[status]
                for a in assertions
            )
            for key in required_signals
        ):
            missing.append(
                "Required verification strength not established for every requested signal"
            )
    for condition in criteria.get("signal_conditions", []):
        values = [
            fact(a, condition["detail"])
            for a in assertions
            if a.signal.key == condition["signal"]
            and a.status not in {"disputed", "not_established"}
        ]
        values = [value for value in values if value]
        if not values:
            missing.append(condition["signal"] + ": " + condition["detail"] + " Not Established")
        elif not any(
            condition["value"].casefold() == value.casefold()
            if condition["operator"] == "exact"
            else condition["value"].casefold() in value.casefold()
            for value in values
        ):
            return None
        else:
            reasons.append(condition["signal"] + ": source-grounded " + condition["detail"])
    project = criteria.get("project")
    if project and not any(
        a.project and project.casefold() in a.project.name.casefold() for a in relevant
    ):
        missing.append("Requested project context not established")
    from .evidence_measurements import grounded_measurement

    for condition in criteria.get("numeric_filters", []):
        eligible = [
            (a, m)
            for a in (assertions if condition["signal"] else relevant)
            for m in a.measurements.all()
            if a.status not in {"disputed", "not_established"}
            and grounded_measurement(a, m)
            and m.unit == condition["unit"]
            and m.period == condition["period"]
            and (not condition["signal"] or a.signal.key == condition["signal"])
            and (
                not condition["context"] or condition["context"].casefold() in m.context.casefold()
            )
        ]
        label = condition["unit"] + ("/" + condition["period"] if condition["period"] else "")
        if not eligible:
            missing.append(label + ": numeric evidence not established")
            continue
        matched = [
            (a, m)
            for a, m in eligible
            if (condition["minimum"] is None or m.value >= condition["minimum"])
            and (condition["maximum"] is None or m.value <= condition["maximum"])
        ]
        if not matched:
            return None
        for assertion, measurement in matched:
            reasons.append(f"{measurement.value.normalize():f} {label} — {assertion.status}")
            if (
                assertion.status in {"unverified", "not_established"}
                or assertion.attribution != "individual"
            ):
                missing.append(label + ": verify claim and personal responsibility")
    from datetime import date

    from .evidence_dates import is_recent

    for condition in criteria.get("skill_evidence", []):
        claim = candidate.engineering_skill_claims.filter(
            active=True, normalized_name=condition["name"].casefold()
        ).first()
        if not claim:
            missing.append(condition["name"] + ": skill duration/use not established")
            continue
        if condition["min_years"] is not None:
            if claim.years is None:
                missing.append(condition["name"] + ": years using skill not established")
            elif claim.years < condition["min_years"]:
                return None
        if condition["stack_role"]:
            if not claim.stack_role:
                missing.append(condition["name"] + ": stack role not established")
            elif claim.stack_role != condition["stack_role"]:
                return None
        if condition["recent_months"]:
            from types import SimpleNamespace

            recent = is_recent(
                SimpleNamespace(
                    demonstrated_on=claim.last_used, date_precision=claim.date_precision
                ),
                condition["recent_months"],
                date.today(),
            )
            if recent is None:
                missing.append(condition["name"] + ": last use not established")
            elif not recent:
                return None
        reasons.append(condition["name"] + ": candidate-claimed skill evidence; unverified")
    from .evidence_dates import months_ago

    today = date.today()
    for key, values, title in (
        (
            "cv_updated_within_months",
            candidate.resumes.filter(
                processing_status="completed", scan_status="clean"
            ).values_list("uploaded_at", flat=True)
            if criteria.get("cv_updated_within_months")
            else [],
            "CV update",
        ),
        (
            "screened_within_months",
            candidate.engineeringsource_set.filter(
                kind="assessment_result", reviewed_at__isnull=False
            ).values_list("reviewed_at", flat=True)
            if criteria.get("screened_within_months")
            else [],
            "Screening",
        ),
        (
            "validated_within_months",
            [
                a.last_established_at
                for a in assertions
                if a.status in {"verified", "recruiter_assessed"}
            ],
            "Evidence validation",
        ),
    ):
        months = criteria.get(key)
        if not months:
            continue
        dates = [value.date() for value in values if value.date() <= today]
        if not dates:
            missing.append(title + ": date not established")
        elif max(dates) < months_ago(today, months):
            return None
        else:
            reasons.append(title + ": " + max(dates).isoformat())
    if (
        criteria.get("last_contacted_before")
        or criteria.get("has_interview_feedback") is not None
        or criteria.get("candidate_interest")
    ):
        if recruiter is None:
            missing.append("ENTER history requires recruiter context")
        else:
            interactions = candidate.recruiter_interactions.filter(recruiter=recruiter)
            before = criteria.get("last_contacted_before")
            if before:
                contact = (
                    interactions.filter(kind="contact").order_by("-happened_on", "-pk").first()
                )
                if not contact:
                    missing.append("Last contact: Not Established")
                elif contact.happened_on >= before:
                    return None
            feedback = criteria.get("has_interview_feedback")
            if (
                feedback is not None
                and interactions.filter(kind="interview_feedback").exists() != feedback
            ):
                return None  # Absence of an ENTER record is not absence of interview experience.
            interest = criteria.get("candidate_interest")
            if interest:
                recorded = (
                    interactions.filter(kind="candidate_interest")
                    .order_by("-happened_on", "-pk")
                    .first()
                )
                if not recorded or recorded.interest == "unknown":
                    missing.append("Candidate interest: Not Established")
                elif recorded.interest != interest:
                    return None
    return missing, reasons
