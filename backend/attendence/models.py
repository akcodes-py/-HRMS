from datetime import datetime, timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


def work_policy():
    return settings.HRMS


class Attendance(models.Model):
    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        LATE = "LATE", "Late"
        HALF_DAY = "HALF_DAY", "Half day"
        ABSENT = "ABSENT", "Absent"
        WFH = "WFH", "Work from home"
        LEAVE = "LEAVE", "On leave"
        HOLIDAY = "HOLIDAY", "Holiday"

    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attendance_records",
    )
    employee = models.ForeignKey(
        "employees.Employee", on_delete=models.CASCADE, related_name="attendance"
    )
    date = models.DateField(default=timezone.localdate)
    check_in = models.DateTimeField(null=True, blank=True)
    check_out = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PRESENT)
    worked_hours = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    overtime_hours = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    is_late = models.BooleanField(default=False)
    notes = models.CharField(max_length=250, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "employee__employee_id"]
        unique_together = ("employee", "date")
        indexes = [models.Index(fields=["date"]), models.Index(fields=["status"])]

    def __str__(self):
        return f"{self.employee.employee_id} {self.date} {self.status}"

    def recalculate(self, save=True):
        policy = work_policy()
        if self.check_in and self.check_out and self.check_out > self.check_in:
            delta = self.check_out - self.check_in
            hours = round(delta.total_seconds() / 3600, 2)
            self.worked_hours = hours
            self.overtime_hours = max(0, round(hours - policy["STANDARD_WORK_HOURS"], 2))
        else:
            self.worked_hours = 0
            self.overtime_hours = 0

        if self.check_in:
            local_check_in = timezone.localtime(self.check_in)
            limit = local_check_in.replace(
                hour=policy["WORK_START_HOUR"], minute=policy["LATE_GRACE_MINUTES"], second=0
            )
            self.is_late = local_check_in > limit
            if self.status in {self.Status.PRESENT, self.Status.LATE}:
                self.status = self.Status.LATE if self.is_late else self.Status.PRESENT
        if save:
            self.save()
        return self

    @property
    def check_in_time(self):
        return timezone.localtime(self.check_in).strftime("%H:%M") if self.check_in else None

    @property
    def check_out_time(self):
        return timezone.localtime(self.check_out).strftime("%H:%M") if self.check_out else None


class LeaveRequest(models.Model):
    class LeaveType(models.TextChoices):
        CASUAL = "CASUAL", "Casual leave"
        SICK = "SICK", "Sick leave"
        EARNED = "EARNED", "Earned leave"
        UNPAID = "UNPAID", "Unpaid leave"
        MATERNITY = "MATERNITY", "Maternity leave"
        PATERNITY = "PATERNITY", "Paternity leave"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"

    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="leave_requests",
    )
    employee = models.ForeignKey(
        "employees.Employee", on_delete=models.CASCADE, related_name="leave_requests"
    )
    leave_type = models.CharField(max_length=20, choices=LeaveType.choices)
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_leaves",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.employee.employee_id} {self.leave_type} {self.start_date}"

    @property
    def days(self):
        if not self.start_date or not self.end_date:
            return 0
        return (self.end_date - self.start_date).days + 1

    def save(self, *args, **kwargs):
        if self.end_date and self.start_date and self.end_date < self.start_date:
            self.start_date, self.end_date = self.end_date, self.start_date
        super().save(*args, **kwargs)
