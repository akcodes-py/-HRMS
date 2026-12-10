"""Inbound n8n webhook: POST /api/integrations/n8n/

n8n (scheduled or triggered workflows) calls this endpoint with a shared
secret instead of a user JWT, so automations never need user credentials.

Auth (one of):
- ``X-HRMS-Signature: sha256=<hmac>`` over the raw request body, or
- ``X-HRMS-Webhook-Secret: <N8N_WEBHOOK_SECRET>`` header.

Disabled (503) until ``N8N_WEBHOOK_SECRET`` is configured.

Actions (``{"action": ...}``):
- ``ping``                  health check
- ``missing_attendance``    active/probation employees with no row on a date
- ``bulk_mark_attendance``  mark a date for employees (e.g. auto-absent)
- ``dashboard_summary``     headcount / pending leaves / open jobs counts
- ``leave_context``         balance + overlaps + team-on-leave for a request
- ``decide_leave``          approve/reject a pending request (system actor)
- ``pending_leaves``        pending requests awaiting review
- ``job_details``           posting details for candidate screening
- ``update_application``    set stage/rating/notes on an application
- ``payroll_precheck``      payroll anomalies before publishing
- ``new_joiners``           employees who joined in the last N days
- ``employee_summary``      30-day attendance + pending leaves for one employee
"""

import hmac
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from attendence import services as leave_services
from attendence.models import Attendance, LeaveRequest
from audits.utils import log_action
from employees.models import Employee
from jobs.models import JobApplication, JobPosting
from payroll.models import PayrollRun

from .n8n import emit_event, verify_signature, webhook_secret

User = get_user_model()

ALLOWED_ACTIONS = (
    "ping",
    "missing_attendance",
    "bulk_mark_attendance",
    "dashboard_summary",
    "leave_context",
    "decide_leave",
    "pending_leaves",
    "job_details",
    "application_details",
    "update_application",
    "payroll_precheck",
    "new_joiners",
    "employee_summary",
)


def _parse_date(value):
    if not value:
        return timezone.localdate()
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


class N8nWebhookRequestSerializer(serializers.Serializer):
    action = serializers.CharField(required=False, help_text="See ALLOWED_ACTIONS in integrations/views.py")
    date = serializers.CharField(required=False, help_text="YYYY-MM-DD (defaults to today)")
    status = serializers.CharField(required=False, help_text="Attendance status for bulk_mark_attendance")
    employees = serializers.ListField(child=serializers.IntegerField(), required=False)
    leave_id = serializers.IntegerField(required=False)
    decision = serializers.CharField(required=False, help_text="APPROVED or REJECTED (decide_leave)")
    comment = serializers.CharField(required=False)
    job_id = serializers.IntegerField(required=False)
    application_id = serializers.IntegerField(required=False)
    stage = serializers.CharField(required=False)
    rating = serializers.IntegerField(required=False, min_value=0, max_value=5)
    notes = serializers.CharField(required=False)
    payroll_run_id = serializers.IntegerField(required=False)
    employee_id = serializers.CharField(required=False, help_text="EMP#### code (employee_summary)")
    days = serializers.IntegerField(required=False, help_text="Lookback days (new_joiners)")


class N8nWebhookView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    serializer_class = N8nWebhookRequestSerializer

    def post(self, request):
        secret = webhook_secret()
        if not secret:
            return Response(
                {"detail": "n8n integration is disabled. Set N8N_WEBHOOK_SECRET."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        signature = request.headers.get("X-HRMS-Signature", "")
        provided_secret = request.headers.get("X-HRMS-Webhook-Secret", "")
        if signature:
            authorised = verify_signature(request.body or b"", signature, secret)
        else:
            authorised = hmac.compare_digest(provided_secret, secret)
        if not authorised:
            return Response({"detail": "Invalid webhook credentials."}, status=status.HTTP_401_UNAUTHORIZED)

        action = str(request.data.get("action") or "").strip()
        handler = {
            "ping": self._ping,
            "missing_attendance": self._missing_attendance,
            "bulk_mark_attendance": self._bulk_mark_attendance,
            "dashboard_summary": self._dashboard_summary,
            "leave_context": self._leave_context,
            "decide_leave": self._decide_leave,
            "pending_leaves": self._pending_leaves,
            "job_details": self._job_details,
            "application_details": self._application_details,
            "update_application": self._update_application,
            "payroll_precheck": self._payroll_precheck,
            "new_joiners": self._new_joiners,
            "employee_summary": self._employee_summary,
        }.get(action)
        if handler is None:
            return Response(
                {"detail": f"Unknown action '{action}'.", "allowed_actions": list(ALLOWED_ACTIONS)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return handler(request)

    def _ping(self, request):
        return Response({"ok": True, "service": "hrms-n8n", "time": timezone.now().isoformat()})

    def _missing_attendance(self, request):
        day = _parse_date(request.data.get("date"))
        if day is None:
            return Response({"detail": "Invalid date; expected YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST)
        employees = (
            Employee.objects.filter(status__in=[Employee.Status.ACTIVE, Employee.Status.PROBATION])
            .exclude(attendance__date=day)
            .select_related("user", "department")
            .order_by("employee_id")
        )
        missing = [
            {
                "employee_id": employee.employee_id,
                "name": employee.user.full_name,
                "email": employee.user.email,
                "department": employee.department.name if employee.department else None,
            }
            for employee in employees
        ]
        return Response({"date": day.isoformat(), "count": len(missing), "missing": missing})

    def _bulk_mark_attendance(self, request):
        day = _parse_date(request.data.get("date"))
        if day is None:
            return Response({"detail": "Invalid date; expected YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST)
        status_value = request.data.get("status", Attendance.Status.ABSENT)
        if status_value not in Attendance.Status.values:
            return Response(
                {"detail": f"Invalid status '{status_value}'.", "allowed": list(Attendance.Status.values)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        qs = Employee.objects.filter(status__in=[Employee.Status.ACTIVE, Employee.Status.PROBATION])
        employee_ids = request.data.get("employees") or []
        if employee_ids:
            qs = qs.filter(id__in=employee_ids)
        created = 0
        for employee in qs:
            _, was_created = Attendance.objects.get_or_create(
                employee=employee, date=day, defaults={"status": status_value}
            )
            created += int(was_created)
        log_action(
            request,
            action="CREATE",
            model_name="Attendance",
            description=f"n8n bulk marked {status_value} for {created} employees on {day}",
            metadata={"source": "n8n"},
        )
        return Response({"created": created, "date": day.isoformat(), "status": status_value})

    def _dashboard_summary(self, request):
        return Response(
            {
                "active_employees": Employee.objects.filter(status=Employee.Status.ACTIVE).count(),
                "probation_employees": Employee.objects.filter(status=Employee.Status.PROBATION).count(),
                "pending_leaves": LeaveRequest.objects.filter(status=LeaveRequest.Status.PENDING).count(),
                "open_jobs": JobPosting.objects.filter(status=JobPosting.Status.OPEN).count(),
                "checked_in_today": Attendance.objects.filter(
                    date=timezone.localdate(), check_in__isnull=False
                ).count(),
            }
        )

    # -- Agentic HR actions -------------------------------------------------
    # Used by n8n AI workflows (leave assistant, candidate screening,
    # payroll pre-check, weekly digest). All secret-gated above.

    def _get_leave(self, request):
        leave_id = request.data.get("leave_id")
        try:
            return LeaveRequest.objects.select_related("employee__user", "employee__department").get(id=leave_id)
        except (LeaveRequest.DoesNotExist, TypeError, ValueError):
            return None

    def _leave_context(self, request):
        leave = self._get_leave(request)
        if leave is None:
            return Response({"detail": "leave_id not found."}, status=status.HTTP_404_NOT_FOUND)
        employee = leave.employee
        balances = {
            row["leave_type"]: row
            for row in leave_services.leave_balance_for(employee, leave.start_date.year)["balances"]
        }
        overlapping = LeaveRequest.objects.filter(
            employee=employee,
            status=LeaveRequest.Status.APPROVED,
            start_date__lte=leave.end_date,
            end_date__gte=leave.start_date,
        ).exclude(pk=leave.pk)
        team_on_leave = (
            LeaveRequest.objects.filter(
                status=LeaveRequest.Status.APPROVED,
                employee__department=employee.department,
                start_date__lte=leave.end_date,
                end_date__gte=leave.start_date,
            )
            .exclude(employee=employee)
            .select_related("employee__user")
            if employee.department
            else LeaveRequest.objects.none()
        )
        return Response(
            {
                "leave": {
                    "id": leave.pk,
                    "employee_id": employee.employee_id,
                    "name": employee.user.full_name,
                    "email": employee.user.email,
                    "department": employee.department.name if employee.department else None,
                    "leave_type": leave.leave_type,
                    "start_date": str(leave.start_date),
                    "end_date": str(leave.end_date),
                    "days": leave.days,
                    "reason": leave.reason,
                    "status": leave.status,
                },
                "balance": balances.get(leave.leave_type),
                "overlapping_own_approved": overlapping.count(),
                "team_on_leave": [
                    {
                        "employee_id": row.employee.employee_id,
                        "name": row.employee.user.full_name,
                        "start_date": str(row.start_date),
                        "end_date": str(row.end_date),
                    }
                    for row in team_on_leave
                ],
                "team_on_leave_count": team_on_leave.count(),
            }
        )

    def _decide_leave(self, request):
        leave = self._get_leave(request)
        if leave is None:
            return Response({"detail": "leave_id not found."}, status=status.HTTP_404_NOT_FOUND)
        decision = str(request.data.get("decision") or "").strip().upper()
        if decision not in {LeaveRequest.Status.APPROVED, LeaveRequest.Status.REJECTED}:
            return Response(
                {"detail": "decision must be APPROVED or REJECTED."}, status=status.HTTP_400_BAD_REQUEST
            )
        reviewer = (
            User.objects.filter(role__in=[User.Role.ADMIN, User.Role.HR], is_active=True)
            .order_by("id")
            .first()
        )
        if reviewer is None:
            return Response(
                {"detail": "No active ADMIN/HR user to act as reviewer."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        try:
            leave_services.decide_leave(
                leave,
                reviewer=reviewer,
                decision=decision,
                comment=str(request.data.get("comment") or "Decided by n8n automation"),
            )
        except ValidationError as exc:
            return Response({"detail": str(exc.detail)}, status=status.HTTP_400_BAD_REQUEST)
        log_action(
            request,
            action="APPROVE" if decision == LeaveRequest.Status.APPROVED else "REJECT",
            model_name="LeaveRequest",
            object_id=leave.pk,
            description=f"Leave {decision.lower()} for {leave.employee.employee_id} via n8n",
            metadata={"source": "n8n"},
            user=reviewer,
        )
        emit_event(
            f"leave.{decision.lower()}",
            {
                "leave_id": leave.pk,
                "employee_id": leave.employee.employee_id,
                "email": leave.employee.user.email,
                "leave_type": leave.leave_type,
                "start_date": str(leave.start_date),
                "end_date": str(leave.end_date),
                "reviewed_by": reviewer.email,
                "review_comment": leave.review_comment,
                "source": "n8n",
            },
        )
        return Response({"leave_id": leave.pk, "status": leave.status, "decided_by": reviewer.email})

    def _pending_leaves(self, request):
        rows = (
            LeaveRequest.objects.filter(status=LeaveRequest.Status.PENDING)
            .select_related("employee__user", "employee__department")
            .order_by("created_at")[:20]
        )
        return Response(
            {
                "count": rows.count(),
                "pending": [
                    {
                        "leave_id": row.pk,
                        "employee_id": row.employee.employee_id,
                        "name": row.employee.user.full_name,
                        "department": row.employee.department.name if row.employee.department else None,
                        "leave_type": row.leave_type,
                        "start_date": str(row.start_date),
                        "end_date": str(row.end_date),
                        "days": row.days,
                    }
                    for row in rows
                ],
            }
        )

    def _job_details(self, request):
        try:
            job = JobPosting.objects.select_related("department").get(id=request.data.get("job_id"))
        except (JobPosting.DoesNotExist, TypeError, ValueError):
            return Response({"detail": "job_id not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "job_id": job.pk,
                "title": job.title,
                "department": job.department.name if job.department else None,
                "description": job.description,
                "requirements": job.requirements,
                "experience_min": job.experience_min,
                "experience_max": job.experience_max,
                "salary_min": str(job.salary_min),
                "salary_max": str(job.salary_max),
                "openings": job.openings,
                "status": job.status,
                "applications_count": job.applications.count(),
            }
        )

    def _application_details(self, request):
        try:
            application = JobApplication.objects.select_related("job").get(
                id=request.data.get("application_id")
            )
        except (JobApplication.DoesNotExist, TypeError, ValueError):
            return Response({"detail": "application_id not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "application_id": application.pk,
                "candidate_name": application.candidate_name,
                "email": application.email,
                "phone": application.phone,
                "resume_url": application.resume_url,
                "source": application.source,
                "stage": application.stage,
                "rating": application.rating,
                "notes": application.notes,
                "job_id": application.job_id,
                "job_title": application.job.title,
                "job": {
                    "title": application.job.title,
                    "requirements": application.job.requirements,
                    "description": application.job.description,
                    "experience_min": application.job.experience_min,
                    "experience_max": application.job.experience_max,
                },
                "applied_at": application.applied_at.isoformat(),
            }
        )

    def _update_application(self, request):
        try:
            application = JobApplication.objects.select_related("job").get(
                id=request.data.get("application_id")
            )
        except (JobApplication.DoesNotExist, TypeError, ValueError):
            return Response({"detail": "application_id not found."}, status=status.HTTP_404_NOT_FOUND)
        stage = request.data.get("stage")
        if stage is not None:
            stage = str(stage).strip().upper()
            if stage not in JobApplication.Stage.values:
                return Response(
                    {"detail": f"Invalid stage '{stage}'.", "allowed": list(JobApplication.Stage.values)},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            application.stage = stage
        rating = request.data.get("rating")
        if rating is not None:
            try:
                rating = int(rating)
            except (TypeError, ValueError):
                return Response({"detail": "rating must be an integer 0-5."}, status=status.HTTP_400_BAD_REQUEST)
            if not 0 <= rating <= 5:
                return Response({"detail": "rating must be between 0 and 5."}, status=status.HTTP_400_BAD_REQUEST)
            application.rating = rating
        notes = request.data.get("notes")
        if notes is not None:
            application.notes = (application.notes + "\n" + str(notes)).strip() if application.notes else str(notes)
        application.save()
        log_action(
            request,
            action="UPDATE",
            model_name="JobApplication",
            object_id=application.pk,
            description=f"Application for {application.candidate_name} updated via n8n (stage={application.stage}, rating={application.rating})",
            metadata={"source": "n8n"},
        )
        return Response(
            {
                "application_id": application.pk,
                "stage": application.stage,
                "rating": application.rating,
                "candidate_name": application.candidate_name,
                "job_title": application.job.title,
            }
        )

    def _payroll_precheck(self, request):
        run_id = request.data.get("payroll_run_id")
        try:
            run = PayrollRun.objects.get(id=run_id) if run_id else PayrollRun.objects.first()
        except (PayrollRun.DoesNotExist, TypeError, ValueError):
            return Response({"detail": "payroll_run_id not found."}, status=status.HTTP_404_NOT_FOUND)
        if run is None:
            return Response({"detail": "No payroll runs exist yet."}, status=status.HTTP_404_NOT_FOUND)
        payslips = run.payslips.select_related("employee")
        without_structure = list(
            Employee.objects.filter(
                status__in=[Employee.Status.ACTIVE, Employee.Status.PROBATION],
                salary_structure__isnull=True,
            ).values_list("employee_id", flat=True)
        )
        zero_net = list(payslips.filter(net_pay=0).values_list("employee__employee_id", flat=True))
        high_lop = [
            {"employee_id": row.employee.employee_id, "loss_of_pay_days": str(row.loss_of_pay_days)}
            for row in payslips.filter(loss_of_pay_days__gte=5)
        ]
        anomalies = {
            "employees_without_structure": without_structure,
            "zero_net_payslips": zero_net,
            "high_loss_of_pay": high_lop,
        }
        return Response(
            {
                "run": {
                    "id": run.pk,
                    "month": run.month,
                    "year": run.year,
                    "status": run.status,
                    "total_net": str(run.total_net),
                    "payslips": payslips.count(),
                },
                "anomalies": anomalies,
                "anomaly_count": sum(len(v) for v in anomalies.values()),
            }
        )

    def _new_joiners(self, request):
        try:
            days = int(request.data.get("days") or 7)
        except (TypeError, ValueError):
            days = 7
        since = timezone.localdate() - timedelta(days=max(0, days))
        rows = (
            Employee.objects.filter(date_of_joining__gte=since)
            .select_related("user", "department", "designation")
            .order_by("-date_of_joining")
        )
        return Response(
            {
                "since": str(since),
                "count": rows.count(),
                "joiners": [
                    {
                        "employee_id": row.employee_id,
                        "name": row.user.full_name,
                        "email": row.user.email,
                        "department": row.department.name if row.department else None,
                        "designation": row.designation.title if row.designation else None,
                        "date_of_joining": str(row.date_of_joining),
                    }
                    for row in rows
                ],
            }
        )

    def _employee_summary(self, request):
        code = str(request.data.get("employee_id") or "").strip()
        try:
            employee = Employee.objects.select_related("user", "department").get(employee_id=code)
        except Employee.DoesNotExist:
            return Response({"detail": "employee_id not found."}, status=status.HTTP_404_NOT_FOUND)
        since = timezone.localdate() - timedelta(days=30)
        attendance = Attendance.objects.filter(employee=employee, date__gte=since)
        by_status = {row["status"]: row["count"] for row in attendance.values("status").annotate(count=Count("id"))}
        return Response(
            {
                "employee_id": employee.employee_id,
                "name": employee.user.full_name,
                "email": employee.user.email,
                "department": employee.department.name if employee.department else None,
                "attendance_last_30d": by_status,
                "late_count_30d": attendance.filter(is_late=True).count(),
                "pending_leaves": LeaveRequest.objects.filter(
                    employee=employee, status=LeaveRequest.Status.PENDING
                ).count(),
            }
        )
