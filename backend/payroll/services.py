"""Payroll calculation service.

Kept free of HTTP concerns so it can be reused from management commands, the
admin, or a scheduled task.
"""

import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction

from attendence.models import Attendance
from employees.models import Employee

from .models import PayrollRun, Payslip

TWO_PLACES = Decimal("0.01")
PAID_STATUSES = ["PRESENT", "LATE", "WFH", "LEAVE", "HALF_DAY"]


def money(value) -> Decimal:
    return Decimal(value or 0).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def working_days_in_month(year: int, month: int) -> int:
    """Weekdays in the month (Mon-Fri)."""
    _, days = calendar.monthrange(year, month)
    return sum(
        1 for day in range(1, days + 1) if date(year, month, day).weekday() < 5
    ) or 1


def components_for(employee: Employee):
    structure = getattr(employee, "salary_structure", None)
    if structure and structure.monthly_gross > 0:
        return {
            "basic": structure.basic,
            "hra": structure.hra,
            "allowances": structure.conveyance
            + structure.medical
            + structure.special_allowance,
            "pf_percent": structure.provident_fund_percent,
            "tax_percent": structure.tax_percent,
            "professional_tax": structure.professional_tax,
        }

    # Fall back to a 50/20/30 split of the base salary.
    gross = Decimal(employee.base_salary or 0)
    return {
        "basic": money(gross * Decimal("0.50")),
        "hra": money(gross * Decimal("0.20")),
        "allowances": money(gross * Decimal("0.30")),
        "pf_percent": Decimal("12"),
        "tax_percent": Decimal("10"),
        "professional_tax": Decimal("200"),
    }


def attendance_for(employee: Employee, year: int, month: int):
    records = Attendance.objects.filter(
        employee=employee, date__year=year, date__month=month
    )
    present = Decimal("0")
    overtime = Decimal("0")
    for record in records:
        if record.status in PAID_STATUSES:
            present += Decimal("0.5") if record.status == "HALF_DAY" else Decimal("1")
        overtime += Decimal(record.overtime_hours or 0)
    return present, overtime


@transaction.atomic
def generate_payroll_run(run: PayrollRun, employees=None) -> PayrollRun:
    from rest_framework.exceptions import ValidationError

    if run.status != PayrollRun.Status.DRAFT:
        raise ValidationError("Only draft payroll runs can be processed.")

    employees = (
        employees
        if employees is not None
        else Employee.objects.filter(
            status__in=[Employee.Status.ACTIVE, Employee.Status.PROBATION]
        ).select_related("user", "salary_structure")
    )

    standard_hours = Decimal(str(settings.HRMS["STANDARD_WORK_HOURS"]))
    overtime_multiplier = Decimal(str(settings.HRMS["OVERTIME_MULTIPLIER"]))
    working_days = working_days_in_month(run.year, run.month)

    totals = {"gross": Decimal("0"), "deductions": Decimal("0"), "net": Decimal("0")}

    for employee in employees:
        parts = components_for(employee)
        present, overtime_hours = attendance_for(employee, run.year, run.month)
        present = min(present, Decimal(working_days))
        lop_days = max(Decimal("0"), Decimal(working_days) - present)

        basic = money(parts["basic"])
        hra = money(parts["hra"])
        allowances = money(parts["allowances"])
        monthly_gross = basic + hra + allowances

        hourly_rate = monthly_gross / Decimal(working_days * 8)
        overtime_amount = money(overtime_hours * hourly_rate * overtime_multiplier)

        other_deductions = money((monthly_gross / Decimal(working_days)) * lop_days)
        provident_fund = money(basic * parts["pf_percent"] / Decimal("100"))
        tax = money(monthly_gross * parts["tax_percent"] / Decimal("100"))

        payslip = Payslip(
            payroll_run=run,
            employee=employee,
            days_present=present,
            loss_of_pay_days=lop_days,
            basic=basic,
            hra=hra,
            allowances=allowances,
            bonus=Decimal("0"),
            overtime_amount=overtime_amount,
            provident_fund=provident_fund,
            tax=tax,
            professional_tax=parts["professional_tax"],
            other_deductions=other_deductions,
        )
        payslip.recalculate()
        payslip.save()

        totals["gross"] += payslip.gross
        totals["deductions"] += payslip.total_deductions
        totals["net"] += payslip.net_pay

    run.total_gross = money(totals["gross"])
    run.total_deductions = money(totals["deductions"])
    run.total_net = money(totals["net"])
    run.status = PayrollRun.Status.PROCESSED
    from django.utils import timezone

    run.processed_at = timezone.now()
    run.save()
    return run
