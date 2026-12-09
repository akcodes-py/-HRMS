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
"""

import hmac
from datetime import date

from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from attendence.models import Attendance, LeaveRequest
from audits.utils import log_action
from employees.models import Employee
from jobs.models import JobPosting

from .n8n import verify_signature, webhook_secret

ALLOWED_ACTIONS = ("ping", "missing_attendance", "bulk_mark_attendance", "dashboard_summary")


def _parse_date(value):
    if not value:
        return timezone.localdate()
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


class N8nWebhookRequestSerializer(serializers.Serializer):
    action = serializers.CharField(required=False, help_text="ping | missing_attendance | bulk_mark_attendance | dashboard_summary")
    date = serializers.CharField(required=False, help_text="YYYY-MM-DD (defaults to today)")
    status = serializers.CharField(required=False, help_text="Attendance status for bulk_mark_attendance")
    employees = serializers.ListField(child=serializers.IntegerField(), required=False)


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
