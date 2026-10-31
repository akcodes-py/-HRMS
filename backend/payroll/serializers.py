from rest_framework import serializers

from .models import PayrollRun, Payslip, SalaryStructure


class SalaryStructureSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    monthly_gross = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    annual_ctc = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = SalaryStructure
        fields = [
            "id",
            "employee",
            "employee_name",
            "employee_code",
            "basic",
            "hra",
            "conveyance",
            "medical",
            "special_allowance",
            "provident_fund_percent",
            "tax_percent",
            "professional_tax",
            "currency",
            "effective_from",
            "monthly_gross",
            "annual_ctc",
            "updated_at",
        ]


class PayslipSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    department = serializers.CharField(
        source="employee.department.name", read_only=True, default=""
    )
    designation = serializers.CharField(
        source="employee.designation.title", read_only=True, default=""
    )
    month = serializers.IntegerField(source="payroll_run.month", read_only=True)
    year = serializers.IntegerField(source="payroll_run.year", read_only=True)

    class Meta:
        model = Payslip
        fields = [
            "id",
            "payroll_run",
            "employee",
            "employee_name",
            "employee_code",
            "department",
            "designation",
            "month",
            "year",
            "days_present",
            "loss_of_pay_days",
            "basic",
            "hra",
            "allowances",
            "bonus",
            "overtime_amount",
            "gross",
            "provident_fund",
            "tax",
            "professional_tax",
            "other_deductions",
            "total_deductions",
            "net_pay",
            "status",
            "created_at",
        ]
        read_only_fields = [
            "gross",
            "total_deductions",
            "net_pay",
            "created_at",
        ]


class PayrollRunSerializer(serializers.ModelSerializer):
    payslip_count = serializers.SerializerMethodField()
    period = serializers.CharField(source="get_month_display_name", read_only=True)
    processed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = PayrollRun
        fields = [
            "id",
            "month",
            "year",
            "period",
            "status",
            "notes",
            "processed_by",
            "processed_by_name",
            "processed_at",
            "total_gross",
            "total_deductions",
            "total_net",
            "payslip_count",
            "created_at",
        ]
        read_only_fields = [
            "status",
            "processed_by",
            "processed_at",
            "total_gross",
            "total_deductions",
            "total_net",
            "created_at",
        ]

    def get_payslip_count(self, obj):
        return obj.payslips.count()

    def get_processed_by_name(self, obj):
        return obj.processed_by.full_name if obj.processed_by else None

    def validate_month(self, value):
        if not 1 <= value <= 12:
            raise serializers.ValidationError("Month must be between 1 and 12.")
        return value

    def validate_year(self, value):
        if not 2000 <= value <= 2100:
            raise serializers.ValidationError("Year must be between 2000 and 2100.")
        return value
