from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class SalaryStructure(models.Model):
    employee = models.OneToOneField(
        "employees.Employee", on_delete=models.CASCADE, related_name="salary_structure"
    )
    basic = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    hra = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    conveyance = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    medical = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    special_allowance = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0")
    )
    provident_fund_percent = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("12")
    )
    tax_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("10"))
    professional_tax = models.DecimalField(
        max_digits=8, decimal_places=2, default=Decimal("200")
    )
    currency = models.CharField(max_length=5, default="INR")
    effective_from = models.DateField(default=timezone.localdate)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Salary structure"

    def __str__(self):
        return f"Structure - {self.employee.employee_id}"

    @property
    def monthly_gross(self):
        return (
            self.basic + self.hra + self.conveyance + self.medical + self.special_allowance
        )

    @property
    def annual_ctc(self):
        return self.monthly_gross * 12


class PayrollRun(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PROCESSED = "PROCESSED", "Processed"
        PUBLISHED = "PUBLISHED", "Published"

    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payroll_runs",
    )
    month = models.PositiveSmallIntegerField()
    year = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    notes = models.CharField(max_length=250, blank=True)
    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payroll_runs",
    )
    processed_at = models.DateTimeField(null=True, blank=True)
    total_gross = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    total_deductions = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal("0")
    )
    total_net = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-year", "-month"]
        unique_together = ("month", "year")

    def __str__(self):
        return f"Payroll {self.month:02d}/{self.year}"

    @property
    def period_label(self):
        return f"{self.get_month_display_name()} {self.year}"

    def get_month_display_name(self):
        import calendar

        return calendar.month_name[self.month]


class Payslip(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PAID = "PAID", "Paid"

    payroll_run = models.ForeignKey(
        PayrollRun, on_delete=models.CASCADE, related_name="payslips"
    )
    employee = models.ForeignKey(
        "employees.Employee", on_delete=models.CASCADE, related_name="payslips"
    )
    days_present = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    loss_of_pay_days = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    basic = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    hra = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    allowances = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    bonus = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    overtime_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0")
    )
    gross = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    provident_fund = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0")
    )
    tax = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    professional_tax = models.DecimalField(
        max_digits=8, decimal_places=2, default=Decimal("0")
    )
    other_deductions = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0")
    )
    total_deductions = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0")
    )
    net_pay = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["employee__employee_id"]
        unique_together = ("payroll_run", "employee")

    def __str__(self):
        return f"Payslip {self.employee.employee_id} {self.payroll_run}"

    def recalculate(self):
        self.gross = (
            self.basic + self.hra + self.allowances + self.bonus + self.overtime_amount
        )
        self.total_deductions = (
            self.provident_fund + self.tax + self.professional_tax + self.other_deductions
        )
        # Deductions can exceed gross when an employee has a full month of loss of
        # pay; never let a payslip show a negative take-home amount.
        self.net_pay = max(Decimal("0"), self.gross - self.total_deductions)
        return self
