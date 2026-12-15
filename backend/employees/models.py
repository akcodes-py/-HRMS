from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class Department(models.Model):
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=20, unique=True)
    description = models.TextField(blank=True)
    head = models.ForeignKey(
        "employees.Employee",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="headed_departments",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def headcount(self):
        return self.employees.filter(status="ACTIVE").count()


class Designation(models.Model):
    title = models.CharField(max_length=120)
    department = models.ForeignKey(
        Department, on_delete=models.CASCADE, related_name="designations"
    )
    level = models.CharField(
        max_length=50,
        blank=True,
        help_text="e.g. Junior, Mid, Senior, Lead",
    )
    min_salary = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    max_salary = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))

    class Meta:
        ordering = ["department__name", "title"]
        unique_together = ("title", "department")

    def __str__(self):
        return f"{self.title} ({self.department.code})"


class Employee(models.Model):
    class EmploymentType(models.TextChoices):
        FULL_TIME = "FULL_TIME", "Full time"
        PART_TIME = "PART_TIME", "Part time"
        CONTRACT = "CONTRACT", "Contract"
        INTERN = "INTERN", "Intern"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        PROBATION = "PROBATION", "Probation"
        ON_LEAVE = "ON_LEAVE", "On leave"
        RESIGNED = "RESIGNED", "Resigned"
        TERMINATED = "TERMINATED", "Terminated"

    employee_id = models.CharField(max_length=20, unique=True, blank=True)
    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="employees",
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="employee",
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="employees",
    )
    designation = models.ForeignKey(
        Designation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="employees",
    )
    manager = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reports",
    )
    date_of_birth = models.DateField(null=True, blank=True)
    date_of_joining = models.DateField(default=timezone.localdate)
    employment_type = models.CharField(
        max_length=20, choices=EmploymentType.choices, default=EmploymentType.FULL_TIME
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    base_salary = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    bank_name = models.CharField(max_length=120, blank=True)
    bank_account = models.CharField(max_length=40, blank=True)
    ifsc = models.CharField(max_length=20, blank=True)
    pan = models.CharField(max_length=15, blank=True)
    work_location = models.CharField(max_length=120, blank=True)
    emergency_contact_name = models.CharField(max_length=120, blank=True)
    emergency_contact_phone = models.CharField(max_length=20, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["employee_id"]

    def __str__(self):
        return f"{self.employee_id} - {self.user.full_name}"

    def save(self, *args, **kwargs):
        if not self.employee_id:
            self.employee_id = self._next_employee_id()
        super().save(*args, **kwargs)

    @staticmethod
    def _next_employee_id():
        prefix = "EMP"
        last = (
            Employee.objects.filter(employee_id__startswith=prefix)
            .order_by("-employee_id")
            .values_list("employee_id", flat=True)
            .first()
        )
        if not last:
            return f"{prefix}0001"
        try:
            number = int(last.replace(prefix, "")) + 1
        except ValueError:
            number = Employee.objects.count() + 1
        candidate = f"{prefix}{number:04d}"
        while Employee.objects.filter(employee_id=candidate).exists():
            number += 1
            candidate = f"{prefix}{number:04d}"
        return candidate

    @property
    def full_name(self):
        return self.user.full_name

    @property
    def email(self):
        return self.user.email

    @property
    def tenure_years(self):
        if not self.date_of_joining:
            return 0
        return round((timezone.localdate() - self.date_of_joining).days / 365.25, 1)


class OnboardingPlan(models.Model):
    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="onboarding_plans",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="onboarding_plans",
    )
    candidate_name = models.CharField(max_length=150, blank=True)
    checklist = models.JSONField(default=list, blank=True)
    quiz = models.JSONField(default=list, blank=True)
    quiz_score = models.PositiveSmallIntegerField(default=0)
    quiz_total = models.PositiveSmallIntegerField(default=0)
    learning_tasks = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Onboarding · {self.candidate_name or self.employee_id}"
