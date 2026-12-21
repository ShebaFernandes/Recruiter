import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.db.models.signals import post_delete, pre_delete
from django.dispatch import receiver
from django.utils import timezone


def candidate_photo_path(instance, filename):
    extension = Path(filename).suffix.lower()
    return f"candidate-photos/{instance.candidate_id}/{uuid.uuid4().hex}{extension}"


class StaffMembership(models.Model):
    sections = models.JSONField(default=list, blank=True)
    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        MEMBER = "member", "Member (Recruiter)"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="staff_membership")
    role = models.CharField(max_length=10, choices=Role.choices)
    assigned_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="assigned_staff_members"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class UserRole(models.Model):
    class Role(models.TextChoices):
        RECRUITER = "recruiter", "Recruiter"
        CANDIDATE = "candidate", "Candidate"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="role_profile")
    role = models.CharField(max_length=20, choices=Role.choices)


class AccountActionToken(models.Model):
    class Purpose(models.TextChoices):
        VERIFY_EMAIL = "verify_email", "Verify email"
        RESET_PASSWORD = "reset_password", "Reset password"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="account_action_tokens")
    purpose = models.CharField(max_length=30, choices=Purpose.choices)
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["user", "purpose", "created_at"])]


class RecruiterProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="recruiter_profile")
    full_name = models.CharField(max_length=180)
    company = models.CharField(max_length=180, blank=True)
    is_approved = models.BooleanField(default=False)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="approved_recruiters",
    )


class CandidateProfile(models.Model):
    class Visibility(models.TextChoices):
        APPROVED_RECRUITERS = "approved_recruiters", "Visible to approved recruiters"
        MATCHING_ROLES = "matching_roles", "Only matching roles"
        NOT_LOOKING = "not_looking", "Not looking right now"

    class ProfileStatus(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"

    screening_status = models.CharField(max_length=20, default="new", db_default="new", choices=[
        ("new", "New"), ("under_review", "Under Review"),
        ("shortlisted", "Shortlisted"), ("rejected", "Rejected"),
    ])
    recruiter_comments = models.TextField(blank=True, db_default="", verbose_name="Comments")
    change_reason = models.TextField(blank=True, db_default="", verbose_name="Reason for change")
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="candidate_profile")
    full_name = models.CharField(max_length=180)
    talent_network_role = models.CharField(
        max_length=1000, blank=True, default="", db_default="",
    )
    headline = models.CharField(max_length=240, blank=True)
    current_company = models.CharField(max_length=180, blank=True)
    email = models.EmailField(blank=True)
    registration_country_code = models.CharField(max_length=2, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    location = models.CharField(max_length=120, blank=True)
    total_experience = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    experience_provenance = models.CharField(max_length=30, default="unknown", db_default="unknown")
    company_type = models.CharField(max_length=30, blank=True, default="", db_default="")
    industry = models.CharField(max_length=180, blank=True, default="", db_default="")

    @property
    def known_total_experience(self):
        # Preserve legacy numbers; an unproven default zero is not a known duration.
        if self.total_experience > 0 or self.experience_provenance != "unknown":
            return self.total_experience
        return None

    notice_period_days = models.PositiveIntegerField(null=True, blank=True)
    current_salary_lpa = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    expected_salary_lpa = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    employment_type = models.CharField(max_length=80, default="Full-time")
    linkedin_url = models.URLField(blank=True)
    github_url = models.URLField(blank=True)
    summary = models.TextField(blank=True)
    meaningful_work = models.TextField(blank=True)
    # Owner-only career answers; never used as recruiter search constraints.
    career_preferences = models.JSONField(default=dict, blank=True)
    build_lead_preference = models.PositiveSmallIntegerField(null=True, blank=True)
    visibility = models.CharField(
        max_length=30,
        choices=Visibility.choices,
        blank=True,
        default="",
    )
    work_preferences = models.JSONField(default=list, blank=True)
    skills = models.JSONField(default=list, blank=True)
    education = models.JSONField(default=list, blank=True)
    profile_status = models.CharField(
        max_length=20,
        choices=ProfileStatus.choices,
        default=ProfileStatus.DRAFT,
    )
    email_verified_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    submission_consent_at = models.DateTimeField(null=True, blank=True)
    submission_consent_version = models.CharField(max_length=80, blank=True)
    profile_updated_at = models.DateTimeField(auto_now=True)
    meaningful_activity_at = models.DateTimeField(null=True, blank=True)
    retention_transition_started_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        permissions = [("view_private_career_preferences", "View owner-private career preferences")]
        indexes = [
            models.Index(fields=["profile_status", "visibility"]),
            models.Index(fields=["headline"]),
            models.Index(fields=["location"]),
            models.Index(fields=["total_experience"]),
            models.Index(fields=["notice_period_days"]),
            models.Index(fields=["expected_salary_lpa"]),
            models.Index(fields=["employment_type"]),
            GinIndex(fields=["skills"], name="candidate_skills_gin"),
            GinIndex(fields=["work_preferences"], name="candidate_workprefs_gin"),
        ]


class LegalAcceptance(models.Model):
    """Separate immutable-text evidence; never synthesized for existing accounts."""

    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    subject_user_id = models.PositiveBigIntegerField(null=True, blank=True)
    subject_joined_at = models.DateTimeField(null=True, blank=True)
    purpose = models.CharField(max_length=30)
    version = models.CharField(max_length=100)
    document_text = models.TextField()
    document_sha256 = models.CharField(max_length=64)
    accepted_at = models.DateTimeField(default=timezone.now, editable=False)
    account_closed_at = models.DateTimeField(null=True, blank=True)
    earliest_disposition_at = models.DateTimeField(null=True, blank=True)
    unpublished = models.BooleanField(default=True)


class InactivityReminder(models.Model):
    class NoticeKind(models.TextChoices):
        INACTIVITY = "inactivity", "Inactivity"
        TRANSITION = "transition", "Existing-account transition"

    candidate = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE)
    activity_at = models.DateTimeField()
    days_before = models.PositiveSmallIntegerField()
    notice_kind = models.CharField(
        max_length=20, choices=NoticeKind.choices, default=NoticeKind.INACTIVITY
    )
    deadline_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    delivery_attempts = models.PositiveSmallIntegerField(default=0)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    last_error_code = models.CharField(max_length=40, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["candidate", "activity_at", "days_before"], name="unique_inactivity_notice"
            )
        ]


class DeletionRequest(models.Model):
    @property
    def acknowledgement_deadline_status(self):
        return (
            "approved_karnataka_calendar_configured"
            if settings.LEGAL_BUSINESS_HOLIDAYS
            else "karnataka_calendar_not_configured"
        )

    # Deliberately independent of User: deletion must not erase the recovery ledger.
    subject_user_id = models.PositiveBigIntegerField()
    subject_joined_at = models.DateTimeField()
    requested_at = models.DateTimeField(default=timezone.now)
    acknowledgement_due_at = models.DateTimeField()
    active_deletion_target_at = models.DateTimeField()
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    account_deleted_at = models.DateTimeField(null=True, blank=True)
    storage_keys = models.JSONField(default=list)
    storage_cleanup_verified_at = models.DateTimeField(null=True, blank=True)
    # Older requests remain current-object-only; never relabel historical cleanup.
    purge_storage_versions = models.BooleanField(default=False)
    storage_verification_attempted_at = models.DateTimeField(null=True, blank=True)
    earliest_disposition_at = models.DateTimeField(null=True, blank=True)


class DeletedAccountTombstone(models.Model):
    """Minimal recovery identity, never email; independent of live users and legal flags."""

    subject_user_id = models.PositiveBigIntegerField()
    subject_joined_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["subject_user_id", "subject_joined_at"], name="unique_deleted_identity",
        )]


class AccountRecoveryGuard(models.Model):
    """Singleton lock persists even if a restored database is renamed."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    quarantined = models.BooleanField(default=True)


@receiver(pre_delete, sender=User)
def preserve_legal_acceptance_evidence(sender, instance, **kwargs):
    """Retain genuine acceptance evidence; never synthesize a missing event."""
    closed_at = timezone.now()
    LegalAcceptance.objects.filter(user=instance).update(
        subject_user_id=instance.pk,
        subject_joined_at=instance.date_joined,
        account_closed_at=closed_at,
        earliest_disposition_at=closed_at + timedelta(days=365),
    )


class CandidatePhoto(models.Model):
    candidate = models.OneToOneField(
        CandidateProfile, on_delete=models.CASCADE, related_name="photo"
    )
    file = models.FileField(upload_to=candidate_photo_path)
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=40)
    updated_at = models.DateTimeField(auto_now=True)


@receiver(post_delete, sender=CandidatePhoto)
def delete_candidate_photo_file(sender, instance, **kwargs):
    if instance.file:
        from .storage_cleanup import schedule_cleanup

        schedule_cleanup(instance.file.name)


class ActiveWorkExperienceManager(models.Manager):
    use_in_migrations = True

    def get_queryset(self):
        return super().get_queryset().filter(archived_at__isnull=True)


class WorkExperience(models.Model):
    class ConfidenceStatus(models.TextChoices):
        SUPPORTED = "supported", "Supported by resume evidence"
        PARTIAL = "partial", "Some fields need candidate review"
        CANDIDATE_CONFIRMED = "candidate_confirmed", "Confirmed by candidate"

    candidate = models.ForeignKey(
        CandidateProfile, on_delete=models.CASCADE, related_name="work_experiences"
    )
    company = models.CharField(max_length=180)
    role = models.CharField(max_length=180)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_current = models.BooleanField(default=False)
    date_label = models.CharField(max_length=100, blank=True)
    employment_type = models.CharField(max_length=80, blank=True)
    location = models.CharField(max_length=180, blank=True)
    description = models.TextField(blank=True)
    source_evidence = models.TextField(blank=True)
    confidence_status = models.CharField(
        max_length=30,
        choices=ConfidenceStatus.choices,
        default=ConfidenceStatus.PARTIAL,
    )
    gap_reason = models.CharField(max_length=240, blank=True)
    # Preserve provenance when complete replacements archive older history.
    # Unknown legacy and candidate-confirmed corrections remain recoverable.
    origin = models.CharField(max_length=20, default="unknown")
    archived_at = models.DateTimeField(null=True, blank=True)
    archived_by_resume_id = models.PositiveIntegerField(null=True, blank=True)

    objects = ActiveWorkExperienceManager()
    all_objects = models.Manager()

    class Meta:
        ordering = ["start_date"]
        base_manager_name = "all_objects"
        default_manager_name = "objects"


class Resume(models.Model):
    class ProcessingStatus(models.TextChoices):
        UPLOADED = "uploaded", "Uploaded"
        QUEUED = "queued", "Queued"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    class ScanStatus(models.TextChoices):
        QUARANTINED = "quarantined", "Quarantined"
        SCANNING = "scanning", "Scanning"
        CLEAN = "clean", "Clean"
        INFECTED = "infected", "Infected"
        FAILED = "failed", "Scan failed"

    candidate = models.ForeignKey(
        CandidateProfile, null=True, blank=True, on_delete=models.CASCADE, related_name="resumes"
    )
    career_application = models.ForeignKey(
        "CareerApplication", null=True, blank=True, on_delete=models.CASCADE,
        related_name="resume_versions",
    )
    file = models.FileField(max_length=512, upload_to="quarantine/%Y/%m/")
    original_name = models.CharField(max_length=255)
    extracted_data = models.JSONField(default=dict)
    version = models.PositiveIntegerField(default=1)
    processing_status = models.CharField(
        max_length=20,
        choices=ProcessingStatus.choices,
        default=ProcessingStatus.UPLOADED,
    )
    scan_status = models.CharField(
        max_length=20,
        choices=ScanStatus.choices,
        default=ScanStatus.QUARANTINED,
    )
    processing_error = models.CharField(max_length=255, blank=True)
    ai_processing_consent_at = models.DateTimeField(null=True, blank=True)
    ai_processing_consent_version = models.CharField(max_length=100, blank=True)
    ai_processing_consent_sha256 = models.CharField(max_length=64, blank=True)
    file_sha256 = models.CharField(max_length=64, blank=True, default="", db_default="")
    ownership_confirmed_file_sha256 = models.CharField(
        max_length=64, blank=True, default="", db_default=""
    )
    ownership_confirmed_at = models.DateTimeField(null=True, blank=True)
    processing_updated_at = models.DateTimeField(auto_now=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]
        constraints = [models.CheckConstraint(
            condition=(models.Q(candidate__isnull=False, career_application__isnull=True)
                       | models.Q(candidate__isnull=True, career_application__isnull=False)),
            name="resume_exactly_one_owner",
        ), models.UniqueConstraint(fields=["career_application", "version"],
                                   name="career_resume_version_unique")]
        permissions = [("download_candidate_resume", "Download private candidate resumes"),
                       ("review_resume_extraction", "Review and retry private resume extraction")]






class ResumeProcessingJob(models.Model):
    class State(models.TextChoices):
        QUEUED = "queued", "Queued"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"




    resume = models.OneToOneField(
        Resume, on_delete=models.CASCADE, related_name="processing_job"
    )
    state = models.CharField(max_length=20, choices=State.choices, default=State.QUEUED)
    # Informational only; terminal success still requires the atomic profile commit.
    phase = models.CharField(max_length=20, blank=True)
    idempotency_key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    attempts = models.PositiveIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=3)
    available_at = models.DateTimeField(default=timezone.now)
    locked_at = models.DateTimeField(null=True, blank=True)
    enqueued_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    queue_message_id = models.CharField(max_length=180, blank=True)
    last_error = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


    class Meta:
        indexes = [models.Index(fields=["state", "available_at"])]


class ResumeAIUsage(models.Model):
    class Outcome(models.TextChoices):
        RESERVED = "reserved", "Reserved"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    # Budget consumption must survive candidate/resume deletion. The detached row
    # contains billing/diagnostic aggregates only, never resume text or identity.
    resume = models.ForeignKey(
        Resume,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="ai_usage",
    )
    processing_job_key = models.UUIDField(null=True, blank=True)
    attempt = models.PositiveSmallIntegerField()
    provider = models.CharField(max_length=40)
    model = models.CharField(max_length=120)
    outcome = models.CharField(max_length=20, choices=Outcome.choices)
    failure_category = models.CharField(max_length=40, blank=True)
    failure_stage = models.CharField(max_length=40, blank=True)
    http_status = models.PositiveSmallIntegerField(null=True, blank=True)
    provider_error_code = models.CharField(max_length=80, blank=True)
    provider_error_status = models.CharField(max_length=80, blank=True)
    stop_reason = models.CharField(max_length=60, blank=True)
    request_id = models.CharField(max_length=180, blank=True)
    reserved_input_tokens = models.PositiveIntegerField(default=0)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    validation_rejections = models.JSONField(default=list)
    # This is the maximum request reservation used by the application budget gate.
    estimated_cost_usd = models.DecimalField(max_digits=12, decimal_places=6, default=0)
    # Null means provider billing was not confirmed by a response with token usage.
    actual_cost_usd = models.DecimalField(
        max_digits=12, decimal_places=6, null=True, blank=True
    )
    latency_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["resume", "attempt"], condition=models.Q(processing_job_key__isnull=True),
                name="unique_resume_ai_attempt"
            ),
            models.UniqueConstraint(fields=["processing_job_key", "attempt"],
                                    name="unique_processing_job_ai_attempt"),
        ]
        indexes = [
            models.Index(
                fields=["created_at", "outcome"], name="resume_ai_created_outcome_idx"
            )
        ]


@receiver(post_delete, sender=Resume)
def delete_resume_file(sender, instance, **kwargs):
    if instance.file:
        from .storage_cleanup import schedule_cleanup

        schedule_cleanup(instance.file.name)


class FileCleanupJob(models.Model):
    # No FK: deletion must survive deletion of the candidate and every resume record.
    name = models.CharField(max_length=1024, unique=True)
    attempts = models.PositiveIntegerField(default=0)
    purge_versions = models.BooleanField(default=False)
    available_at = models.DateTimeField(default=timezone.now, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)


class EmployeeTransitionEnquiry(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "New"
        CONTACTED = "contacted", "Contacted"
        IN_PROGRESS = "in_progress", "In progress (legacy)"
        IN_REVIEW = "in_review", "In Review"
        CLOSED = "closed", "Closed"

    class ReachMethod(models.TextChoices):
        LIST = "list", "Upload a list"
        TALK = "talk", "Talk to us first"

    company = models.CharField(max_length=180)
    full_name = models.CharField(max_length=180)
    work_email = models.EmailField()
    role = models.CharField(max_length=40)
    people_impacted = models.CharField(max_length=30)
    last_working_day = models.DateField(null=True, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    reach_method = models.CharField(max_length=10, choices=ReachMethod.choices)
    employee_list = models.FileField(max_length=500, blank=True)
    original_filename = models.CharField(max_length=255, blank=True)
    situation = models.TextField(blank=True)
    consent_confirmed_at = models.DateTimeField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    internal_note = models.TextField(blank=True)
    follow_up_due_at = models.DateTimeField(null=True, blank=True)
    contacted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "employee transition enquiries"
        permissions = [("download_employee_list", "Download private impacted employee lists")]


class HiringEnquiry(models.Model):
    class Kind(models.TextChoices):
        HIRE = "hire", "Find Talent"
        TEAM = "team", "Build My Team"
        DRIVE = "drive", "Plan My Drive"
        FOUNDING = "founding", "Founding Team"
        LEADERSHIP = "leadership", "Leadership"

    class Status(models.TextChoices):
        NEW = "new", "New"
        CONTACTED = "contacted", "Contacted"
        IN_PROGRESS = "in_progress", "In progress (legacy)"
        IN_REVIEW = "in_review", "In Review"
        CLOSED = "closed", "Closed"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    company = models.CharField(max_length=180)
    full_name = models.CharField(max_length=180)
    work_email = models.EmailField()
    details = models.JSONField(default=dict)
    notes = models.TextField(blank=True)
    internal_note = models.TextField(blank=True)
    follow_up_due_at = models.DateTimeField(null=True, blank=True)
    contacted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "hiring enquiries"
        permissions = [("download_hiring_attachment", "Download private company attachments")]


class HiringEnquiryAttachment(models.Model):
    enquiry = models.ForeignKey(
        HiringEnquiry, on_delete=models.CASCADE, related_name="attachments"
    )
    file = models.FileField(max_length=500)
    original_filename = models.CharField(max_length=255)
    size = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class EnquiryNotification(models.Model):
    """Retryable internal alert for one public enquiry."""

    hiring_enquiry = models.OneToOneField(
        HiringEnquiry, null=True, blank=True, on_delete=models.CASCADE,
        related_name="alert",
    )
    transition_enquiry = models.OneToOneField(
        EmployeeTransitionEnquiry, null=True, blank=True, on_delete=models.CASCADE,
        related_name="alert",
    )
    career_application = models.OneToOneField(
        "CareerApplication", null=True, blank=True, on_delete=models.CASCADE,
        related_name="alert",
    )
    held = models.BooleanField(default=False, db_default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    available_at = models.DateTimeField(default=timezone.now, db_index=True)
    locked_until = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    sent_at = models.DateTimeField(null=True, blank=True)
    last_error_code = models.CharField(max_length=60, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(hiring_enquiry__isnull=False, transition_enquiry__isnull=True,
                              career_application__isnull=True)
                    | models.Q(hiring_enquiry__isnull=True, transition_enquiry__isnull=False,
                               career_application__isnull=True)
                    | models.Q(hiring_enquiry__isnull=True, transition_enquiry__isnull=True,
                               career_application__isnull=False)
                ),
                name="one_enquiry_per_notification",
            ),
        ]


@receiver(post_delete, sender=HiringEnquiryAttachment)
def delete_hiring_enquiry_attachment(sender, instance, **kwargs):
    if instance.file:
        from .storage_cleanup import schedule_cleanup

        schedule_cleanup(instance.file.name)


@receiver(post_delete, sender=EmployeeTransitionEnquiry)
def delete_employee_transition_list(sender, instance, **kwargs):
    if instance.employee_list:
        from .storage_cleanup import schedule_cleanup

        schedule_cleanup(instance.employee_list.name)


class WorkerHeartbeat(models.Model):
    worker_id = models.CharField(max_length=120, primary_key=True)
    seen_at = models.DateTimeField(default=timezone.now, db_index=True)
    state = models.CharField(max_length=30, default="starting")


class RateLimitBucket(models.Model):
    key = models.CharField(max_length=64, unique=True)
    window_started_at = models.DateTimeField()
    count = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["updated_at"])]


class Project(models.Model):
    recruiter = models.ForeignKey(
        RecruiterProfile, on_delete=models.CASCADE, related_name="projects"
    )
    name = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    candidates = models.ManyToManyField(
        CandidateProfile,
        through="ProjectCandidate",
        related_name="recruiter_projects",
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)


class ProjectCandidate(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="memberships")
    candidate = models.ForeignKey(
        CandidateProfile, on_delete=models.CASCADE, related_name="project_memberships"
    )
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-added_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "candidate"], name="unique_project_candidate"
            )
        ]


class Search(models.Model):
    class State(models.TextChoices):
        NEEDS_CLARIFICATION = "needs_clarification", "Needs clarification"
        COMPLETE = "complete", "Complete"

    recruiter = models.ForeignKey(
        RecruiterProfile, on_delete=models.CASCADE, related_name="searches"
    )
    project = models.ForeignKey(Project, null=True, blank=True, on_delete=models.SET_NULL)
    query = models.TextField()
    criteria = models.JSONField(default=dict)
    state = models.CharField(max_length=30, choices=State.choices)
    follow_up_question = models.TextField(blank=True)
    follow_up_options = models.JSONField(default=list, blank=True)
    understanding_source = models.CharField(max_length=32, default="deterministic")
    understanding_model = models.CharField(max_length=100, blank=True)
    clarification_history = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]


class ProfileView(models.Model):
    recruiter = models.ForeignKey(RecruiterProfile, on_delete=models.CASCADE)
    candidate = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE)
    viewed_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["recruiter", "viewed_at"])]
        constraints = [
            models.UniqueConstraint(fields=["recruiter", "candidate"], name="unique_profile_view")
        ]


class CandidateStatus(models.Model):
    class Status(models.TextChoices):
        SOURCED = "sourced", "Sourced"
        SHORTLISTED = "shortlisted", "Shortlisted"
        CONTACTED = "contacted", "Contacted"
        SCREENING = "screening", "Screening"
        INTERVIEWING = "interviewing", "Interviewing"
        OFFERED = "offered", "Offered"
        REJECTED = "rejected", "Rejected"
        NON_RELEVANT = "non_relevant", "Not relevant"
        HIRED = "hired", "Hired"

    recruiter = models.ForeignKey(RecruiterProfile, on_delete=models.CASCADE)
    candidate = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE)
    status = models.CharField(max_length=30, choices=Status.choices)
    reason = models.CharField(max_length=180, blank=True)
    note = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Candidate status"
        indexes = [models.Index(fields=["recruiter", "status"])]
        constraints = [
            models.UniqueConstraint(
                fields=["recruiter", "candidate"], name="unique_candidate_status"
            )
        ]


class CandidateUpdateNotification(models.Model):
    class ChangeType(models.TextChoices):
        RESUME = "resume", "Resume"
        PROFILE = "profile", "Profile"

    recruiter = models.ForeignKey(
        RecruiterProfile, on_delete=models.CASCADE, related_name="notifications"
    )
    candidate = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE)
    resume = models.ForeignKey(Resume, null=True, blank=True, on_delete=models.CASCADE)
    change_type = models.CharField(
        max_length=20, choices=ChangeType.choices, default=ChangeType.RESUME
    )
    message = models.CharField(max_length=255)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["recruiter", "resume"], name="unique_recruiter_resume_notification"
            )
        ]


class ApplicationReviewStatus(models.TextChoices):
    NEW = "new", "New"
    UNDER_REVIEW = "under_review", "Under Review"
    SHORTLISTED = "shortlisted", "Shortlisted"
    REJECTED = "rejected", "Rejected"


class CareerApplication(models.Model):
    change_reason = models.TextField(blank=True, db_default="", verbose_name="Reason for change")
    position = models.CharField(max_length=400, blank=True)
    review_status = models.CharField(
        max_length=20, choices=ApplicationReviewStatus.choices, default=ApplicationReviewStatus.NEW,
    )
    internal_note = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    name = models.CharField(max_length=180)
    email = models.EmailField()
    phone = models.CharField(max_length=40)
    linkedin = models.URLField(max_length=500)
    current_ctc = models.CharField(max_length=100, blank=True)
    expected_ctc = models.CharField(max_length=100, blank=True)
    current_company = models.CharField(max_length=180, blank=True, default="", db_default="")
    current_location = models.CharField(max_length=120, blank=True, default="", db_default="")
    total_experience = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    notice_period_days = models.PositiveSmallIntegerField(null=True, blank=True)
    headline = models.CharField(max_length=240, blank=True, default="", db_default="")
    skills = models.JSONField(default=list, blank=True, db_default=[])
    education = models.JSONField(default=list, blank=True, db_default=[])
    extraction_protected_fields = models.JSONField(default=list, blank=True, db_default=[])
    motivation = models.TextField()
    resume = models.FileField(upload_to="career-applications/")
    original_filename = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        permissions = [("download_career_resume", "Download private Careers resumes")]


@receiver(post_delete, sender=CareerApplication)
def cleanup_career_resume(sender, instance, **kwargs):
    from .storage_cleanup import schedule_cleanup
    schedule_cleanup(instance.resume.name)


class OpportunityApplication(models.Model):
    submitted_resume = models.ForeignKey(
        Resume, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="opportunity_submissions",
    )
    review_status = models.CharField(
        max_length=20, choices=ApplicationReviewStatus.choices, default=ApplicationReviewStatus.NEW,
    )
    internal_note = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    candidate = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE)
    opportunity_id = models.CharField(max_length=100)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["candidate", "opportunity_id"], name="unique_candidate_opportunity"
        )]


class ExternalIdentity(models.Model):
    """Stable provider subject; email is never an account-linking credential."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="external_identities")
    provider = models.CharField(max_length=20, default="google")
    issuer = models.CharField(max_length=100, default="https://accounts.google.com")
    subject = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "issuer", "subject"], name="unique_oidc_subject",
            ),
            models.UniqueConstraint(fields=["user", "provider"], name="unique_user_provider"),
        ]


class GoogleOAuthTransaction(models.Model):
    """Short-lived, single-use OAuth state shared by every web replica."""

    state_hash = models.CharField(max_length=64, unique=True)
    browser_hash = models.CharField(max_length=64)
    stage = models.CharField(max_length=30, default="authorize")
    payload = models.JSONField(default=dict)
    user = models.ForeignKey(User, null=True, on_delete=models.CASCADE)
    expires_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)


class PublishedSignupDocument(models.Model):
    """Immutable public legal text; contains no candidate or approval-person details."""

    purpose = models.CharField(max_length=20)
    version = models.CharField(max_length=100)
    sha256 = models.CharField(max_length=64)
    text = models.TextField()
    archived_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["purpose", "version", "sha256"], name="unique_signup_public_document",
        )]


class GoogleSignupEvidence(models.Model):
    """One observed signup action; retention follows its existing legal acceptance rows."""

    subject_user = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE)
    action_id = models.UUIDField(unique=True)
    terms_acceptance = models.OneToOneField(
        LegalAcceptance, on_delete=models.CASCADE, null=True, blank=True,
        related_name="google_signup_terms_evidence",
    )
    age_acceptance = models.OneToOneField(
        LegalAcceptance, on_delete=models.CASCADE, null=True, blank=True,
        related_name="google_signup_age_evidence",
    )
    method = models.CharField(max_length=60, default="notice_bound_google_button_v1")
    received_at = models.DateTimeField()
    account_created_at = models.DateTimeField()
    committed_at = models.DateTimeField(auto_now_add=True)
    notice_version = models.CharField(max_length=100)
    notice_text = models.TextField()
    notice_sha256 = models.CharField(max_length=64)
    privacy_version = models.CharField(max_length=100)
    privacy_text = models.TextField()
    privacy_sha256 = models.CharField(max_length=64)
    country_code = models.CharField(max_length=2, blank=True)
    age_self_declared = models.BooleanField()
    approval_sha256 = models.CharField(max_length=64)

# Register engineering records with Django's existing talent application.
from .intelligence_models import (  # noqa: E402, F401
    CandidatePreferenceEvent,
    EngineeringAssertion,
    EngineeringAssertionEvent,
    EngineeringEmbedding,
    EngineeringEvidence,
    EngineeringExtractionJob,
    EngineeringMeasurement,
    EngineeringProject,
    EngineeringSearchIntent,
    EngineeringSignal,
    EngineeringSkillClaim,
    EngineeringSource,
    RecruiterInteraction,
)


# Candidate-only delivery tables; no recruiter or resume-builder models.
from .discovery_models import CandidateJobEmail, CandidateRoleAlert, CandidateRoleWatch  # noqa: E402,F401
from .submission_receipts import CandidateSubmissionReceipt  # noqa: E402,F401


class ResumeShareGrant(models.Model):
    # Missing/deleted source resumes are always denied, including on older workers.
    resume_id = models.PositiveBigIntegerField(db_index=True)
    token_hash = models.CharField(max_length=64, unique=True)
    file_name = models.CharField(max_length=1024)
    file_sha256 = models.CharField(max_length=64, blank=True)
    pdf_preview = models.FileField(upload_to="resume-share-previews/%Y/%m/", blank=True)
    source = models.CharField(max_length=255)
    issued_by_id = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_accessed_at = models.DateTimeField(null=True, blank=True)


class ResumeExtractionRun(models.Model):
    """Private field proposals and conditional rollback snapshots; never public output."""
    resume = models.ForeignKey(Resume, on_delete=models.CASCADE, related_name="field_runs")
    parser_version = models.CharField(max_length=60)
    document_sha256 = models.CharField(max_length=64)
    result_sha256 = models.CharField(max_length=64, default="", db_default="")
    mode = models.CharField(max_length=20, default="missing")
    before_values = models.JSONField(default=dict)
    proposed_values = models.JSONField(default=dict)
    applied_values = models.JSONField(default=dict)
    assessments = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    rolled_back_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["resume", "parser_version", "document_sha256", "result_sha256", "mode"],
            name="unique_resume_field_run",
        )]


class ResumeAIRestriction(models.Model):
    """Append-only refusal/withdrawal evidence; never a grant of AI permission."""
    candidate = models.ForeignKey(
        CandidateProfile, null=True, blank=True, on_delete=models.CASCADE,
        related_name="ai_restrictions",
    )
    career_application = models.ForeignKey(
        CareerApplication, null=True, blank=True, on_delete=models.CASCADE,
        related_name="ai_restrictions",
    )
    kind = models.CharField(max_length=10, choices=[("refused", "Refused"), ("withdrawn", "Withdrawn")])
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    reference_sha256 = models.CharField(max_length=64)
    requested_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(models.Q(candidate__isnull=False, career_application__isnull=True)
                           | models.Q(candidate__isnull=True, career_application__isnull=False)),
                name="ai_restriction_exact_owner",
            ),
            models.UniqueConstraint(fields=["candidate", "reference_sha256"],
                                    name="ai_restriction_candidate_reference"),
            models.UniqueConstraint(fields=["career_application", "reference_sha256"],
                                    name="ai_restriction_career_reference"),
        ]


class ResumeServiceRequest(models.Model):
    """Requested-service evidence, deliberately separate from voluntary AI consent."""
    resume = models.OneToOneField(Resume, on_delete=models.CASCADE, related_name="service_request")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    flow = models.CharField(max_length=24)
    action = models.CharField(max_length=30)
    resume_version = models.PositiveIntegerField()
    file_sha256 = models.CharField(max_length=64)
    notice_version = models.CharField(max_length=100)
    notice_sha256 = models.CharField(max_length=64)
    notice_text = models.TextField()
    decision_reference = models.CharField(max_length=200)
    basis = models.CharField(max_length=40, default="requested_service_processing")
    privacy_version = models.CharField(max_length=100)
    privacy_sha256 = models.CharField(max_length=64)
    followup_queued_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)


class OpportunityPosting(models.Model):
    """Admin-authored additions; source-catalog IDs and application rows are never rewritten."""

    reference = models.SlugField(max_length=100, unique=True, editable=False)
    draft = models.JSONField(default=dict)
    published = models.JSONField(null=True, blank=True)
    state = models.CharField(
        max_length=12,
        default="draft",
        choices=[("draft", "Draft"), ("published", "Published"), ("closed", "Closed")],
    )
    version = models.PositiveIntegerField(default=1)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at", "-pk"]


class OpportunityPublicationEvent(models.Model):
    posting = models.ForeignKey(OpportunityPosting, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=16)
    version = models.PositiveIntegerField()
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

from .candidate_import_models import CandidateImportBatch, CandidateImportRow  # noqa: E402,F401
