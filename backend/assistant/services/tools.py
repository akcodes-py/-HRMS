"""Natt AI tool registry.

Every tool runs with the requesting user's identity and enforces the same role
and row-level rules as the REST API. Tools never accept a user id from the model.
"""

import logging
from dataclasses import dataclass
from datetime import date
from types import SimpleNamespace

from django.conf import settings
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from attendence import services as attendance_services
from attendence.models import Attendance, LeaveRequest
from attendence.serializers import LeaveRequestSerializer
from audits.utils import log_action
from employees.models import Department, Employee
from jobs.models import JobApplication, JobPosting
from payroll.models import PayrollRun, Payslip

from assistant.models import PendingAction
from policies.services import grounded_policy_answer
from tenancy.utils import get_tenant

from .verifier import verify_tool_call

logger = logging.getLogger(__name__)

ALL_ROLES = frozenset({"ADMIN", "HR", "MANAGER", "EMPLOYEE"})
PEOPLE_ROLES = frozenset({"ADMIN", "HR", "MANAGER"})
HR_ROLES = frozenset({"ADMIN", "HR"})


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict
    handler: object
    roles: frozenset


def _schema(properties, required=()):
    return {
        "type": "object",
        "properties": properties,
        "required": list(required),
    }


def _fail(message):
    raise ValidationError(message)


def _parse_date(value, field="date"):
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        _fail(f"{field} must be an ISO date such as 2026-11-04.")


def _as_int(value, default, minimum=1, maximum=100):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(maximum, parsed))


def _money(value):
    return float(value or 0)


def _employee(user):
    employee = getattr(user, "employee", None)
    if employee is None:
        _fail("This account has no employee profile, so it cannot use employee self-service actions.")
    return employee


def _scoped_employees(user):
    queryset = Employee.objects.select_related(
        "user", "department", "designation", "manager__user"
    )
    tenant = getattr(user, "tenant", None)
    if tenant is not None:
        queryset = queryset.filter(Q(tenant=tenant) | Q(tenant__isnull=True))
    if user.is_admin or user.is_hr:
        return queryset
    employee = _employee(user)
    if user.is_manager:
        return queryset.filter(Q(pk=employee.pk) | Q(manager=employee))
    return queryset.filter(pk=employee.pk)


def _scoped_employee(user, employee_code=None):
    if not employee_code:
        return _employee(user)
    employee = _scoped_employees(user).filter(
        employee_id__iexact=str(employee_code).strip()
    ).first()
    if employee is None:
        _fail(f"No employee matching {employee_code} is visible to your account.")
    return employee


def _employee_card(employee, include_salary=False):
    card = {
        "employee_id": employee.employee_id,
        "name": employee.user.full_name,
        "email": employee.user.email,
        "department": employee.department.name if employee.department else None,
        "designation": employee.designation.title if employee.designation else None,
        "manager": employee.manager.user.full_name if employee.manager else None,
        "status": employee.status,
        "employment_type": employee.employment_type,
        "date_of_joining": employee.date_of_joining.isoformat()
        if employee.date_of_joining
        else None,
        "work_location": employee.work_location or None,
    }
    if include_salary:
        card["base_salary"] = _money(employee.base_salary)
    return card


def _leave_row(leave):
    return {
        "id": leave.id,
        "employee": leave.employee.user.full_name,
        "employee_id": leave.employee.employee_id,
        "leave_type": leave.leave_type,
        "start_date": leave.start_date.isoformat(),
        "end_date": leave.end_date.isoformat(),
        "days": leave.days,
        "status": leave.status,
        "reason": leave.reason,
    }


def get_my_profile(user):
    employee = _employee(user)
    card = _employee_card(employee, include_salary=True)
    card["phone"] = user.phone or None
    card["city"] = user.city or None
    return {
        "ok": True,
        "summary": f"{card['name']} · {card['employee_id']} · {card['designation'] or 'No designation'}",
        "profile": card,
    }


def get_leave_balance(user, year=None):
    employee = _employee(user)
    year = _as_int(year, timezone.localdate().year, 2000, 2100)
    data = attendance_services.leave_balance_for(employee, year)
    remaining = {row["leave_type"]: row["remaining"] for row in data["balances"]}
    summary = (
        f"Casual: {remaining['CASUAL']} left, sick: {remaining['SICK']} left, "
        f"earned: {remaining['EARNED']} left in {year}."
    )
    return {"ok": True, "summary": summary, **data}


def list_my_leaves(user, status=None, limit=10):
    employee = _employee(user)
    queryset = LeaveRequest.objects.filter(employee=employee).select_related(
        "employee__user"
    )
    if status:
        normalized = str(status).upper()
        if normalized not in LeaveRequest.Status.values:
            _fail(f"Unknown leave status {status}. Use PENDING, APPROVED, REJECTED or CANCELLED.")
        queryset = queryset.filter(status=normalized)
    rows = [_leave_row(leave) for leave in queryset[: _as_int(limit, 10, 1, 25)]]
    return {
        "ok": True,
        "summary": f"Found {len(rows)} leave request(s).",
        "results": rows,
    }


def apply_leave(user, leave_type, start_date, end_date, reason):
    employee = _employee(user)
    leave_type = str(leave_type or "").upper()
    if leave_type not in LeaveRequest.LeaveType.values:
        _fail("leave_type must be one of CASUAL, SICK, EARNED, UNPAID, MATERNITY or PATERNITY.")

    start = _parse_date(start_date, "start_date")
    end = _parse_date(end_date, "end_date")
    if start is None or end is None:
        _fail("Both start_date and end_date are required.")
    if not reason or not str(reason).strip():
        _fail("A short reason is required for a leave request.")

    request_context = SimpleNamespace(user=user)
    serializer = LeaveRequestSerializer(
        data={
            "leave_type": leave_type,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "reason": str(reason).strip(),
        },
        context={"request": request_context},
    )
    serializer.is_valid(raise_exception=True)
    leave = serializer.save(employee=employee)
    log_action(
        None,
        action="CREATE",
        model_name="LeaveRequest",
        object_id=leave.pk,
        description=f"Natt AI created leave for {employee.employee_id}",
        user=user,
        metadata={"source": "natt_ai", "tool": "apply_leave"},
    )
    return {
        "ok": True,
        "summary": (
            f"{leave.get_leave_type_display()} leave requested for "
            f"{leave.start_date:%d %b} to {leave.end_date:%d %b %Y} "
            f"({leave.days} day(s)). Status: pending approval."
        ),
        "leave": _leave_row(leave),
    }


def search_company_policy(user, query):
    tenant = get_tenant(user = user)
    result = grounded_policy_answer(str(query or ""), tenant, user.role)
    result["tenant"] = tenant.slug if tenant else ""
    result["role"] = user.role
    return result


def draft_leave_request(user, leave_type, start_date, end_date, reason):
    employee = _employee(user)
    leave_type = str(leave_type or "").upper()
    if leave_type not in LeaveRequest.LeaveType.values:
        _fail("leave_type must be one of CASUAL, SICK, EARNED, UNPAID, MATERNITY or PATERNITY.")
    start = _parse_date(start_date, "start_date")
    end = _parse_date(end_date, "end_date")
    if start is None or end is None:
        _fail("Both start_date and end_date are required.")
    if not reason or not str(reason).strip():
        _fail("A short reason is required for a leave request.")
    if end < start:
        start, end = end, start
    balance = attendance_services.leave_balance_for(employee, start.year)
    remaining = {row["leave_type"]: row["remaining"] for row in balance["balances"]}
    days = (end - start).days + 1
    if leave_type in remaining and remaining[leave_type] < days:
        _fail(
            f"Insufficient {leave_type.lower()} balance: {remaining[leave_type]} day(s) left, "
            f"but this request needs {days} day(s)."
        )
    payload = {
        "leave_type": leave_type,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "reason": str(reason).strip(),
        "days": days,
    }
    summary = (
        f"{leave_type.title()} leave for {days} day(s), {start:%d %b %Y} to {end:%d %b %Y}. "
        f"Reason: {payload['reason']}"
    )
    pending = PendingAction.objects.create(
        tenant=getattr(user, "tenant", None),
        user=user,
        action_type="draft_leave_request",
        payload=payload,
        summary=summary,
    )
    return {
        "ok": True,
        "summary": f"Draft ready — please confirm before I submit it. {summary}",
        "pending_action": {
            "id": pending.pk,
            "action_type": pending.action_type,
            "status": pending.status,
            "summary": summary,
            "payload": payload,
        },
    }


def cancel_leave(user, leave_id):
    employee = _employee(user)
    leave = LeaveRequest.objects.filter(
        pk=_as_int(leave_id, 0, 0, 10**9), employee=employee
    ).first()
    if leave is None:
        _fail("I couldn't find that leave request on your account.")
    attendance_services.cancel_leave(leave)
    log_action(
        None,
        action="UPDATE",
        model_name="LeaveRequest",
        object_id=leave.pk,
        description=f"Natt AI cancelled leave for {employee.employee_id}",
        user=user,
        metadata={"source": "natt_ai", "tool": "cancel_leave"},
    )
    return {
        "ok": True,
        "summary": f"Leave request #{leave.id} has been cancelled.",
        "leave": _leave_row(leave),
    }


def get_today_attendance(user):
    employee = _employee(user)
    record = Attendance.objects.filter(
        employee=employee, date=timezone.localdate()
    ).first()
    if record is None:
        return {
            "ok": True,
            "summary": "You have not marked attendance today.",
            "attendance": None,
        }
    data = {
        "date": record.date.isoformat(),
        "status": record.status,
        "check_in": record.check_in_time,
        "check_out": record.check_out_time,
        "worked_hours": float(record.worked_hours),
        "overtime_hours": float(record.overtime_hours),
        "is_late": record.is_late,
    }
    summary = f"Today: {record.status.lower()}, {data['worked_hours']} hours logged."
    return {"ok": True, "summary": summary, "attendance": data}


def get_attendance_summary(user, month=None, year=None):
    employee = _employee(user)
    today = timezone.localdate()
    month = _as_int(month, today.month, 1, 12)
    year = _as_int(year, today.year, 2000, 2100)
    queryset = Attendance.objects.filter(
        employee=employee, date__year=year, date__month=month
    )
    totals = queryset.aggregate(hours=Sum("worked_hours"), overtime=Sum("overtime_hours"))
    present = queryset.filter(status__in=["PRESENT", "LATE", "WFH"]).count()
    leave = queryset.filter(status=Attendance.Status.LEAVE).count()
    absent = queryset.filter(status=Attendance.Status.ABSENT).count()
    late = queryset.filter(is_late=True).count()
    summary = (
        f"{present} present, {late} late, {leave} on leave, {absent} absent; "
        f"{round(float(totals['hours'] or 0), 2)} hours logged."
    )
    return {
        "ok": True,
        "summary": summary,
        "month": month,
        "year": year,
        "present": present,
        "late": late,
        "leave": leave,
        "absent": absent,
        "worked_hours": round(float(totals["hours"] or 0), 2),
        "overtime_hours": round(float(totals["overtime"] or 0), 2),
    }


def check_in(user):
    employee = _employee(user)
    record = attendance_services.check_in(employee)
    log_action(
        None,
        action="UPDATE",
        model_name="Attendance",
        object_id=record.pk,
        description=f"Natt AI checked in {employee.employee_id}",
        user=user,
        metadata={"source": "natt_ai"},
    )
    return {
        "ok": True,
        "summary": f"Checked in at {record.check_in_time}.",
        "attendance": {
            "date": record.date.isoformat(),
            "check_in": record.check_in_time,
            "status": record.status,
        },
    }


def check_out(user):
    employee = _employee(user)
    record = attendance_services.check_out(employee)
    log_action(
        None,
        action="UPDATE",
        model_name="Attendance",
        object_id=record.pk,
        description=f"Natt AI checked out {employee.employee_id}",
        user=user,
        metadata={"source": "natt_ai"},
    )
    return {
        "ok": True,
        "summary": f"Checked out at {record.check_out_time}. {float(record.worked_hours)} hours logged.",
        "attendance": {
            "date": record.date.isoformat(),
            "check_out": record.check_out_time,
            "worked_hours": float(record.worked_hours),
            "overtime_hours": float(record.overtime_hours),
        },
    }


def get_my_payslips(user, year=None, limit=6):
    employee = _employee(user)
    queryset = Payslip.objects.filter(employee=employee).select_related("payroll_run")
    if year:
        queryset = queryset.filter(payroll_run__year=_as_int(year, timezone.localdate().year, 2000, 2100))
    payslips = list(
        queryset.order_by("-payroll_run__year", "-payroll_run__month")[
            : _as_int(limit, 6, 1, 24)
        ]
    )
    rows = [
        {
            "month": slip.payroll_run.month,
            "year": slip.payroll_run.year,
            "gross": _money(slip.gross),
            "deductions": _money(slip.total_deductions),
            "net_pay": _money(slip.net_pay),
            "status": slip.status,
        }
        for slip in payslips
    ]
    if rows:
        latest = rows[0]
        summary = (
            f"Latest payslip: {latest['month']:02d}/{latest['year']}, "
            f"net {latest['net_pay']:.0f} {settings.NATT_AI['CURRENCY']}."
        )
    else:
        summary = "No payslips are available yet."
    return {"ok": True, "summary": summary, "results": rows}


def list_open_jobs(user, limit=8):
    jobs = JobPosting.objects.filter(status=JobPosting.Status.OPEN).select_related(
        "department"
    )[: _as_int(limit, 8, 1, 20)]
    rows = [
        {
            "title": job.title,
            "department": job.department.name if job.department else None,
            "location": job.location or ("Remote" if job.is_remote else None),
            "employment_type": job.employment_type,
            "openings": job.openings,
            "salary_min": _money(job.salary_min),
            "salary_max": _money(job.salary_max),
            "closing_date": job.closing_date.isoformat() if job.closing_date else None,
        }
        for job in jobs
    ]
    return {
        "ok": True,
        "summary": f"{len(rows)} open role(s).",
        "results": rows,
    }


def get_leave_policy(user):
    quotas = {
        leave_type: quota
        for leave_type, quota in attendance_services.LEAVE_QUOTAS.items()
    }
    return {
        "ok": True,
        "summary": "Standard leave quotas and attendance policy.",
        "quotas": quotas,
        "policy": {
            "work_start_hour": settings.HRMS["WORK_START_HOUR"],
            "late_grace_minutes": settings.HRMS["LATE_GRACE_MINUTES"],
            "standard_work_hours": settings.HRMS["STANDARD_WORK_HOURS"],
            "overtime_multiplier": settings.HRMS["OVERTIME_MULTIPLIER"],
        },
    }


def get_company_info(user):
    """Company information shared with every employee (synthesised aggregates).

    Available to all roles. Contains no names, emails, salaries or payroll
    figures -- only counts, department structure and public policy values.
    """
    today = timezone.localdate()
    departments = [
        {
            "name": dept.name,
            "code": dept.code,
            "headcount": dept.employees.filter(status=Employee.Status.ACTIVE).count(),
        }
        for dept in Department.objects.all()
    ]
    data = {
        "company_name": settings.HRMS["COMPANY_NAME"],
        "total_employees": Employee.objects.count(),
        "active_employees": Employee.objects.filter(status=Employee.Status.ACTIVE).count(),
        "departments": departments,
        "open_jobs": JobPosting.objects.filter(status=JobPosting.Status.OPEN).count(),
        "present_today": Attendance.objects.filter(
            date=today,
            status__in=[
                Attendance.Status.PRESENT,
                Attendance.Status.LATE,
                Attendance.Status.WFH,
            ],
        ).count(),
        "on_leave_today": Attendance.objects.filter(
            date=today, status=Attendance.Status.LEAVE
        ).count(),
        "leave_quotas": dict(attendance_services.LEAVE_QUOTAS),
        "policy": {
            "work_start_hour": settings.HRMS["WORK_START_HOUR"],
            "work_end_hour": settings.HRMS["WORK_END_HOUR"],
            "late_grace_minutes": settings.HRMS["LATE_GRACE_MINUTES"],
            "standard_work_hours": settings.HRMS["STANDARD_WORK_HOURS"],
        },
    }
    return {
        "ok": True,
        "summary": (
            f"{data['company_name']}: {data['active_employees']} active employees "
            f"across {len(departments)} department(s), {data['open_jobs']} open role(s), "
            f"{data['present_today']} present and {data['on_leave_today']} on leave today."
        ),
        "company": data,
    }


def get_company_leave_info(user):
    """Who is on approved leave today -- shareable with all employees.

    Names, department and dates only: no leave type and no reason, so
    medical/family details are never exposed company-wide.
    """
    today = timezone.localdate()
    leaves = (
        LeaveRequest.objects.filter(
            status=LeaveRequest.Status.APPROVED,
            start_date__lte=today,
            end_date__gte=today,
        )
        .select_related("employee__user", "employee__department")
        .order_by("employee__user__first_name")[:50]
    )
    rows = [
        {
            "name": leave.employee.user.full_name,
            "department": leave.employee.department.name if leave.employee.department else None,
            "start_date": leave.start_date.isoformat(),
            "end_date": leave.end_date.isoformat(),
        }
        for leave in leaves
    ]
    return {
        "ok": True,
        "summary": f"{len(rows)} employee(s) on approved leave today.",
        "results": rows,
    }


def list_team_employees(user, search=None, limit=10):
    queryset = _scoped_employees(user)
    if search:
        term = str(search).strip()
        queryset = queryset.filter(
            Q(user__first_name__icontains=term)
            | Q(user__last_name__icontains=term)
            | Q(employee_id__icontains=term)
            | Q(user__email__icontains=term)
        )
    include_salary = user.is_admin or user.is_hr
    rows = [
        _employee_card(employee, include_salary=include_salary)
        for employee in queryset[: _as_int(limit, 10, 1, 25)]
    ]
    return {
        "ok": True,
        "summary": f"{len(rows)} employee(s) in scope.",
        "results": rows,
    }


def list_pending_leaves(user, limit=15):
    employees = _scoped_employees(user)
    leaves = LeaveRequest.objects.filter(
        employee__in=employees, status=LeaveRequest.Status.PENDING
    ).select_related("employee__user")[: _as_int(limit, 15, 1, 50)]
    rows = [_leave_row(leave) for leave in leaves]
    return {
        "ok": True,
        "summary": f"{len(rows)} pending leave request(s).",
        "results": rows,
    }


def decide_leave(user, leave_id, decision, comment=""):
    employees = _scoped_employees(user)
    leave = LeaveRequest.objects.filter(
        pk=_as_int(leave_id, 0, 0, 10**9), employee__in=employees
    ).first()
    if leave is None:
        _fail("I couldn't find a pending leave request with that id in your scope.")
    decision = str(decision or "").upper()
    attendance_services.decide_leave(
        leave, reviewer=user, decision=decision, comment=str(comment or "")
    )
    log_action(
        None,
        action="APPROVE" if leave.status == LeaveRequest.Status.APPROVED else "REJECT",
        model_name="LeaveRequest",
        object_id=leave.pk,
        description=f"Natt AI marked leave {leave.status.lower()} for {leave.employee.employee_id}",
        user=user,
        metadata={"source": "natt_ai", "tool": "decide_leave"},
    )
    return {
        "ok": True,
        "summary": f"Leave request #{leave.id} {leave.status.lower()} for {leave.employee.user.full_name}.",
        "leave": _leave_row(leave),
    }


def get_team_attendance(user, date=None, limit=30):
    employees = _scoped_employees(user)
    target = _parse_date(date, "date") or timezone.localdate()
    records = Attendance.objects.filter(
        employee__in=employees, date=target
    ).select_related("employee__user", "employee__department")[
        : _as_int(limit, 30, 1, 100)
    ]
    rows = [
        {
            "employee_id": record.employee.employee_id,
            "name": record.employee.user.full_name,
            "department": record.employee.department.name
            if record.employee.department
            else None,
            "status": record.status,
            "check_in": record.check_in_time,
            "check_out": record.check_out_time,
            "worked_hours": float(record.worked_hours),
        }
        for record in records
    ]
    return {
        "ok": True,
        "summary": f"{len(rows)} attendance record(s) on {target.isoformat()}.",
        "date": target.isoformat(),
        "results": rows,
    }


def get_company_overview(user):
    today = timezone.localdate()
    active = Employee.objects.filter(status=Employee.Status.ACTIVE)
    attendance = Attendance.objects.filter(date=today)
    data = {
        "headcount": Employee.objects.count(),
        "active_employees": active.count(),
        "on_leave_today": attendance.filter(status=Attendance.Status.LEAVE).count(),
        "present_today": attendance.filter(
            status__in=[
                Attendance.Status.PRESENT,
                Attendance.Status.LATE,
                Attendance.Status.WFH,
            ]
        ).count(),
        "pending_leave_requests": LeaveRequest.objects.filter(
            status=LeaveRequest.Status.PENDING
        ).count(),
        "open_jobs": JobPosting.objects.filter(status=JobPosting.Status.OPEN).count(),
    }
    if user.is_admin or user.is_hr:
        data["monthly_payroll_cost"] = _money(
            active.aggregate(total=Sum("base_salary"))["total"]
        )
    return {
        "ok": True,
        "summary": (
            f"{data['active_employees']} active employees, {data['present_today']} present "
            f"today, {data['on_leave_today']} on leave."
        ),
        "overview": data,
    }


def get_payroll_summary(user, year=None):
    queryset = PayrollRun.objects.all()
    if year:
        queryset = queryset.filter(year=_as_int(year, timezone.localdate().year, 2000, 2100))
    runs = queryset[:6]
    rows = [
        {
            "month": run.month,
            "year": run.year,
            "status": run.status,
            "total_gross": _money(run.total_gross),
            "total_deductions": _money(run.total_deductions),
            "total_net": _money(run.total_net),
            "payslip_count": run.payslips.count(),
        }
        for run in runs
    ]
    summary = (
        f"Latest payroll {rows[0]['month']:02d}/{rows[0]['year']} is {rows[0]['status'].lower()} "
        f"with net {rows[0]['total_net']:.0f} {settings.NATT_AI['CURRENCY']}."
        if rows
        else "No payroll runs have been created yet."
    )
    return {"ok": True, "summary": summary, "results": rows}


def get_employee_payslips(user, employee_code, year=None, limit=6):
    employee = _scoped_employee(user, employee_code)
    queryset = Payslip.objects.filter(employee=employee).select_related("payroll_run")
    if year:
        queryset = queryset.filter(payroll_run__year=_as_int(year, timezone.localdate().year, 2000, 2100))
    rows = [
        {
            "month": slip.payroll_run.month,
            "year": slip.payroll_run.year,
            "gross": _money(slip.gross),
            "deductions": _money(slip.total_deductions),
            "net_pay": _money(slip.net_pay),
            "status": slip.status,
        }
        for slip in queryset.order_by("-payroll_run__year", "-payroll_run__month")[
            : _as_int(limit, 6, 1, 24)
        ]
    ]
    return {
        "ok": True,
        "summary": f"{len(rows)} payslip(s) for {employee.user.full_name} ({employee.employee_id}).",
        "results": rows,
    }


def get_employee_details(user, employee_code):
    employee = _scoped_employee(user, employee_code)
    return {
        "ok": True,
        "summary": f"{employee.user.full_name} · {employee.employee_id}",
        "employee": _employee_card(
            employee, include_salary=user.is_admin or user.is_hr
        ),
    }


def get_recruitment_pipeline(user):
    pipeline = list(
        JobApplication.objects.values("stage").annotate(count=Count("id")).order_by("stage")
    )
    open_jobs = JobPosting.objects.filter(status=JobPosting.Status.OPEN).count()
    total = JobApplication.objects.count()
    return {
        "ok": True,
        "summary": f"{open_jobs} open role(s), {total} application(s) in the pipeline.",
        "open_jobs": open_jobs,
        "total_applications": total,
        "pipeline": pipeline,
    }


def mark_attendance(user, employee_code, status, date=None):
    employee = _scoped_employee(user, employee_code)
    if not (user.is_admin or user.is_hr):
        raise PermissionDenied("Only HR can mark attendance for another employee.")
    target = _parse_date(date, "date") or timezone.localdate()
    normalized = str(status or "").upper()
    if normalized not in Attendance.Status.values:
        _fail("status must be PRESENT, LATE, HALF_DAY, ABSENT, WFH, LEAVE or HOLIDAY.")
    record, created = Attendance.objects.update_or_create(
        employee=employee,
        date=target,
        defaults={"status": normalized, "worked_hours": 0, "overtime_hours": 0, "is_late": False},
    )
    log_action(
        None,
        action="CREATE" if created else "UPDATE",
        model_name="Attendance",
        object_id=record.pk,
        description=f"Natt AI marked {normalized} for {employee.employee_id} on {target}",
        user=user,
        metadata={"source": "natt_ai", "tool": "mark_attendance"},
    )
    return {
        "ok": True,
        "summary": f"Marked {normalized} for {employee.user.full_name} on {target.isoformat()}.",
        "attendance": {
            "employee_id": employee.employee_id,
            "date": target.isoformat(),
            "status": normalized,
        },
    }


TOOLS = {
    tool.name: tool
    for tool in [
        Tool(
            "get_my_profile",
            "Get the signed-in user's own employee profile, department, manager and salary.",
            _schema({}),
            get_my_profile,
            ALL_ROLES,
        ),
        Tool(
            "get_leave_balance",
            "Get remaining casual, sick, earned and other leave days for the signed-in user.",
            _schema({"year": {"type": "integer", "description": "Calendar year, default current"}}),
            get_leave_balance,
            ALL_ROLES,
        ),
        Tool(
            "list_my_leaves",
            "List the signed-in user's own leave requests, optionally filtered by status.",
            _schema(
                {
                    "status": {
                        "type": "string",
                        "enum": ["PENDING", "APPROVED", "REJECTED", "CANCELLED"],
                    },
                    "limit": {"type": "integer"},
                }
            ),
            list_my_leaves,
            ALL_ROLES,
        ),
        Tool(
            "apply_leave",
            "Submit a leave request for the signed-in user. Only call after leave type, start date, end date and reason are known.",
            _schema(
                {
                    "leave_type": {
                        "type": "string",
                        "enum": ["CASUAL", "SICK", "EARNED", "UNPAID", "MATERNITY", "PATERNITY"],
                    },
                    "start_date": {"type": "string", "description": "ISO date YYYY-MM-DD"},
                    "end_date": {"type": "string", "description": "ISO date YYYY-MM-DD"},
                    "reason": {"type": "string", "description": "Short reason for the request"},
                },
                ["leave_type", "start_date", "end_date", "reason"],
            ),
            apply_leave,
            ALL_ROLES,
        ),
        Tool(
            "cancel_leave",
            "Cancel one of the signed-in user's pending leave requests by id.",
            _schema({"leave_id": {"type": "integer"}}, ["leave_id"]),
            cancel_leave,
            ALL_ROLES,
        ),
        Tool(
            "get_today_attendance",
            "Get the signed-in user's attendance mark for today.",
            _schema({}),
            get_today_attendance,
            ALL_ROLES,
        ),
        Tool(
            "get_attendance_summary",
            "Get the signed-in user's attendance totals for a month.",
            _schema(
                {
                    "month": {"type": "integer", "description": "1-12, default current month"},
                    "year": {"type": "integer", "description": "Default current year"},
                }
            ),
            get_attendance_summary,
            ALL_ROLES,
        ),
        Tool(
            "check_in",
            "Check the signed-in user in for today.",
            _schema({}),
            check_in,
            ALL_ROLES,
        ),
        Tool(
            "check_out",
            "Check the signed-in user out for today.",
            _schema({}),
            check_out,
            ALL_ROLES,
        ),
        Tool(
            "get_my_payslips",
            "List the signed-in user's own recent payslips with gross, deductions and net pay.",
            _schema(
                {
                    "year": {"type": "integer"},
                    "limit": {"type": "integer"},
                }
            ),
            get_my_payslips,
            ALL_ROLES,
        ),
        Tool(
            "list_open_jobs",
            "List current open job postings.",
            _schema({"limit": {"type": "integer"}}),
            list_open_jobs,
            ALL_ROLES,
        ),
        Tool(
            "get_leave_policy",
            "Get leave quotas and attendance policy values.",
            _schema({}),
            get_leave_policy,
            ALL_ROLES,
        ),
        Tool(
            "get_company_info",
            "Get company information shared with all employees: company name, departments with headcounts, open roles, today's present/on-leave counts, leave quotas and work policy. Aggregates only, no personal data.",
            _schema({}),
            get_company_info,
            ALL_ROLES,
        ),
        Tool(
            "get_company_leave_info",
            "List employees on approved leave today (name, department and dates only, no reason or leave type). Shared with all employees.",
            _schema({}),
            get_company_leave_info,
            ALL_ROLES,
        ),
        Tool(
            "get_employee_details",
            "Get details for an employee visible to the signed-in user by employee code.",
            _schema({"employee_code": {"type": "string"}}, ["employee_code"]),
            get_employee_details,
            PEOPLE_ROLES,
        ),
        Tool(
            "list_team_employees",
            "Search employees in the signed-in user's scope (whole company for HR, direct reports for managers).",
            _schema(
                {
                    "search": {"type": "string", "description": "Name, email or employee code"},
                    "limit": {"type": "integer"},
                }
            ),
            list_team_employees,
            PEOPLE_ROLES,
        ),
        Tool(
            "list_pending_leaves",
            "List pending leave requests in the signed-in user's scope.",
            _schema({"limit": {"type": "integer"}}),
            list_pending_leaves,
            PEOPLE_ROLES,
        ),
        Tool(
            "decide_leave",
            "Approve or reject a pending leave request in scope (managers and HR only).",
            _schema(
                {
                    "leave_id": {"type": "integer"},
                    "decision": {"type": "string", "enum": ["APPROVED", "REJECTED"]},
                    "comment": {"type": "string"},
                },
                ["leave_id", "decision"],
            ),
            decide_leave,
            PEOPLE_ROLES,
        ),
        Tool(
            "get_team_attendance",
            "Get attendance for the signed-in user's team or company on a date.",
            _schema({"date": {"type": "string", "description": "ISO date, default today"}}),
            get_team_attendance,
            PEOPLE_ROLES,
        ),
        Tool(
            "mark_attendance",
            "Mark attendance for an employee (HR and admin only).",
            _schema(
                {
                    "employee_code": {"type": "string"},
                    "date": {"type": "string", "description": "ISO date, default today"},
                    "status": {
                        "type": "string",
                        "enum": ["PRESENT", "LATE", "HALF_DAY", "ABSENT", "WFH", "LEAVE", "HOLIDAY"],
                    },
                },
                ["employee_code", "status"],
            ),
            mark_attendance,
            HR_ROLES,
        ),
        Tool(
            "get_company_overview",
            "Get headcount, today's attendance, pending leave and open role counts.",
            _schema({}),
            get_company_overview,
            PEOPLE_ROLES,
        ),
        Tool(
            "search_company_policy",
            "Search the company's policy documents (leave, WFH, benefits, IT/HR policy) with citations. Use for any policy question.",
            _schema({"query": {"type": "string", "description": "Policy question or keywords"}}, ["query"]),
            search_company_policy,
            ALL_ROLES,
        ),
        Tool(
            "draft_leave_request",
            "Draft a leave request for the signed-in user WITHOUT submitting it. Creates a confirmation card the user must approve. Only call after leave type, start date, end date and reason are known.",
            _schema(
                {
                    "leave_type": {
                        "type": "string",
                        "enum": ["CASUAL", "SICK", "EARNED", "UNPAID", "MATERNITY", "PATERNITY"],
                    },
                    "start_date": {"type": "string", "description": "ISO date YYYY-MM-DD"},
                    "end_date": {"type": "string", "description": "ISO date YYYY-MM-DD"},
                    "reason": {"type": "string", "description": "Short reason for the request"},
                },
                ["leave_type", "start_date", "end_date", "reason"],
            ),
            draft_leave_request,
            ALL_ROLES,
        ),
        Tool(
            "get_payroll_summary",
            "Get recent payroll runs and totals (HR and admin only).",
            _schema({"year": {"type": "integer"}}),
            get_payroll_summary,
            HR_ROLES,
        ),
        Tool(
            "get_employee_payslips",
            "Get payslips for an employee in scope (managers see direct reports, HR sees everyone).",
            _schema(
                {
                    "employee_code": {"type": "string"},
                    "year": {"type": "integer"},
                },
                ["employee_code"],
            ),
            get_employee_payslips,
            PEOPLE_ROLES,
        ),
        Tool(
            "get_recruitment_pipeline",
            "Get open roles and application counts by stage.",
            _schema({}),
            get_recruitment_pipeline,
            PEOPLE_ROLES,
        ),
    ]
}


def tools_for(user):
    return [
        tool
        for tool in TOOLS.values()
        if user.is_admin or user.role in tool.roles
    ]


def schemas_for(user):
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            },
        }
        for tool in tools_for(user)
    ]


def _error_text(exc):
    detail = getattr(exc, "detail", None)
    if detail is None:
        return str(exc)
    if isinstance(detail, dict):
        parts = []
        for key, value in detail.items():
            text = value[0] if isinstance(value, (list, tuple)) and value else value
            parts.append(str(text) if key == "non_field_errors" else f"{key}: {text}")
        return "; ".join(parts)
    if isinstance(detail, (list, tuple)):
        return "; ".join(str(item) for item in detail)
    return str(detail)


# Tools that take an employee_code are re-scoped here, before the handler,
# so the deterministic gate -- not the model -- decides who is visible.
_EMPLOYEE_CODE_TOOLS = frozenset(
    {"get_employee_details", "get_employee_payslips", "mark_attendance"}
)


def _audit_tool_call(user, name, ok, error="", result=None):
    from audits.models import AuditLog

    metadata = {"source": "natt_ai", "tool": name, "ok": ok, "error": error[:200]}
    if result is not None:
        if result.get("grounded") is not None:
            metadata["grounded"] = bool(result.get("grounded"))
        if result.get("citations") is not None:
            metadata["citations"] = len(result.get("citations") or [])
    if not ok:
        action = AuditLog.Action.RBAC_BLOCKED
    elif name == "search_company_policy":
        action = AuditLog.Action.POLICY_QUERY
    else:
        action = AuditLog.Action.AI_TOOL_CALL
    log_action(
        None,
        action=action,
        model_name="AssistantTool",
        description=f"Natt AI tool {name} {'allowed' if ok else 'blocked'} for role {user.role}",
        user=user,
        tenant=getattr(user, "tenant", None),
        audit_status=AuditLog.Status.ALLOWED if ok else AuditLog.Status.BLOCKED,
        tool_name=name,
        reason=error[:300],
        metadata=metadata,
    )


def execute(user, name, arguments, user_text=""):
    """Run a tool safely and return a JSON-serialisable result.

    Every call passes the deterministic verifier (role, argument allowlist,
    write-intent) and, for employee_code tools, a row-scope pre-check before
    the handler runs. Every call -- allowed or blocked -- is audit logged.
    """
    tool = TOOLS.get(name)
    if tool is None:
        _audit_tool_call(user, name, False, "unknown tool")
        return {"ok": False, "error": f"Unknown tool: {name}"}

    ok, error, cleaned = verify_tool_call(user, tool, arguments, user_text=user_text)
    if not ok:
        _audit_tool_call(user, name, False, error)
        return {"ok": False, "error": error}

    if name in _EMPLOYEE_CODE_TOOLS and cleaned.get("employee_code"):
        try:
            _scoped_employee(user, cleaned["employee_code"])
        except (ValidationError, PermissionDenied) as exc:
            message = _error_text(exc)
            _audit_tool_call(user, name, False, message)
            return {"ok": False, "error": message}

    try:
        result = tool.handler(user, **cleaned)
    except (ValidationError, PermissionDenied) as exc:
        message = _error_text(exc)
        _audit_tool_call(user, name, False, message)
        return {"ok": False, "error": message}
    except TypeError:
        _audit_tool_call(user, name, False, "invalid arguments")
        return {"ok": False, "error": "The tool was called with invalid arguments."}
    except Exception:
        logger.exception("Natt AI tool %s failed", name)
        _audit_tool_call(user, name, False, "handler error")
        return {"ok": False, "error": "That action could not be completed."}

    _audit_tool_call(user, name, True, result=result)
    return result
