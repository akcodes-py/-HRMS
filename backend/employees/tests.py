from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from employees.models import Department, Designation, Employee

User = get_user_model()


def make_user(email, role, **extra):
    return User.objects.create_user(
        username=email.split("@")[0],
        email=email,
        password="Pass@12345",
        role=role,
        **extra,
    )


class EmployeeSignalTests(APITestCase):
    def test_non_admin_gets_employee_profile(self):
        user = make_user("worker@example.com", User.Role.EMPLOYEE)
        self.assertTrue(Employee.objects.filter(user=user).exists())
        self.assertTrue(user.employee.employee_id.startswith("EMP"))

    def test_admin_does_not_get_employee_profile(self):
        user = make_user("boss@example.com", User.Role.ADMIN)
        self.assertFalse(Employee.objects.filter(user=user).exists())


class EmployeeApiTests(APITestCase):
    def setUp(self):
        self.hr = make_user("hr@example.com", User.Role.HR)
        self.worker = make_user("worker@example.com", User.Role.EMPLOYEE)
        self.client.force_authenticate(self.hr)

    def test_hr_can_create_employee_with_login(self):
        response = self.client.post(
            reverse("employee-list"),
            {
                "email": "newhire@example.com",
                "first_name": "New",
                "last_name": "Hire",
                "phone": "9876543210",
                "role": "EMPLOYEE",
                "employment_type": "FULL_TIME",
                "status": "ACTIVE",
                "base_salary": "50000.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(User.objects.filter(email="newhire@example.com").exists())
        employee = Employee.objects.get(user__email="newhire@example.com")
        self.assertEqual(employee.base_salary, Decimal("50000.00"))

    def test_employee_cannot_create_employee(self):
        self.client.force_authenticate(self.worker)
        response = self.client.post(
            reverse("employee-list"),
            {"email": "x@example.com", "first_name": "X"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_can_read_directory(self):
        self.client.force_authenticate(self.worker)
        response = self.client.get(reverse("employee-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(response.data["count"], 2)

    def test_me_action_returns_profile(self):
        self.client.force_authenticate(self.worker)
        response = self.client.get(reverse("employee-me"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user_email"], "worker@example.com")

    def test_employee_stats(self):
        response = self.client.get(reverse("employee-stats"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("total", response.data)
        self.assertIn("by_department", response.data)


class DepartmentTests(APITestCase):
    def setUp(self):
        self.hr = make_user("hr@example.com", User.Role.HR)
        self.client.force_authenticate(self.hr)

    def test_department_and_designation_crud(self):
        response = self.client.post(
            reverse("department-list"),
            {"name": "Engineering", "code": "ENG", "description": "Build things"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        department_id = response.data["id"]

        response = self.client.post(
            reverse("designation-list"),
            {
                "title": "Backend Engineer",
                "department": department_id,
                "level": "Mid",
                "min_salary": "60000",
                "max_salary": "90000",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Department.objects.count(), 1)
        self.assertEqual(Designation.objects.count(), 1)

    def test_salary_range_validation(self):
        department = Department.objects.create(name="Eng", code="ENG")
        response = self.client.post(
            reverse("designation-list"),
            {
                "title": "Bad Range",
                "department": department.id,
                "min_salary": "90000",
                "max_salary": "50000",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
