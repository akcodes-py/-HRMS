"""Attendance and leave domain services.

The REST API and Natt AI both call these functions so business rules cannot
drift between the two entry points.
"""

from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import Attendance, LeaveRequest

LEAVE_QUOTAS = {
    LeaveRequest.LeaveType.CASUAL: 12,
    LeaveRequest.LeaveType.SICK: 8,
    LeaveRequest.LeaveType.EARNED: 15,
    LeaveRequest.LeaveType.UNPAID: 0,
    LeaveRequest.LeaveType.MATERNITY: 182,
    LeaveRequest.LeaveType.PATERNITY: 15,
}


def leave_balance_for(employee, year=None):
    """Return quota, used and remaining days for every leave type."""
    year = year or date.today().year
    used = {}
    approved = LeaveRequest.objects.filter(
        employee=employee,
        status=LeaveRequest.Status.APPROVED,
        start_date__year=year,
    )
    for leave in approved:
        used[leave.leave_type] = used.get(leave.leave_type, 0) + leave.days

    return {
        "year": year,
        "balances": [
            {
                "leave_type": leave_type,
                "quota": quota,
                "used": used.get(leave_type, 0),
                "remaining": max(0, quota - used.get(leave_type, 0)),
            }
            for leave_type, quota in LEAVE_QUOTAS.items()
        ],
    }


def employee_for(user):
    employee = getattr(user, "employee", None)
    if employee is None:
        raise ValidationError("No employee profile is linked to this account.")
    return employee


def check_in(employee, at=None):
    """Create or update today's attendance row for a check-in."""
    at = at or timezone.now()
    today = timezone.localdate(at)
    record, created = Attendance.objects.get_or_create(
        employee=employee, date=today, defaults={"check_in": at}
    )
    if not created and record.check_in:
        raise ValidationError("You have already checked in today.")
    if not created:
        record.check_in = at
    if record.check_out and record.check_out < at:
        record.check_out = None
    record.status = Attendance.Status.PRESENT
    record.recalculate()
    return record


def check_out(employee, at=None):
    """Close today's attendance row and recalculate hours."""
    at = at or timezone.now()
    record = Attendance.objects.filter(
        employee=employee, date=timezone.localdate(at)
    ).first()
    if not record or not record.check_in:
        raise ValidationError("You need to check in before checking out.")
    if record.check_out:
        raise ValidationError("You have already checked out today.")
    record.check_out = at
    record.recalculate()
    return record


@transaction.atomic
def decide_leave(leave, reviewer, decision, comment=""):
    """Approve or reject a pending request and sync attendance on approval."""
    if leave.status != LeaveRequest.Status.PENDING:
        raise ValidationError("Only pending requests can be reviewed.")
    if decision not in {LeaveRequest.Status.APPROVED, LeaveRequest.Status.REJECTED}:
        raise ValidationError("Decision must be APPROVED or REJECTED.")

    leave.status = decision
    leave.review_comment = comment or ""
    leave.reviewed_by = reviewer
    leave.reviewed_at = timezone.now()
    leave.save()

    if decision == LeaveRequest.Status.APPROVED:
        current = leave.start_date
        while current <= leave.end_date:
            Attendance.objects.update_or_create(
                employee=leave.employee,
                date=current,
                defaults={"status": Attendance.Status.LEAVE, "worked_hours": 0},
            )
            current += timedelta(days=1)
    return leave


@transaction.atomic
def cancel_leave(leave):
    """Cancel a pending or approved request.

    Cancelling an approved request reverts the ``LEAVE`` attendance rows
    written on approval: rows for the range that carry no check-in/out are
    deleted (back to "not marked"). Rows where the employee actually
    attended are left untouched.
    """
    if leave.status not in {LeaveRequest.Status.PENDING, LeaveRequest.Status.APPROVED}:
        raise ValidationError("Only pending or approved requests can be cancelled.")
    was_approved = leave.status == LeaveRequest.Status.APPROVED
    leave.status = LeaveRequest.Status.CANCELLED
    leave.save(update_fields=["status", "updated_at"])
    if was_approved:
        Attendance.objects.filter(
            employee=leave.employee,
            date__gte=leave.start_date,
            date__lte=leave.end_date,
            status=Attendance.Status.LEAVE,
            check_in__isnull=True,
            check_out__isnull=True,
        ).delete()
    return leave
