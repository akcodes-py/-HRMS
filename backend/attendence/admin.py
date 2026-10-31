from django.contrib import admin

from .models import Attendance, LeaveRequest


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = (
        "employee",
        "date",
        "status",
        "check_in",
        "check_out",
        "worked_hours",
        "is_late",
    )
    list_filter = ("status", "is_late", "date")
    search_fields = ("employee__employee_id", "employee__user__email")
    date_hierarchy = "date"


@admin.register(LeaveRequest)
class LeaveRequestAdmin(admin.ModelAdmin):
    list_display = ("employee", "leave_type", "start_date", "end_date", "status", "reviewed_by")
    list_filter = ("status", "leave_type")
    search_fields = ("employee__employee_id", "employee__user__email")
