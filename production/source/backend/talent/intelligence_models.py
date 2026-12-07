"""Source-preserving engineering intelligence records; separate from hiring projects."""

from django.conf import settings
from django.db import models
from django.utils import timezone


class EngineeringSignal(models.Model):
    key = models.SlugField(max_length=100, unique=True)
    domain = models.CharField(max_length=30, db_index=True)
    label = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    catalog_version = models.PositiveIntegerField(default=1)


class EngineeringProject(models.Model):
    candidate = models.ForeignKey(
        "CandidateProfile", on_delete=models.CASCADE, related_name="engineering_projects"
    )
    employment = models.ForeignKey(
        "WorkExperience", null=True, blank=True, on_delete=models.SET_NULL
    )
    name = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    started_on = models.DateField(null=True, blank=True)
    ended_on = models.DateField(null=True, blank=True)


class EngineeringSource(models.Model):
    title = models.CharField(max_length=240, blank=True)
    url = models.URLField(max_length=2000, blank=True)
    assessment_method = models.CharField(max_length=240, blank=True)
    review_notes = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    observed_on = models.DateField(null=True, blank=True)

    candidate = models.ForeignKey("CandidateProfile", on_delete=models.CASCADE)
    resume = models.ForeignKey("Resume", null=True, blank=True, on_delete=models.SET_NULL)
    kind = models.CharField(max_length=30)
    version = models.PositiveIntegerField(default=1)
    original_text = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)


class EngineeringEvidence(models.Model):
    source = models.ForeignKey(EngineeringSource, on_delete=models.CASCADE, related_name="excerpts")
    quote = models.TextField()
    location = models.JSONField(default=dict)


class EngineeringAssertion(models.Model):
    class Origin(models.TextChoices):
        AI = "ai_inference", "AI Inference"
        CANDIDATE = "candidate_claim", "Candidate Claim"
        RECRUITER = "recruiter_claim", "Recruiter Claim"
        ASSESSMENT = "assessment_result", "Assessment Result"
        EXTERNAL = "external_evidence", "External Evidence"

    class Status(models.TextChoices):
        UNKNOWN = "not_established", "Not Established"
        UNVERIFIED = "unverified", "Unverified"
        SUPPORTED = "supported", "Supported"
        ASSESSED = "recruiter_assessed", "Recruiter Assessed"
        VERIFIED = "verified", "Verified"
        DISPUTED = "disputed", "Disputed"

    extraction_job = models.ForeignKey(
        "EngineeringExtractionJob",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assertions",
    )
    candidate = models.ForeignKey(
        "CandidateProfile", on_delete=models.CASCADE, related_name="engineering_assertions"
    )
    signal = models.ForeignKey(EngineeringSignal, on_delete=models.PROTECT)
    project = models.ForeignKey(
        EngineeringProject, null=True, blank=True, on_delete=models.SET_NULL
    )
    finding = models.TextField()
    origin = models.CharField(max_length=30, choices=Origin.choices)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.UNVERIFIED)
    attribution = models.CharField(max_length=30, default="unknown")
    details = models.JSONField(default=dict, blank=True)
    personal_contribution = models.TextField(blank=True)
    demonstrated_on = models.DateField(null=True, blank=True)
    date_precision = models.CharField(max_length=10, default="unknown")
    last_established_at = models.DateTimeField(default=timezone.now)
    needs_verification = models.TextField(blank=True)
    evidence = models.ManyToManyField(EngineeringEvidence, blank=True)
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(default=timezone.now)


class EngineeringMeasurement(models.Model):
    assertion = models.ForeignKey(
        EngineeringAssertion, on_delete=models.CASCADE, related_name="measurements"
    )
    value = models.DecimalField(max_digits=24, decimal_places=6)
    unit = models.CharField(max_length=50)
    period = models.CharField(max_length=30, blank=True)
    context = models.TextField(blank=True)
    original_text = models.TextField()


class EngineeringAssertionEvent(models.Model):
    assertion = models.ForeignKey(
        EngineeringAssertion, on_delete=models.CASCADE, related_name="history"
    )
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    revision = models.PositiveIntegerField()
    reason = models.TextField()
    snapshot = models.JSONField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["assertion", "revision"], name="engineering_unique_revision"
            )
        ]


class EngineeringExtractionJob(models.Model):
    checkpoint = models.JSONField(default=dict, blank=True)
    lease_token = models.UUIDField(null=True, blank=True)
    locked_at = models.DateTimeField(null=True, blank=True)
    proposal = models.JSONField(null=True, blank=True)

    resume = models.ForeignKey("Resume", on_delete=models.CASCADE, related_name="engineering_jobs")
    extractor_version = models.CharField(max_length=40, default="rules-v2")
    state = models.CharField(max_length=20, default="queued", db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    error_code = models.CharField(max_length=60, blank=True)
    findings_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["resume", "extractor_version"], name="engineering_unique_extraction"
            )
        ]


class EngineeringEmbedding(models.Model):
    assertion = models.ForeignKey(
        EngineeringAssertion, on_delete=models.CASCADE, related_name="semantic_embeddings"
    )
    model_version = models.CharField(max_length=160)
    source_hash = models.CharField(max_length=64)
    vector = models.JSONField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["assertion", "model_version", "source_hash"],
                name="engineering_embedding_version",
            )
        ]


class EngineeringSearchIntent(models.Model):
    recruiter = models.ForeignKey(
        "RecruiterProfile", on_delete=models.CASCADE, related_name="engineering_intents"
    )
    query = models.TextField()
    criteria = models.JSONField(default=dict)
    questions = models.JSONField(default=list)
    answers = models.JSONField(default=list)
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(default=timezone.now)


class EngineeringSkillClaim(models.Model):
    candidate = models.ForeignKey(
        "CandidateProfile", on_delete=models.CASCADE, related_name="engineering_skill_claims"
    )
    source = models.ForeignKey(EngineeringSource, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    normalized_name = models.CharField(max_length=100)
    stack_role = models.CharField(max_length=10, blank=True)
    years = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    last_used = models.DateField(null=True, blank=True)
    date_precision = models.CharField(max_length=10, default="unknown")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["candidate", "normalized_name"],
                condition=models.Q(active=True),
                name="engineering_one_active_skill_claim",
            )
        ]


class CandidatePreferenceEvent(models.Model):
    candidate = models.ForeignKey("CandidateProfile", on_delete=models.CASCADE)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    snapshot = models.JSONField()
    created_at = models.DateTimeField(default=timezone.now)


class RecruiterInteraction(models.Model):
    candidate = models.ForeignKey(
        "CandidateProfile", on_delete=models.CASCADE, related_name="recruiter_interactions"
    )
    recruiter = models.ForeignKey("RecruiterProfile", on_delete=models.CASCADE)
    kind = models.CharField(max_length=30)
    happened_on = models.DateField()
    note = models.TextField()
    interest = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
