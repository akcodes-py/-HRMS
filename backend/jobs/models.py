from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class JobPosting(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        OPEN = "OPEN", "Open"
        ON_HOLD = "ON_HOLD", "On hold"
        CLOSED = "CLOSED", "Closed"

    class EmploymentType(models.TextChoices):
        FULL_TIME = "FULL_TIME", "Full time"
        PART_TIME = "PART_TIME", "Part time"
        CONTRACT = "CONTRACT", "Contract"
        INTERN = "INTERN", "Intern"

    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="job_postings",
    )
    title = models.CharField(max_length=150)
    department = models.ForeignKey(
        "employees.Department",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="job_postings",
    )
    description = models.TextField(blank=True)
    responsibilities = models.TextField(blank=True)
    requirements = models.TextField(blank=True)
    location = models.CharField(max_length=120, blank=True)
    is_remote = models.BooleanField(default=False)
    employment_type = models.CharField(
        max_length=20, choices=EmploymentType.choices, default=EmploymentType.FULL_TIME
    )
    experience_min = models.PositiveSmallIntegerField(default=0)
    experience_max = models.PositiveSmallIntegerField(default=0)
    salary_min = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    salary_max = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    openings = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    closing_date = models.DateField(null=True, blank=True)
    posted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="job_postings",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @property
    def applications_count(self):
        return self.applications.count()

    @property
    def is_open(self):
        if self.status != self.Status.OPEN:
            return False
        if self.closing_date and self.closing_date < timezone.localdate():
            return False
        return True


class JobApplication(models.Model):
    class Stage(models.TextChoices):
        APPLIED = "APPLIED", "Applied"
        SCREENING = "SCREENING", "Screening"
        INTERVIEW = "INTERVIEW", "Interview"
        OFFER = "OFFER", "Offer"
        HIRED = "HIRED", "Hired"
        REJECTED = "REJECTED", "Rejected"

    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="job_applications",
    )
    job = models.ForeignKey(JobPosting, on_delete=models.CASCADE, related_name="applications")
    candidate_name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    resume_url = models.URLField(blank=True)
    source = models.CharField(max_length=60, blank=True, default="Website")
    stage = models.CharField(max_length=20, choices=Stage.choices, default=Stage.APPLIED)
    rating = models.PositiveSmallIntegerField(
        default=0, help_text="0-5 star rating from the interviewer"
    )
    interview_date = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    applied_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-applied_at"]
        unique_together = ("job", "email")

    def __str__(self):
        return f"{self.candidate_name} -> {self.job.title}"


class CandidateScreening(models.Model):
    class Recommendation(models.TextChoices):
        STRONG_FIT = "STRONG_FIT", "Strong fit"
        MODERATE_FIT = "MODERATE_FIT", "Moderate fit"
        LOW_FIT = "LOW_FIT", "Low fit"

    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="candidate_screenings",
    )
    job = models.ForeignKey(
        JobPosting,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="screenings",
    )
    screened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="candidate_screenings",
    )
    candidate_name = models.CharField(max_length=150, blank=True)
    job_description = models.TextField(blank=True)
    resume_text = models.TextField(blank=True)
    fit_score = models.PositiveSmallIntegerField(default=0)
    matched_skills = models.JSONField(default=list, blank=True)
    missing_skills = models.JSONField(default=list, blank=True)
    evidence_quotes = models.JSONField(default=list, blank=True)
    interview_questions = models.JSONField(default=list, blank=True)
    recommendation = models.CharField(
        max_length=20, choices=Recommendation.choices, default=Recommendation.LOW_FIT
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.candidate_name or 'Candidate'} · {self.fit_score} · {self.recommendation}"


class ScreeningSession(models.Model):
    class Status(models.TextChoices):
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        COMPLETED = "COMPLETED", "Completed"
        ABANDONED = "ABANDONED", "Abandoned"

    class Recommendation(models.TextChoices):
        ADVANCE = "ADVANCE", "Advance"
        HOLD = "HOLD", "Hold"
        REJECT = "REJECT", "Reject"

    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="screening_sessions",
    )
    screening = models.ForeignKey(
        CandidateScreening,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="voice_sessions",
    )
    candidate_name = models.CharField(max_length=150, blank=True)
    questions = models.JSONField(default=list, blank=True)
    answers = models.JSONField(default=list, blank=True)
    transcript = models.JSONField(default=list, blank=True)
    current_index = models.PositiveSmallIntegerField(default=0)
    followups_used = models.PositiveSmallIntegerField(default=0)
    technical_score = models.PositiveSmallIntegerField(default=0)
    clarity_score = models.PositiveSmallIntegerField(default=0)
    evidence_quotes = models.JSONField(default=list, blank=True)
    recommendation = models.CharField(
        max_length=20, choices=Recommendation.choices, blank=True
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.IN_PROGRESS
    )
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Voice screen · {self.candidate_name or 'Candidate'} · {self.status}"


class TechnicalVideoSession(models.Model):
    class Status(models.TextChoices):
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        COMPLETED = "COMPLETED", "Completed"

    class Recommendation(models.TextChoices):
        HIRE_MANAGER_ROUND = "HIRE_MANAGER_ROUND", "Hire — manager round"
        HOLD = "HOLD", "Hold"
        REJECT = "REJECT", "Reject"

    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="technical_sessions",
    )
    screening = models.ForeignKey(
        CandidateScreening,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="technical_sessions",
    )
    voice_session = models.ForeignKey(
        ScreeningSession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="technical_sessions",
    )
    candidate_name = models.CharField(max_length=150, blank=True)
    task_prompt = models.TextField(blank=True)
    code_answer = models.TextField(blank=True)
    video_path = models.CharField(max_length=300, blank=True)
    integrity_flags = models.JSONField(default=list, blank=True)
    technical_score = models.PositiveSmallIntegerField(default=0)
    communication_score = models.PositiveSmallIntegerField(default=0)
    recommendation = models.CharField(
        max_length=24, choices=Recommendation.choices, blank=True
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.IN_PROGRESS
    )
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Technical · {self.candidate_name or 'Candidate'} · {self.status}"


class CandidateInterviewInvite(models.Model):
    class Status(models.TextChoices):
        SENT = "SENT", "Sent"
        STARTED = "STARTED", "Started"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="interview_invites",
    )
    screening = models.ForeignKey(
        CandidateScreening,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="interview_invites",
    )
    session = models.ForeignKey(
        ScreeningSession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invites",
    )
    candidate_name = models.CharField(max_length=150, blank=True)
    candidate_email = models.EmailField()
    token = models.CharField(max_length=64, unique=True)
    scheduled_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.SENT
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_interview_invites",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"AI interview · {self.candidate_email} · {self.scheduled_at:%Y-%m-%d %H:%M}"


class GoogleCalendarCredential(models.Model):
    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="google_calendar_credentials",
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="google_calendar",
    )
    connected_email = models.EmailField(blank=True)
    access_token = models.TextField()
    refresh_token = models.TextField(blank=True)
    token_expiry = models.DateTimeField(null=True, blank=True)
    calendar_id = models.CharField(max_length=200, default="primary")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"Google Calendar · {self.connected_email or self.user_id}"


class InterviewSlot(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        BOOKED = "BOOKED", "Booked"
        CANCELLED = "CANCELLED", "Cancelled"

    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="interview_slots",
    )
    interviewer_name = models.CharField(max_length=150, blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["starts_at"]
        indexes = [models.Index(fields=["tenant", "starts_at", "status"])]

    def __str__(self):
        return f"{self.starts_at:%Y-%m-%d %H:%M} · {self.status}"


class ScheduledInterview(models.Model):
    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="scheduled_interviews",
    )
    slot = models.OneToOneField(
        InterviewSlot, on_delete=models.CASCADE, related_name="booking"
    )
    screening = models.ForeignKey(
        CandidateScreening,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="scheduled_interviews",
    )
    candidate_name = models.CharField(max_length=150, blank=True)
    candidate_email = models.EmailField(blank=True)
    title = models.CharField(max_length=200, default="Workspace meeting")
    meeting_link = models.URLField(max_length=500, blank=True)
    google_event_id = models.CharField(max_length=200, blank=True)
    google_event_link = models.URLField(max_length=500, blank=True)
    calendar_payload = models.JSONField(default=dict, blank=True)
    booked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="booked_interviews",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Interview · {self.candidate_name or 'Candidate'} · {self.slot.starts_at:%Y-%m-%d %H:%M}"
