from rest_framework import serializers

from employees.models import Employee

from .models import Attendance, LeaveRequest


class AttendanceSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    department = serializers.CharField(
        source="employee.department.name", read_only=True, default=""
    )
    check_in_time = serializers.CharField(read_only=True)
    check_out_time = serializers.CharField(read_only=True)

    class Meta:
        model = Attendance
        fields = [
            "id",
            "employee",
            "employee_name",
            "employee_code",
            "department",
            "date",
            "check_in",
            "check_out",
            "check_in_time",
            "check_out_time",
            "status",
            "worked_hours",
            "overtime_hours",
            "is_late",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["worked_hours", "overtime_hours", "is_late", "updated_at"]

    def validate(self, attrs):
        check_in = attrs.get("check_in", getattr(self.instance, "check_in", None))
        check_out = attrs.get("check_out", getattr(self.instance, "check_out", None))
        if check_in and check_out and check_out < check_in:
            raise serializers.ValidationError(
                {"check_out": "Check out cannot be earlier than check in."}
            )
        return attrs

    def create(self, validated_data):
        attendance = super().create(validated_data)
        if attendance.check_in:
            attendance.date = attendance.check_in.date()
            attendance.recalculate()
        return attendance

    def update(self, instance, validated_data):
        attendance = super().update(instance, validated_data)
        if attendance.check_in:
            attendance.recalculate()
        return attendance


class LeaveRequestSerializer(serializers.ModelSerializer):
    employee = serializers.PrimaryKeyRelatedField(
        queryset=Employee.objects.all(), required=False
    )
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    leave_type_display = serializers.CharField(source="get_leave_type_display", read_only=True)
    days = serializers.IntegerField(read_only=True)
    reviewed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = LeaveRequest
        fields = [
            "id",
            "employee",
            "employee_name",
            "employee_code",
            "leave_type",
            "leave_type_display",
            "start_date",
            "end_date",
            "days",
            "reason",
            "status",
            "reviewed_by",
            "reviewed_by_name",
            "reviewed_at",
            "review_comment",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["reviewed_by", "reviewed_at", "review_comment", "status"]

    def get_reviewed_by_name(self, obj):
        return obj.reviewed_by.full_name if obj.reviewed_by else None

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError(
                {"end_date": "End date cannot be before the start date."}
            )
        employee = attrs.get("employee", getattr(self.instance, "employee", None))
        if employee is None:
            request = self.context.get("request")
            employee = getattr(getattr(request, "user", None), "employee", None)
        if employee is None:
            return attrs
        overlapping = LeaveRequest.objects.filter(
            employee=employee,
            status__in=[LeaveRequest.Status.PENDING, LeaveRequest.Status.APPROVED],
            start_date__lte=end,
            end_date__gte=start,
        )
        if self.instance:
            overlapping = overlapping.exclude(pk=self.instance.pk)
        if overlapping.exists():
            raise serializers.ValidationError(
                "An overlapping leave request already exists for this employee."
            )
        return attrs


class LeaveDecisionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[LeaveRequest.Status.APPROVED, LeaveRequest.Status.REJECTED]
    )
    review_comment = serializers.CharField(required=False, allow_blank=True)
