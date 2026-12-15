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
        from django.conf import settings

        from core.cache import cached_payload

        payload = cached_payload(
            "report:dashboard",
            request,
            settings.CACHE_DASHBOARD_SECONDS,
            lambda: self._build(request),
        )
        return Response(payload)

    def _build(self, request):
        today = timezone.localdate()
        tenant = getattr(request.user, "tenant", None)
        employees = Employee.objects.all()
        attendance_scope = Attendance.objects.all()
        payroll_scope = PayrollRun.objects.all()
        jobs_scope = JobPosting.objects.all()
        applications_scope = JobApplication.objects.all()
        if tenant is not None:
            employees = employees.filter(tenant=tenant)
            attendance_scope = attendance_scope.filter(employee__tenant=tenant)
            payroll_scope = payroll_scope.filter(tenant=tenant)
            jobs_scope = jobs_scope.filter(tenant=tenant)
            applications_scope = applications_scope.filter(tenant=tenant)
        active = employees.filter(status=Employee.Status.ACTIVE)

        attendance_today = attendance_scope.filter(date=today)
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

        recent_logs = _human_recent_activity(
            only_user=request.user if request.user.role == "EMPLOYEE" else None,
            tenant=tenant,
        )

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
            attendance_scope.filter(date__gte=last_30)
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
        my_leave_balance = {}
        my_pending = 0
        if my_profile:
            from attendence import services as attendance_services

            balance_data = attendance_services.leave_balance_for(my_profile, today.year)
            my_leave_balance = {
                row["leave_type"]: row["remaining"] for row in balance_data["balances"]
            }
            my_pending = LeaveRequest.objects.filter(
                employee=my_profile, status=LeaveRequest.Status.PENDING
            ).count()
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

        last_run = payroll_scope.first()
        is_employee = request.user.role == "EMPLOYEE"

        payload = {
                "generated_at": timezone.now(),
                "scope": "employee" if is_employee else "company",
                "company": {
                    "headcount": employees.count(),
                    "active_employees": active.count(),
                    "probation": employees.filter(status="PROBATION").count(),
                    "on_leave": employees.filter(status="ON_LEAVE").count(),
                    "departments": (
                        Department.objects.filter(
                            employees__tenant=tenant
                        ).distinct().count()
                        if tenant is not None
                        else Department.objects.count()
                    ),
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
                    "leave_requests": LeaveRequest.objects.filter(
                        status="PENDING",
                        **({"employee__tenant": tenant} if tenant is not None else {}),
                    ).count(),
                    "open_jobs": jobs_scope.filter(status="OPEN").count(),
                    "applications": applications_scope.filter(
                        stage__in=["APPLIED", "SCREENING", "INTERVIEW"]
                    ).count(),
                },
                "payroll": {
                    "last_run": last_run.month if last_run else None,
                    "last_run_year": last_run.year if last_run else None,
                    "total_net_last_run": last_run.total_net if last_run else 0,
                    "payslip_count": last_run.payslips.count() if last_run else 0,
                },
                "charts": {
                    "headcount_by_department": headcount_by_dept,
                    "attendance_trend": list(trend),
                },
                "recent_activity": recent_logs,
                "upcoming_birthdays": upcoming_birthdays[:5],
                "me": {
                    "employee_id": my_profile.employee_id if my_profile else None,
                    "today": my_today,
                    "approved_leaves_this_year": my_leave_balance_used,
                    "leave_balance": my_leave_balance,
                    "pending_my_requests": my_pending,
                },
            }
        if is_employee:
            payload["company"] = {
                "headcount": 0,
                "active_employees": 0,
                "probation": 0,
                "on_leave": 0,
                "departments": 0,
                "monthly_payroll_cost": 0,
            }
            payload["payroll"] = {
                "last_run": None,
                "last_run_year": None,
                "total_net_last_run": 0,
                "payslip_count": 0,
            }
            payload["pending_actions"] = {
                "leave_requests": 0,
                "open_jobs": 0,
                "applications": 0,
            }
            payload["charts"] = {"headcount_by_department": [], "attendance_trend": []}
            payload["upcoming_birthdays"] = []
        return payload


def _tool_label(tool_name):
    return (tool_name or "AI action").replace("_", " ")


def _action_verb(action):
    return {
        "CREATE": "created",
        "UPDATE": "updated",
        "DELETE": "deleted",
        "APPROVE": "approved",
        "REJECT": "rejected",
        "LOGIN": "signed in",
        "LOGOUT": "signed out",
        "GENERATE": "generated",
    }.get(action, "updated")


def _activity_text(log, actor):
    tool = log.tool_name or ""
    label = _tool_label(tool)
    if tool == "interview_booking":
        return f"{actor} scheduled a meeting"
    if tool == "meeting_cancelled":
        return f"{actor} cancelled a scheduled meeting"
    if tool == "INTEGRITY_FLAG":
        return f"Integrity flag raised during an interview with {actor}"
    if log.status in ("BLOCKED", "INJECTION_BLOCKED"):
        if tool == "screen_input":
            return f"Blocked unauthorized prompt injection attempt by {actor}"
        return f"Blocked unauthorized {label} attempt by {actor}"
    if tool == "search_company_policy":
        return f"{actor} queried Natt AI (policy search)"
    if log.action == "AI_TOOL_CALL" and tool:
        return f"{actor} queried Natt AI ({label})"
    if log.model_name == "LeaveRequest":
        if log.action == "APPROVE":
            return f"{actor} approved a leave request"
        if log.action == "REJECT":
            return f"{actor} rejected a leave request"
        if log.action in ("CREATE", "UPDATE"):
            return f"{actor} submitted a leave request"
    if log.action in ("LOGIN", "AUTH_LOGIN"):
        return f"{actor} signed in"
    if log.action == "LOGOUT":
        return f"{actor} signed out"
    resource = (log.model_name or "record").replace("_", " ")
    return f"{actor} {_action_verb(log.action)} {resource}"


def _human_recent_activity(only_user = None, tenant = None):
    entries = []
    logs = AuditLog.objects.select_related("user").order_by("-created_at")
    if only_user is not None:
        logs = logs.filter(user=only_user)
    if tenant is not None:
        logs = logs.filter(tenant=tenant)
    logs = logs[:40]
    for log in logs:
        description = (log.description or "").strip()
        if description.startswith(("POST /api/", "PUT /api/", "PATCH /api/", "DELETE /api/")):
            continue
        actor = log.user.full_name if log.user else "System"
        text = _activity_text(log, actor)
        entries.append(
            {
                "id": log.pk,
                "actor": actor,
                "action": log.action,
                "status": log.status,
                "tool_name": log.tool_name,
                "description": text,
                "created_at": log.created_at,
            }
        )
        if len(entries) >= 8:
            break
    return entries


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


class EvalsReportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        import json

        from config.permissions import IsHRAdmin
        from evals.runner import report_path

        if not IsHRAdmin().has_permission(request, self):
            return Response({"detail": "HR and Admin only."}, status = 403)
        path = report_path()
        if not path.exists():
            return Response(
                {"detail": "No eval report yet. Run python manage.py run_ai_evals --offline."},
                status = 404,
            )
        return Response(json.loads(path.read_text(encoding = "utf-8")))


class AnalyticsOverviewView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from config.permissions import IsHRAdmin

        if not IsHRAdmin().has_permission(request, self):
            return Response({"detail": "HR and Admin only."}, status = 403)
        from django.conf import settings

        from core.cache import cached_payload

        payload = cached_payload(
            "report:analytics",
            request,
            settings.CACHE_ANALYTICS_SECONDS,
            lambda: self._build(request),
            tenant_wide = True,
        )
        return Response(payload)

    def _build(self, request):
        from django.db.models import Avg, Q

        from audits.models import AuditLog
        from integrations.models import WebhookEvent
        from jobs.models import CandidateScreening
        from report.models import EmployeeFeedback
        from tenancy.utils import get_tenant

        tenant = get_tenant(request=request)
        tenant_filter = {"tenant": tenant} if tenant else {}
        employees = Employee.objects.filter(**tenant_filter)
        active = employees.filter(status=Employee.Status.ACTIVE)
        year = timezone.localdate().year
        approved_days = (
            LeaveRequest.objects.filter(
                status=LeaveRequest.Status.APPROVED,
                start_date__year=year,
                **tenant_filter,
            ).count()
        )
        total_entitlement = 35 * max(1, active.count())
        leave_utilization = round(100 * approved_days / total_entitlement, 1) if total_entitlement else 0
        audit_qs = AuditLog.objects.filter(**tenant_filter)
        ai_queries = audit_qs.filter(action="AI_TOOL_CALL").count()
        security_blocks = audit_qs.filter(
            status__in=[AuditLog.Status.BLOCKED, AuditLog.Status.INJECTION_BLOCKED]
        ).count()
        avg_fit = (
            CandidateScreening.objects.filter(**tenant_filter).aggregate(v=Avg("fit_score"))["v"]
            or 0
        )
        feedback = EmployeeFeedback.objects.filter(**tenant_filter).order_by("-created_at")[:50]
        pulse = _pulse_summary(feedback)
        from employees.models import OnboardingPlan
        from jobs.models import (
            CandidateScreening,
            ScheduledInterview,
            ScreeningSession,
            TechnicalVideoSession,
        )

        funnel = {
            "screened": CandidateScreening.objects.filter(**tenant_filter).count(),
            "voice_screen": ScreeningSession.objects.filter(
                status=ScreeningSession.Status.COMPLETED, **tenant_filter
            ).count(),
            "technical_video": TechnicalVideoSession.objects.filter(
                status=TechnicalVideoSession.Status.COMPLETED, **tenant_filter
            ).count(),
            "scheduled": ScheduledInterview.objects.filter(**tenant_filter).count(),
            "hired": OnboardingPlan.objects.filter(**tenant_filter).count(),
        }
        plans = OnboardingPlan.objects.filter(**tenant_filter)
        quiz_done = plans.filter(quiz_score__gt=0).count()
        onboarding_stats = {
            "plans": plans.count(),
            "quiz_completed": quiz_done,
            "quiz_completion_rate": round(100 * quiz_done / plans.count(), 1) if plans.count() else 0,
            "avg_quiz_score": round(
                float(plans.aggregate(v=Avg("quiz_score"))["v"] or 0), 1
            ),
        }
        policy_audits = [
            entry
            for entry in audit_qs.filter(action=AuditLog.Action.POLICY_QUERY)
            if "grounded" in (entry.metadata or {}) or "citations" in (entry.metadata or {})
        ]
        grounded_count = sum(
            1
            for entry in policy_audits
            if (entry.metadata or {}).get("grounded")
            or (entry.metadata or {}).get("citations", 0)
        )
        total_policy_queries = len(policy_audits)
        governance = {
            "grounded_rate": round((grounded_count / total_policy_queries) * 100)
            if total_policy_queries
            else 0,
            "grounded_policy_queries": grounded_count,
            "total_policy_queries": total_policy_queries,
            "rbac_blocks": audit_qs.filter(
                status=AuditLog.Status.BLOCKED
            ).count(),
            "injection_blocks": audit_qs.filter(
                status=AuditLog.Status.INJECTION_BLOCKED
            ).count(),
            "integrity_flags": audit_qs.filter(tool_name="INTEGRITY_FLAG").count(),
        }
        webhooks = WebhookEvent.objects.filter(**tenant_filter)[:20]
        return (
            {
                "tenant": tenant.slug if tenant else "",
                "tenant_name": tenant.name if tenant else "",
                "kpis": {
                    "active_headcount": active.count(),
                    "leave_utilization_percent": leave_utilization,
                    "ai_queries_handled": ai_queries,
                    "security_blocks": security_blocks,
                    "avg_candidate_fit_score": round(float(avg_fit), 1),
                },
                "pulse": pulse,
                "funnel": funnel,
                "onboarding": onboarding_stats,
                "governance": governance,
                "webhooks": [
                    {
                        "id": w.pk,
                        "event_type": w.event_type,
                        "status": w.status,
                        "response_code": w.response_code,
                        "created_at": w.created_at.isoformat(),
                        "payload": w.payload,
                    }
                    for w in webhooks
                ],
            }
        )


def _pulse_summary(feedback):
    items = list(feedback)
    if not items:
        return {
            "summary": "No employee feedback yet for this organization.",
            "top_strengths": [],
            "attrition_risks": [],
            "recommended_actions": [],
            "total": 0,
        }
    positive = [f for f in items if f.sentiment.upper() == "POSITIVE"]
    negative = [f for f in items if f.sentiment.upper() == "NEGATIVE"]
    strengths = []
    risks = []
    for item in positive[:3]:
        strengths.append(item.content[:160])
    for item in negative[:3]:
        risks.append(item.content[:160])
    actions = []
    if negative:
        actions.append("Schedule stay-interviews with teams showing negative sentiment.")
    if len(negative) >= 3:
        actions.append("Review workload and manager effectiveness in flagged departments.")
    if positive:
        actions.append("Recognize and share practices from positively-rated teams.")
    if not actions:
        actions.append("Continue monthly pulse surveys to track trends.")
    return {
        "summary": (
            f"{len(items)} anonymized feedback entries analyzed: "
            f"{len(positive)} positive, {len(negative)} negative."
        ),
        "top_strengths": strengths,
        "attrition_risks": risks,
        "recommended_actions": actions,
        "total": len(items),
    }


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
