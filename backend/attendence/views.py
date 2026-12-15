from datetime import date

from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from audits.utils import log_action
from config.permissions import IsManagerOrAbove
from integrations.n8n import emit_event
from employees.models import Employee

from . import services
from .models import Attendance, LeaveRequest
from .serializers import AttendanceSerializer, LeaveDecisionSerializer, LeaveRequestSerializer


class AttendanceViewSet(viewsets.ModelViewSet):
    serializer_class = AttendanceSerializer
    filterset_fields = {
        "status": ["exact"],
        "employee": ["exact"],
        "date": ["exact", "gte", "lte"],
        "employee__department": ["exact"],
    }
    ordering_fields = ["date", "worked_hours", "status"]
    search_fields = ["employee__user__first_name", "employee__user__last_name", "employee__employee_id"]

    def get_queryset(self):
        user = self.request.user
        qs = Attendance.objects.select_related(
            "employee__user", "employee__department"
        ).all()
        if user.is_admin or user.is_hr:
            return qs
        employee = getattr(user, "employee", None)
        if not employee:
            return qs.none()
        if user.is_manager:
            return qs.filter(Q(employee=employee) | Q(employee__manager=employee))
        return qs.filter(employee=employee)

    def _can_manage(self):
        return self.request.user.is_admin or self.request.user.is_hr

    def perform_create(self, serializer):
        if not self._can_manage() and serializer.validated_data.get("employee") != getattr(
            self.request.user, "employee", None
        ):
            raise PermissionDenied("You can only record your own attendance.")
        attendance = serializer.save()
        if attendance.check_in:
            attendance.date = attendance.check_in.date()
            attendance.recalculate()
        log_action(
            self.request,
            action="CREATE",
            model_name="Attendance",
            object_id=attendance.pk,
            description=f"Attendance for {attendance.employee.employee_id} on {attendance.date}",
        )

    def perform_update(self, serializer):
        attendance = serializer.save()
        log_action(
            self.request,
            action="UPDATE",
            model_name="Attendance",
            object_id=attendance.pk,
            description=f"Attendance updated for {attendance.employee.employee_id}",
        )

    @action(detail=False, methods=["get"])
    def today(self, request):
        employee = getattr(request.user, "employee", None)
        if not employee:
            return Response({"detail": "No employee profile."}, status=404)
        record = Attendance.objects.filter(
            employee=employee, date=timezone.localdate()
        ).first()
        if not record:
            return Response({"checked_in": False, "record": None})
        return Response(
            {
                "checked_in": True,
                "checked_out": bool(record.check_out),
                "record": AttendanceSerializer(record).data,
            }
        )

    @action(detail=False, methods=["post"])
    def check_in(self, request):
        employee = services.employee_for(request.user)
        record = services.check_in(employee)
        log_action(
            request,
            action="UPDATE",
            model_name="Attendance",
            object_id=record.pk,
            description=f"{employee.employee_id} checked in",
        )
        emit_event(
            "attendance.checked_in",
            {
                "employee_id": employee.employee_id,
                "email": employee.user.email,
                "date": str(record.date),
                "check_in": record.check_in.isoformat() if record.check_in else None,
                "is_late": record.is_late,
            },
        )
        return Response(AttendanceSerializer(record).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"])
    def check_out(self, request):
        employee = services.employee_for(request.user)
        record = services.check_out(employee)
        log_action(
            request,
            action="UPDATE",
            model_name="Attendance",
            object_id=record.pk,
            description=f"{employee.employee_id} checked out",
        )
        emit_event(
            "attendance.checked_out",
            {
                "employee_id": employee.employee_id,
                "email": employee.user.email,
                "date": str(record.date),
                "worked_hours": str(record.worked_hours),
                "overtime_hours": str(record.overtime_hours),
            },
        )
        return Response(AttendanceSerializer(record).data)

    @action(detail=False, methods=["get"])
    def summary(self, request):
        today = timezone.localdate()
        month = int(request.query_params.get("month", today.month))
        year = int(request.query_params.get("year", today.year))

        qs = self.get_queryset().filter(date__year=year, date__month=month)
        totals = qs.aggregate(
            total_hours=Sum("worked_hours"),
            overtime=Sum("overtime_hours"),
            avg_hours=Avg("worked_hours"),
        )
        by_status = list(qs.values("status").annotate(count=Count("id")).order_by("-count"))
        daily = list(
            qs.values("date")
            .annotate(
                present=Count("id", filter=Q(status__in=["PRESENT", "WFH"])),
                late=Count("id", filter=Q(status=Attendance.Status.LATE)),
                absent=Count("id", filter=Q(status=Attendance.Status.ABSENT)),
                hours=Sum("worked_hours"),
            )
            .order_by("date")
        )
        return Response(
            {
                "month": month,
                "year": year,
                "total_records": qs.count(),
                "total_hours": round(totals["total_hours"] or 0, 2),
                "overtime_hours": round(totals["overtime"] or 0, 2),
                "average_hours": round(totals["avg_hours"] or 0, 2),
                "late_count": qs.filter(is_late=True).count(),
                "by_status": by_status,
                "daily": daily,
            }
        )

    @action(detail=False, methods=["post"])
    def bulk_mark(self, request):
        """Mark a day for many employees at once (HR only)."""
        if not self._can_manage():
            raise PermissionDenied("Only HR can bulk mark attendance.")
        day = request.data.get("date") or timezone.localdate()
        status_value = request.data.get("status", Attendance.Status.ABSENT)
        employee_ids = request.data.get("employees") or []
        qs = Employee.objects.all()
        if employee_ids:
            qs = qs.filter(id__in=employee_ids)
        created = 0
        for employee in qs:
            _, was_created = Attendance.objects.get_or_create(
                employee=employee,
                date=day,
                defaults={"status": status_value},
            )
            created += int(was_created)
        log_action(
            request,
            action="CREATE",
            model_name="Attendance",
            description=f"Bulk marked {status_value} for {created} employees on {day}",
        )
        emit_event(
            "attendance.bulk_marked",
            {"date": str(day), "status": status_value, "created": created},
        )
        return Response({"created": created, "date": day, "status": status_value})


class LeaveRequestViewSet(viewsets.ModelViewSet):
    serializer_class = LeaveRequestSerializer
    filterset_fields = ["status", "leave_type", "employee"]
    ordering_fields = ["created_at", "start_date", "status"]
    search_fields = ["employee__user__first_name", "employee__user__last_name"]

    def get_queryset(self):
        user = self.request.user
        qs = LeaveRequest.objects.select_related(
            "employee__user", "reviewed_by"
        ).all()
        tenant = getattr(user, "tenant", None)
        if tenant is not None:
            qs = qs.filter(employee__tenant=tenant)
        if user.is_admin or user.is_hr:
            return qs
        employee = getattr(user, "employee", None)
        if not employee:
            return qs.none()
        if user.is_manager:
            return qs.filter(Q(employee=employee) | Q(employee__manager=employee))
        return qs.filter(employee=employee)

    def perform_create(self, serializer):
        user = self.request.user
        employee = serializer.validated_data.get("employee")
        if not (user.is_admin or user.is_hr):
            employee = getattr(user, "employee", None)
        if not employee:
            raise ValidationError({"employee": "An employee must be specified."})
        leave = serializer.save(employee=employee)
        log_action(
            self.request,
            action="CREATE",
            model_name="LeaveRequest",
            description=f"Leave request created for {employee.employee_id}",
        )
        emit_event(
            "leave.requested",
            {
                "leave_id": leave.pk,
                "employee_id": employee.employee_id,
                "email": employee.user.email,
                "leave_type": leave.leave_type,
                "start_date": str(leave.start_date),
                "end_date": str(leave.end_date),
                "days": leave.days,
            },
            tenant=getattr(employee, "tenant", None),
        )

    @action(detail=True, methods=["post"], permission_classes=[IsManagerOrAbove])
    def decide(self, request, pk=None):
        leave = self.get_object()
        serializer = LeaveDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.decide_leave(
            leave,
            reviewer=request.user,
            decision=serializer.validated_data["status"],
            comment=serializer.validated_data.get("review_comment", ""),
        )
        log_action(
            request,
            action="APPROVE" if leave.status == LeaveRequest.Status.APPROVED else "REJECT",
            model_name="LeaveRequest",
            object_id=leave.pk,
            description=f"Leave {leave.status.lower()} for {leave.employee.employee_id}",
        )
        emit_event(
            f"leave.{leave.status.lower()}",
            {
                "leave_id": leave.pk,
                "employee_id": leave.employee.employee_id,
                "email": leave.employee.user.email,
                "leave_type": leave.leave_type,
                "start_date": str(leave.start_date),
                "end_date": str(leave.end_date),
                "reviewed_by": request.user.email,
                "review_comment": leave.review_comment,
            },
            tenant=getattr(leave.employee, "tenant", None),
        )
        return Response(LeaveRequestSerializer(leave).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        leave = self.get_object()
        services.cancel_leave(leave)
        log_action(
            request,
            action="UPDATE",
            model_name="LeaveRequest",
            object_id=leave.pk,
            description=f"Leave cancelled for {leave.employee.employee_id}",
        )
        emit_event(
            "leave.cancelled",
            {
                "leave_id": leave.pk,
                "employee_id": leave.employee.employee_id,
                "email": leave.employee.user.email,
                "leave_type": leave.leave_type,
                "start_date": str(leave.start_date),
                "end_date": str(leave.end_date),
            },
            tenant=getattr(leave.employee, "tenant", None),
        )
        return Response(LeaveRequestSerializer(leave).data)

    @action(detail=False, methods=["get"])
    def balance(self, request):
        employee = services.employee_for(request.user)
        year = int(request.query_params.get("year", date.today().year))
        return Response(services.leave_balance_for(employee, year))
