from django.contrib import admin

from .models import PayrollRun, Payslip, SalaryStructure


class PayslipInline(admin.TabularInline):
    model = Payslip
    extra = 0
    readonly_fields = ("gross", "total_deductions", "net_pay")


@admin.register(SalaryStructure)
class SalaryStructureAdmin(admin.ModelAdmin):
    list_display = ("employee", "basic", "hra", "monthly_gross", "effective_from")
    search_fields = ("employee__employee_id", "employee__user__email")


@admin.register(PayrollRun)
class PayrollRunAdmin(admin.ModelAdmin):
    list_display = ("month", "year", "status", "total_gross", "total_net", "processed_at")
    list_filter = ("status", "year")
    inlines = [PayslipInline]


@admin.register(Payslip)
class PayslipAdmin(admin.ModelAdmin):
    list_display = ("employee", "payroll_run", "gross", "total_deductions", "net_pay", "status")
    list_filter = ("status", "payroll_run__year")
    search_fields = ("employee__employee_id", "employee__user__email")
