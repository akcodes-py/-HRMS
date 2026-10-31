from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from attendence.models import Attendance, LeaveRequest
from audits.models import AuditLog
from audits.serializers import AuditLogSerializer
from employees.models import Department, Employee
from jobs.models import JobApplication, JobPosting
from payroll.models import PayrollRun, Payslip

DASHBOARD_ROLES = {"ADMIN", "HR", "MANAGER"}


class DashboardView(APIView):
    """Single aggregation endpoint powering the dashboard screen."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        today = timezone.localdate()
        employees = Employee.objects.all()
        active = employees.filter(status=Employee.Status.ACTIVE)

        attendance_today = Attendance.objects.filter(date=today)
        present_today = attendance_today.filter(
            status__in=[
                Attendance.Status.PRESENT,
                Attendance.Status.LATE,
                Attendance.Status.WFH,
            ]
        ).count()
        late_today = attendance_today.filter(is_late=True).count()

        payroll_cost = (
            active.aggregate(total=Sum("base_salary"))["total"] or Decimal("0")
        )

        recent_logs = AuditLog.objects.select_related("user")[:8]

        def next_birthday(dob):
            if not dob:
                return None
            try:
                candidate = dob.replace(year=today.year)
            except ValueError:  # 29 Feb on a non leap year
                candidate = date(today.year, 3, 1)
            if candidate < today:
                try:
                    candidate = candidate.replace(year=today.year + 1)
                except ValueError:
                    candidate = date(today.year + 1, 3, 1)
            return candidate

        upcoming_birthdays = []
        for employee in active.filter(date_of_birth__isnull=False):
            upcoming = next_birthday(employee.date_of_birth)
            days_until = (upcoming - today).days
            if 0 <= days_until <= 45:
                upcoming_birthdays.append(
                    {
                        "id": employee.id,
                        "name": employee.user.full_name,
                        "date_of_birth": employee.date_of_birth,
                        "days_until": days_until,
                    }
                )
        upcoming_birthdays.sort(key=lambda item: item["days_until"])

        headcount_by_dept = list(
            active.values("department__name")
            .annotate(count=Count("id"))
            .order_by("-count")
        )

        last_30 = today - timedelta(days=29)
        trend = (
            Attendance.objects.filter(date__gte=last_30)
            .values("date")
            .annotate(
                present=Count("id", filter=Q(status__in=["PRESENT", "WFH", "LATE"])),
                absent=Count("id", filter=Q(status="ABSENT")),
                leave=Count("id", filter=Q(status="LEAVE")),
            )
            .order_by("date")
        )

        my_profile = getattr(request.user, "employee", None)
        my_today = None
        my_leave_balance_used = 0
        if my_profile:
            record = Attendance.objects.filter(employee=my_profile, date=today).first()
            my_today = {
                "checked_in": bool(record and record.check_in),
                "checked_out": bool(record and record.check_out),
                "status": record.status if record else "NOT_MARKED",
                "worked_hours": float(record.worked_hours) if record else 0,
            }
            my_leave_balance_used = (
                LeaveRequest.objects.filter(
                    employee=my_profile,
                    status=LeaveRequest.Status.APPROVED,
                    start_date__year=today.year,
                ).aggregate(total=Count("id"))["total"]
                or 0
            )

        last_run = PayrollRun.objects.first()

        return Response(
            {
                "generated_at": timezone.now(),
                "company": {
                    "headcount": employees.count(),
                    "active_employees": active.count(),
                    "probation": employees.filter(status="PROBATION").count(),
                    "on_leave": employees.filter(status="ON_LEAVE").count(),
                    "departments": Department.objects.count(),
                    "monthly_payroll_cost": payroll_cost,
                },
                "today": {
                    "date": today,
                    "present": present_today,
                    "late": late_today,
                    "absent": attendance_today.filter(status="ABSENT").count(),
                    "on_leave": attendance_today.filter(status="LEAVE").count(),
                    "not_marked": max(0, active.count() - attendance_today.count()),
                    "attendance_rate": round(
                        (present_today / active.count()) * 100, 1
                    )
                    if active.count()
                    else 0,
                },
                "pending_actions": {
                    "leave_requests": LeaveRequest.objects.filter(status="PENDING").count(),
                    "open_jobs": JobPosting.objects.filter(status="OPEN").count(),
                    "applications": JobApplication.objects.filter(
                        stage__in=["APPLIED", "SCREENING", "INTERVIEW"]
                    ).count(),
                },
                "payroll": {
                    "last_run": last_run.month if last_run else None,
                    "last_run_year": last_run.year if last_run else None,
                    "total_net_last_run": last_run.total_net if last_run else 0,
                },
                "charts": {
                    "headcount_by_department": headcount_by_dept,
                    "attendance_trend": list(trend),
                },
                "recent_activity": AuditLogSerializer(recent_logs, many=True).data,
                "upcoming_birthdays": upcoming_birthdays[:5],
                "me": {
                    "employee_id": my_profile.employee_id if my_profile else None,
                    "today": my_today,
                    "approved_leaves_this_year": my_leave_balance_used,
                },
            }
        )


class AttendanceTrendView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        days = int(request.query_params.get("days", 30))
        start = timezone.localdate() - timedelta(days=days - 1)
        qs = (
            Attendance.objects.filter(date__gte=start)
            .values("date")
            .annotate(
                present=Count("id", filter=Q(status__in=["PRESENT", "WFH", "LATE"])),
                absent=Count("id", filter=Q(status="ABSENT")),
                leave=Count("id", filter=Q(status="LEAVE")),
                hours=Sum("worked_hours"),
            )
            .order_by("date")
        )
        return Response({"start": start, "days": days, "results": list(qs)})


class HeadcountView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        year = timezone.localdate().year
        months = []
        for month in range(1, 13):
            joiners = Employee.objects.filter(
                date_of_joining__year=year, date_of_joining__month=month
            ).count()
            leavers = Employee.objects.filter(
                status__in=["RESIGNED", "TERMINATED"],
                updated_at__year=year,
                updated_at__month=month,
            ).count()
            months.append({"month": month, "joiners": joiners, "leavers": leavers})
        return Response(
            {
                "year": year,
                "total": Employee.objects.count(),
                "by_department": list(
                    Employee.objects.values("department__name")
                    .annotate(count=Count("id"))
                    .order_by("-count")
                ),
                "by_type": list(
                    Employee.objects.values("employment_type").annotate(count=Count("id"))
                ),
                "by_status": list(
                    Employee.objects.values("status").annotate(count=Count("id"))
                ),
                "monthly": months,
            }
        )


class PayrollTrendView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        runs = PayrollRun.objects.order_by("year", "month")[:24]
        data = [
            {
                "month": run.month,
                "year": run.year,
                "label": f"{run.month:02d}/{run.year}",
                "gross": run.total_gross,
                "net": run.total_net,
                "deductions": run.total_deductions,
                "status": run.status,
            }
            for run in runs
        ]
        avg_net = Payslip.objects.aggregate(v=Avg("net_pay"))["v"] or 0
        return Response(
            {
                "runs": data,
                "average_net_pay": avg_net,
                "total_payslips": Payslip.objects.count(),
            }
        )


class DepartmentCostView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        rows = (
            Employee.objects.filter(status="ACTIVE")
            .values("department__name", "department__code")
            .annotate(
                headcount=Count("id"),
                monthly_cost=Sum("base_salary"),
            )
            .order_by("-monthly_cost")
        )
        return Response({"results": list(rows)})
