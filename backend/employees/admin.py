from django.contrib import admin

from .models import Department, Designation, Employee


class DesignationInline(admin.TabularInline):
    model = Designation
    extra = 0


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "headcount")
    search_fields = ("name", "code")
    inlines = [DesignationInline]


@admin.register(Designation)
class DesignationAdmin(admin.ModelAdmin):
    list_display = ("title", "department", "level", "min_salary", "max_salary")
    list_filter = ("department", "level")
    search_fields = ("title",)


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = (
        "employee_id",
        "user",
        "department",
        "designation",
        "status",
        "employment_type",
        "date_of_joining",
    )
    list_filter = ("status", "employment_type", "department")
    search_fields = ("employee_id", "user__email", "user__first_name", "user__last_name")
    autocomplete_fields = ("manager",)
    readonly_fields = ("employee_id", "created_at", "updated_at")
    fieldsets = (
        ("Identity", {"fields": ("employee_id", "user", "manager")}),
        ("Organisation", {"fields": ("department", "designation", "work_location")}),
        ("Employment", {"fields": ("employment_type", "status", "date_of_joining", "date_of_birth")}),
        ("Compensation", {"fields": ("base_salary", "bank_name", "bank_account", "ifsc", "pan")}),
        ("Emergency", {"fields": ("emergency_contact_name", "emergency_contact_phone")}),
        ("Other", {"fields": ("notes", "created_at", "updated_at")}),
    )
