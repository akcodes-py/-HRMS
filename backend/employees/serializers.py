from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Department, Designation, Employee

User = get_user_model()


class DepartmentSerializer(serializers.ModelSerializer):
    headcount = serializers.IntegerField(read_only=True)
    head_name = serializers.SerializerMethodField()

    class Meta:
        model = Department
        fields = [
            "id",
            "name",
            "code",
            "description",
            "head",
            "head_name",
            "headcount",
            "created_at",
        ]
        read_only_fields = ["created_at"]

    def get_head_name(self, obj):
        return obj.head.user.full_name if obj.head else None


class DesignationSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True)
    employee_count = serializers.SerializerMethodField()

    class Meta:
        model = Designation
        fields = [
            "id",
            "title",
            "department",
            "department_name",
            "level",
            "min_salary",
            "max_salary",
            "employee_count",
        ]

    def get_employee_count(self, obj):
        return obj.employees.count()

    def validate(self, attrs):
        min_salary = attrs.get("min_salary", getattr(self.instance, "min_salary", 0))
        max_salary = attrs.get("max_salary", getattr(self.instance, "max_salary", 0))
        if max_salary and min_salary and max_salary < min_salary:
            raise serializers.ValidationError(
                {"max_salary": "Maximum salary cannot be lower than the minimum."}
            )
        return attrs


class EmployeeSerializer(serializers.ModelSerializer):
    user = serializers.PrimaryKeyRelatedField(read_only=True)
    email = serializers.EmailField(write_only=True, required=False)
    first_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    last_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    phone = serializers.CharField(write_only=True, required=False, allow_blank=True)
    role = serializers.CharField(write_only=True, required=False)
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)

    full_name = serializers.CharField(read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True, default="")
    designation_title = serializers.CharField(
        source="designation.title", read_only=True, default=""
    )
    manager_name = serializers.SerializerMethodField()
    user_email = serializers.CharField(source="user.email", read_only=True)
    user_phone = serializers.CharField(source="user.phone", read_only=True)
    user_role = serializers.CharField(source="user.role", read_only=True)
    is_active = serializers.BooleanField(source="user.is_active", read_only=True)

    class Meta:
        model = Employee
        fields = [
            "id",
            "employee_id",
            "user",
            "email",
            "user_email",
            "first_name",
            "last_name",
            "full_name",
            "phone",
            "user_phone",
            "role",
            "user_role",
            "password",
            "department",
            "department_name",
            "designation",
            "designation_title",
            "manager",
            "manager_name",
            "date_of_birth",
            "date_of_joining",
            "employment_type",
            "status",
            "base_salary",
            "bank_name",
            "bank_account",
            "ifsc",
            "pan",
            "work_location",
            "emergency_contact_name",
            "emergency_contact_phone",
            "notes",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["employee_id", "created_at", "updated_at"]

    def get_manager_name(self, obj):
        return obj.manager.user.full_name if obj.manager else None

    def validate(self, attrs):
        department = attrs.get("department", getattr(self.instance, "department", None))
        designation = attrs.get("designation", getattr(self.instance, "designation", None))
        if designation and department and designation.department_id != department.id:
            raise serializers.ValidationError(
                {"designation": "Designation does not belong to the selected department."}
            )
        return attrs

    def create(self, validated_data):
        user_fields = {
            "email": validated_data.pop("email", None),
            "first_name": validated_data.pop("first_name", ""),
            "last_name": validated_data.pop("last_name", ""),
            "phone": validated_data.pop("phone", ""),
        }
        role = validated_data.pop("role", User.Role.EMPLOYEE)
        password = validated_data.pop("password", "") or "Welcome@123"

        if not user_fields["email"]:
            raise serializers.ValidationError({"email": "Email is required."})
        if User.objects.filter(email=user_fields["email"].lower()).exists():
            raise serializers.ValidationError({"email": "A user with this email exists."})

        username = user_fields["email"].split("@")[0]
        base_username = username
        counter = 1
        while User.objects.filter(username=username).exists():
            counter += 1
            username = f"{base_username}{counter}"

        user = User(username=username, role=role, **user_fields)
        user.set_password(password)
        user.save()

        # The post_save signal already created a bare profile - reuse it.
        employee = getattr(user, "employee", None) or Employee(user=user)
        for attr, value in validated_data.items():
            setattr(employee, attr, value)
        employee.save()
        return employee

    def update(self, instance, validated_data):
        user = instance.user
        for field in ("email", "first_name", "last_name", "phone", "role"):
            if field in validated_data:
                setattr(user, field, validated_data.pop(field))
        password = validated_data.pop("password", "")
        if password:
            user.set_password(password)
        user.save()

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance


class EmployeeListSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    email = serializers.CharField(source="user.email", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True, default="")
    designation_title = serializers.CharField(
        source="designation.title", read_only=True, default=""
    )
    manager_name = serializers.SerializerMethodField()

    class Meta:
        model = Employee
        fields = [
            "id",
            "employee_id",
            "full_name",
            "email",
            "department",
            "department_name",
            "designation",
            "designation_title",
            "manager",
            "manager_name",
            "status",
            "employment_type",
            "date_of_joining",
            "base_salary",
        ]

    def get_manager_name(self, obj):
        return obj.manager.user.full_name if obj.manager else None
