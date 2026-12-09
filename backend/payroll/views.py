from decimal import Decimal

from django.db.models import Q
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from audits.utils import log_action
from config.permissions import IsAdminOrHR
from integrations.n8n import emit_event
from employees.models import Employee

from .models import PayrollRun, Payslip, SalaryStructure
from .serializers import PayrollRunSerializer, PayslipSerializer, SalaryStructureSerializer
from .services import generate_payroll_run


class SalaryStructureViewSet(viewsets.ModelViewSet):
    queryset = SalaryStructure.objects.select_related(
        "employee__user", "employee__designation"
    ).all()
    serializer_class = SalaryStructureSerializer
    permission_classes = [IsAdminOrHR]
    filterset_fields = ["employee"]
    search_fields = ["employee__employee_id", "employee__user__first_name"]

    @action(detail=False, methods=["post"])
    def bulk_create_default(self, request):
        """Create structures for employees that do not have one yet."""
        created = 0
        for employee in Employee.objects.filter(status="ACTIVE", salary_structure__isnull=True):
            gross = Decimal(employee.base_salary or 0)
            SalaryStructure.objects.create(
                employee=employee,
                basic=gross * Decimal("0.50"),
                hra=gross * Decimal("0.20"),
                conveyance=gross * Decimal("0.10"),
                medical=gross * Decimal("0.05"),
                special_allowance=gross * Decimal("0.15"),
            )
            created += 1
        return Response({"created": created})


class PayrollRunViewSet(viewsets.ModelViewSet):
    queryset = PayrollRun.objects.select_related("processed_by").all()
    serializer_class = PayrollRunSerializer
    permission_classes = [IsAdminOrHR]
    filterset_fields = ["status", "year", "month"]
    ordering_fields = ["year", "month", "total_net"]

    def perform_create(self, serializer):
        run = serializer.save()
        log_action(
            self.request,
            action="CREATE",
            model_name="PayrollRun",
            object_id=run.pk,
            description=f"Payroll run created for {run.month:02d}/{run.year}",
        )

    @action(detail=True, methods=["post"])
    def generate(self, request, pk=None):
        run = self.get_object()
        employee_ids = request.data.get("employees")
        employees = None
        if employee_ids:
            employees = Employee.objects.filter(id__in=employee_ids).select_related(
                "user", "salary_structure"
            )
        run = generate_payroll_run(run, employees=employees)
        log_action(
            request,
            action="GENERATE",
            model_name="PayrollRun",
            object_id=run.pk,
            description=f"Payroll generated for {run.month:02d}/{run.year}",
            metadata={"net": str(run.total_net), "employees": run.payslips.count()},
        )
        emit_event(
            "payroll.generated",
            {
                "payroll_run_id": run.pk,
                "month": run.month,
                "year": run.year,
                "total_net": str(run.total_net),
                "payslips": run.payslips.count(),
            },
        )
        return Response(PayrollRunSerializer(run).data)

    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        run = self.get_object()
        if run.status == PayrollRun.Status.DRAFT:
            raise ValidationError("Generate the payroll before publishing it.")
        run.status = PayrollRun.Status.PUBLISHED
        run.save(update_fields=["status"])
        run.payslips.update(status=Payslip.Status.PAID)
        log_action(
            request,
            action="APPROVE",
            model_name="PayrollRun",
            object_id=run.pk,
            description=f"Payroll published for {run.month:02d}/{run.year}",
        )
        emit_event(
            "payroll.published",
            {
                "payroll_run_id": run.pk,
                "month": run.month,
                "year": run.year,
                "total_net": str(run.total_net),
                "payslips": run.payslips.count(),
            },
        )
        return Response(PayrollRunSerializer(run).data)

    @action(detail=True, methods=["get"])
    def payslips(self, request, pk=None):
        run = self.get_object()
        return Response(PayslipSerializer(run.payslips.select_related("employee__user"), many=True).data)

    @action(detail=False, methods=["get"])
    def latest(self, request):
        run = self.get_queryset().first()
        if not run:
            return Response({"detail": "No payroll runs yet."}, status=404)
        return Response(PayrollRunSerializer(run).data)

    def destroy(self, request, *args, **kwargs):
        run = self.get_object()
        if run.status != PayrollRun.Status.DRAFT:
            raise ValidationError("Only draft runs can be deleted.")
        return super().destroy(request, *args, **kwargs)


class PayslipViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PayslipSerializer
    filterset_fields = ["status", "payroll_run", "employee"]
    ordering_fields = ["net_pay", "employee__employee_id"]

    def get_queryset(self):
        user = self.request.user
        qs = Payslip.objects.select_related(
            "employee__user", "employee__department", "employee__designation", "payroll_run"
        ).all()
        year = self.request.query_params.get("year")
        month = self.request.query_params.get("month")
        if year:
            qs = qs.filter(payroll_run__year=year)
        if month:
            qs = qs.filter(payroll_run__month=month)
        if user.is_admin or user.is_hr:
            return qs
        employee = getattr(user, "employee", None)
        if not employee:
            return qs.none()
        if user.is_manager:
            return qs.filter(Q(employee=employee) | Q(employee__manager=employee))
        return qs.filter(employee=employee)

    @action(detail=False, methods=["get"])
    def mine(self, request):
        employee = getattr(request.user, "employee", None)
        if not employee:
            return Response({"detail": "No employee profile."}, status=404)
        qs = self.get_queryset().filter(employee=employee)
        return Response(PayslipSerializer(qs, many=True).data)

    @action(detail=False, methods=["get"])
    def stats(self, request):
        qs = self.get_queryset()
        year = request.query_params.get("year")
        if year:
            qs = qs.filter(payroll_run__year=year)
        from django.db.models import Avg, Sum

        return Response(
            {
                "count": qs.count(),
                "total_gross": qs.aggregate(v=Sum("gross"))["v"] or 0,
                "total_net": qs.aggregate(v=Sum("net_pay"))["v"] or 0,
                "average_net": qs.aggregate(v=Avg("net_pay"))["v"] or 0,
            }
        )

    @action(detail=True, methods=["post"], permission_classes=[IsAdminOrHR])
    def mark_paid(self, request, pk=None):
        payslip = self.get_object()
        payslip.status = Payslip.Status.PAID
        payslip.save(update_fields=["status"])
        return Response(PayslipSerializer(payslip).data)
