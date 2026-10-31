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
