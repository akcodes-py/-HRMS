import csv

from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from audits.utils import log_action
from config.permissions import IsAdminOrHR, IsAdminOrHRorReadOnly
from integrations.n8n import emit_event

from .models import Department, Designation, Employee
from .serializers import (
    DepartmentSerializer,
    DesignationSerializer,
    EmployeeListSerializer,
    EmployeeSerializer,
)


class DepartmentViewSet(viewsets.ModelViewSet):
    queryset = Department.objects.select_related("head__user").all()
    serializer_class = DepartmentSerializer
    permission_classes = [IsAdminOrHRorReadOnly]
    search_fields = ["name", "code", "description"]
    ordering_fields = ["name", "code"]


class DesignationViewSet(viewsets.ModelViewSet):
    queryset = Designation.objects.select_related("department").all()
    serializer_class = DesignationSerializer
    permission_classes = [IsAdminOrHRorReadOnly]
    filterset_fields = ["department"]
    search_fields = ["title", "level"]
    ordering_fields = ["title", "department__name"]


class EmployeeViewSet(viewsets.ModelViewSet):
    queryset = Employee.objects.select_related(
        "user", "department", "designation", "manager__user"
    ).all()
    permission_classes = [IsAdminOrHRorReadOnly]
    filterset_fields = ["department", "designation", "status", "employment_type", "manager"]
    search_fields = [
        "employee_id",
        "user__first_name",
        "user__last_name",
        "user__email",
        "designation__title",
    ]
    ordering_fields = ["employee_id", "date_of_joining", "base_salary", "user__first_name"]

    def get_serializer_class(self):
        if self.action == "list":
            return EmployeeListSerializer
        return EmployeeSerializer

    def perform_create(self, serializer):
        employee = serializer.save()
        log_action(
            self.request,
            action="CREATE",
            model_name="Employee",
            object_id=employee.pk,
            description=f"Onboarded {employee.user.full_name} ({employee.employee_id})",
        )
        emit_event(
            "employee.created",
            {
                "employee_id": employee.employee_id,
                "name": employee.user.full_name,
                "email": employee.user.email,
                "department": employee.department.name if employee.department else None,
            },
        )

    def perform_update(self, serializer):
        employee = serializer.save()
        log_action(
            self.request,
            action="UPDATE",
            model_name="Employee",
            object_id=employee.pk,
            description=f"Updated employee {employee.employee_id}",
        )

    def perform_destroy(self, instance):
        log_action(
            self.request,
            action="DELETE",
            model_name="Employee",
            object_id=instance.pk,
            description=f"Deleted employee {instance.employee_id}",
        )
        instance.user.delete()

    @action(detail=False, methods=["get"])
    def me(self, request):
        employee = getattr(request.user, "employee", None)
        if not employee:
            return Response(
                {"detail": "No employee profile linked to this account."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(EmployeeSerializer(employee).data)

    @action(detail=False, methods=["get"])
    def stats(self, request):
        qs = self.get_queryset()
        by_department = list(
            qs.values("department__name")
            .annotate(count=Count("id"))
            .order_by("-count")
        )
        by_status = list(qs.values("status").annotate(count=Count("id")))
        by_type = list(qs.values("employment_type").annotate(count=Count("id")))
        return Response(
            {
                "total": qs.count(),
                "active": qs.filter(status="ACTIVE").count(),
                "on_leave": qs.filter(status="ON_LEAVE").count(),
                "probation": qs.filter(status="PROBATION").count(),
                "departments": qs.filter(department__isnull=False)
                .values("department")
                .distinct()
                .count(),
                "payroll_monthly_cost": qs.filter(status="ACTIVE").aggregate(
                    total=Sum("base_salary")
                )["total"]
                or 0,
                "by_department": by_department,
                "by_status": by_status,
                "by_type": by_type,
            }
        )

    @action(detail=False, methods=["get"])
    def org_chart(self, request):
        top = self.get_queryset().filter(manager__isnull=True)
        return Response(self._serialize_tree(top))

    def _serialize_tree(self, queryset):
        nodes = []
        for employee in queryset:
            nodes.append(
                {
                    "id": employee.id,
                    "employee_id": employee.employee_id,
                    "name": employee.user.full_name,
                    "designation": employee.designation.title
                    if employee.designation
                    else None,
                    "department": employee.department.name if employee.department else None,
                    "reports": self._serialize_tree(employee.reports.select_related("user")),
                }
            )
        return nodes

    @action(detail=False, methods=["get"])
    def export(self, request):
        """Download the employee directory as CSV."""
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="employees.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "Employee ID",
                "Name",
                "Email",
                "Department",
                "Designation",
                "Status",
                "Type",
                "Joining Date",
                "Base Salary",
            ]
        )
        for employee in self.get_queryset():
            writer.writerow(
                [
                    employee.employee_id,
                    employee.user.full_name,
                    employee.user.email,
                    employee.department.name if employee.department else "",
                    employee.designation.title if employee.designation else "",
                    employee.status,
                    employee.employment_type,
                    employee.date_of_joining,
                    employee.base_salary,
                ]
            )
        return response

    @action(detail=False, methods=["get"], permission_classes=[IsAdminOrHR])
    def managers(self, request):
        managers = self.get_queryset().filter(
            Q(user__role__in=["MANAGER", "HR", "ADMIN"]) | Q(reports__isnull=False)
        ).distinct()
        return Response(EmployeeListSerializer(managers, many=True).data)
