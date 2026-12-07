from django.utils import timezone
from rest_framework import serializers


class SourceInput(serializers.Serializer):
    kind = serializers.ChoiceField(
        choices=["candidate_claim", "recruiter_claim", "assessment_result", "external_evidence"]
    )
    title = serializers.CharField(max_length=240)
    original_text = serializers.CharField(max_length=50000, trim_whitespace=False)
    quote = serializers.CharField(max_length=10000, trim_whitespace=False)
    url = serializers.URLField(max_length=2000, required=False, allow_blank=True, default="")
    assessment_method = serializers.CharField(
        max_length=240, required=False, allow_blank=True, default=""
    )
    review_notes = serializers.CharField(
        max_length=10000, required=False, allow_blank=True, default=""
    )
    reviewed = serializers.BooleanField(default=False)
    observed_on = serializers.DateField(required=False, allow_null=True, default=None)

    def validate(self, data):
        if not data["original_text"].strip() or not data["quote"].strip():
            raise serializers.ValidationError(
                "Provide source text and a nonempty original excerpt."
            )
        if data["quote"] not in data["original_text"]:
            raise serializers.ValidationError("The excerpt must appear exactly in the source text.")
        if data["url"] and not data["url"].lower().startswith(("https://", "http://")):
            raise serializers.ValidationError("External links must use HTTP or HTTPS.")
        if data["kind"] == "external_evidence" and not data["url"]:
            raise serializers.ValidationError(
                "External evidence requires its original artifact link."
            )
        if data["reviewed"]:
            if data["kind"] not in {"assessment_result", "external_evidence"}:
                raise serializers.ValidationError(
                    "Only assessment or external evidence can corroborate verification."
                )
            if len(data["review_notes"].strip()) < 10 or len(data["assessment_method"].strip()) < 5:
                raise serializers.ValidationError(
                    "Record how you evaluated this evidence and the observed results."
                )
        if data["observed_on"] and data["observed_on"] > timezone.localdate():
            raise serializers.ValidationError("Evidence cannot have a future observation date.")
        return data


class FindingInput(serializers.Serializer):
    attribution = serializers.ChoiceField(
        choices=["unknown", "individual", "team"], default="unknown"
    )
    details = serializers.JSONField(default=dict)
    signal = serializers.SlugField()
    finding = serializers.CharField(max_length=4000)
    origin = serializers.ChoiceField(
        choices=["recruiter_claim", "candidate_claim", "assessment_result", "external_evidence"],
        default="recruiter_claim",
    )
    evidence_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), min_length=1, max_length=30
    )
    reason = serializers.CharField(max_length=4000)
    project_id = serializers.IntegerField(
        min_value=1, required=False, allow_null=True, default=None
    )
    needs_verification = serializers.CharField(
        max_length=4000, required=False, allow_blank=True, default=""
    )


class AssessmentInput(serializers.Serializer):
    revision = serializers.IntegerField(min_value=1)
    status = serializers.ChoiceField(
        choices=[
            "not_established",
            "unverified",
            "supported",
            "recruiter_assessed",
            "verified",
            "disputed",
        ]
    )
    reason = serializers.CharField(max_length=4000)
    corroboration_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), max_length=30, default=list
    )
