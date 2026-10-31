import calendar
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from attendence.models import Attendance
from employees.models import Department, Employee

from .models import PayrollRun, Payslip, SalaryStructure
from .services import (
    attendance_for,
    components_for,
    generate_payroll_run,
    working_days_in_month,
)

User = get_user_model()


def make_user(email, role=User.Role.EMPLOYEE, **extra):
    return User.objects.create_user(
        username=email.split("@")[0],
        email=email,
        password="Pass@12345",
        role=role,
        **extra,
    )


class PayrollCalculationTests(APITestCase):
    def setUp(self):
        self.worker = make_user("worker@example.com")
        self.employee = self.worker.employee
        self.employee.base_salary = Decimal("100000.00")
        self.employee.save(update_fields=["base_salary"])

    def test_working_days_skips_weekends(self):
        self.assertEqual(working_days_in_month(2024, 2), 21)

    def test_working_days_is_never_zero(self):
        self.assertGreaterEqual(working_days_in_month(2024, 1), 1)

    def test_components_fall_back_to_base_salary_split(self):
        parts = components_for(self.employee)
        self.assertEqual(parts["basic"], Decimal("50000.00"))
        self.assertEqual(parts["hra"], Decimal("20000.00"))
        self.assertEqual(parts["allowances"], Decimal("30000.00"))

    def test_components_prefer_salary_structure(self):
        structure = SalaryStructure.objects.create(
            employee=self.employee,
            basic=Decimal("40000"),
            hra=Decimal("16000"),
            conveyance=Decimal("5000"),
            medical=Decimal("2000"),
            special_allowance=Decimal("7000"),
            tax_percent=Decimal("5"),
        )
        self.assertEqual(structure.monthly_gross, Decimal("70000"))
        self.assertEqual(structure.annual_ctc, Decimal("840000"))
        parts = components_for(self.employee)
        self.assertEqual(parts["basic"], Decimal("40000"))
        self.assertEqual(parts["allowances"], Decimal("14000"))
        self.assertEqual(parts["tax_percent"], Decimal("5"))

    def test_attendance_for_counts_half_days_and_overtime(self):
        Attendance.objects.create(
            employee=self.employee,
            date=date(2026, 1, 5),
            status=Attendance.Status.PRESENT,
            overtime_hours=Decimal("2.5"),
        )
        Attendance.objects.create(
            employee=self.employee,
            date=date(2026, 1, 6),
            status=Attendance.Status.HALF_DAY,
        )
        Attendance.objects.create(
            employee=self.employee,
            date=date(2026, 1, 7),
            status=Attendance.Status.ABSENT,
        )
        present, overtime = attendance_for(self.employee, 2026, 1)
        self.assertEqual(present, Decimal("1.5"))
        self.assertEqual(overtime, Decimal("2.5"))

    def test_generate_creates_payslip_with_expected_amounts(self):
        days = calendar.monthrange(2026, 1)[1]
        for day in range(1, days + 1):
            Attendance.objects.create(
                employee=self.employee,
                date=date(2026, 1, day),
                status=Attendance.Status.PRESENT,
            )
        run = PayrollRun.objects.create(month=1, year=2026)
        generate_payroll_run(run)
        run.refresh_from_db()

        self.assertEqual(run.status, PayrollRun.Status.PROCESSED)
        self.assertIsNotNone(run.processed_at)
        payslip = Payslip.objects.get(payroll_run=run, employee=self.employee)
        self.assertEqual(payslip.days_present, Decimal("22.0"))
        self.assertEqual(payslip.loss_of_pay_days, Decimal("0.0"))
        self.assertEqual(payslip.gross, Decimal("100000.00"))
        self.assertEqual(payslip.provident_fund, Decimal("6000.00"))
        self.assertEqual(payslip.tax, Decimal("10000.00"))
        self.assertEqual(payslip.total_deductions, Decimal("16200.00"))
        self.assertEqual(payslip.net_pay, Decimal("83800.00"))
        self.assertEqual(run.total_net, Decimal("83800.00"))

    def test_full_month_absence_never_yields_negative_net(self):
        run = PayrollRun.objects.create(month=2, year=2026)
        generate_payroll_run(run)
        payslip = Payslip.objects.get(payroll_run=run, employee=self.employee)
        self.assertEqual(payslip.net_pay, Decimal("0.00"))
        self.assertEqual(payslip.loss_of_pay_days, Decimal("20.0"))

    def test_processed_run_cannot_be_regenerated(self):
        run = PayrollRun.objects.create(month=3, year=2026)
        generate_payroll_run(run)
        with self.assertRaises(Exception):
            generate_payroll_run(run)


class PayrollApiTests(APITestCase):
    def setUp(self):
        self.hr = make_user("hr@example.com", User.Role.HR)
        self.worker = make_user("worker@example.com")
        self.worker.employee.base_salary = Decimal("80000.00")
        self.worker.employee.save(update_fields=["base_salary"])
        self.client.force_authenticate(self.hr)

    def test_employee_cannot_create_payroll_run(self):
        self.client.force_authenticate(self.worker)
        response = self.client.post(
            reverse("payroll-run-list"), {"month": 4, "year": 2026}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_cannot_read_payroll_runs(self):
        self.client.force_authenticate(self.worker)
        response = self.client.get(reverse("payroll-run-list"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_generate_and_publish_flow(self):
        response = self.client.post(
            reverse("payroll-run-list"), {"month": 4, "year": 2026}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        run_id = response.data["id"]

        response = self.client.post(reverse("payroll-run-generate", args=[run_id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["status"], PayrollRun.Status.PROCESSED)
        self.assertTrue(
            Payslip.objects.filter(
                payroll_run_id=run_id, employee=self.worker.employee
            ).exists()
        )

        response = self.client.get(reverse("payroll-run-payslips", args=[run_id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        codes = {row["employee_code"] for row in response.data}
        self.assertIn(self.worker.employee.employee_id, codes)

        response = self.client.post(reverse("payroll-run-publish", args=[run_id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["status"], PayrollRun.Status.PUBLISHED)
        self.assertEqual(
            Payslip.objects.filter(
                payroll_run_id=run_id,
                employee=self.worker.employee,
                status=Payslip.Status.PAID,
            ).count(),
            1,
        )

    def test_publish_before_generate_is_rejected(self):
        run = PayrollRun.objects.create(month=5, year=2026)
        response = self.client.post(reverse("payroll-run-publish", args=[run.pk]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_only_draft_runs_can_be_deleted(self):
        run = PayrollRun.objects.create(month=6, year=2026)
        response = self.client.delete(reverse("payroll-run-detail", args=[run.pk]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        run = PayrollRun.objects.create(month=7, year=2026)
        generate_payroll_run(run)
        response = self.client.delete(reverse("payroll-run-detail", args=[run.pk]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_duplicate_period_is_rejected(self):
        PayrollRun.objects.create(month=8, year=2026)
        response = self.client.post(
            reverse("payroll-run-list"), {"month": 8, "year": 2026}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_employee_only_sees_own_payslips(self):
        run = PayrollRun.objects.create(month=9, year=2026)
        generate_payroll_run(run)
        other = make_user("other@example.com")

        self.client.force_authenticate(self.worker)
        response = self.client.get(reverse("payslip-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["employee_code"], self.worker.employee.employee_id
        )

        self.client.force_authenticate(other)
        response = self.client.get(reverse("payslip-list"))
        self.assertEqual(response.data["count"], 0)

    def test_mine_endpoint(self):
        run = PayrollRun.objects.create(month=10, year=2026)
        generate_payroll_run(run)
        self.client.force_authenticate(self.worker)
        response = self.client.get(reverse("payslip-mine"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_mark_paid(self):
        run = PayrollRun.objects.create(month=11, year=2026)
        generate_payroll_run(run)
        payslip = Payslip.objects.get(payroll_run=run, employee=self.worker.employee)
        response = self.client.post(reverse("payslip-mark-paid", args=[payslip.pk]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payslip.refresh_from_db()
        self.assertEqual(payslip.status, Payslip.Status.PAID)

    def test_bulk_create_default_structures(self):
        response = self.client.post(reverse("salary-structure-bulk-create-default"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(response.data["created"], 1)
        structure = SalaryStructure.objects.get(employee=self.worker.employee)
        self.assertEqual(structure.monthly_gross, Decimal("80000.00"))

    def test_salary_structure_is_hr_only(self):
        self.client.force_authenticate(self.worker)
        response = self.client.get(reverse("salary-structure-list"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class ReportTests(APITestCase):
    def setUp(self):
        self.hr = make_user("hr@example.com", User.Role.HR)
        self.worker = make_user("worker@example.com")
        self.worker.employee.base_salary = Decimal("60000.00")
        self.worker.employee.save(update_fields=["base_salary"])
        Attendance.objects.create(
            employee=self.worker.employee,
            date=date.today(),
            status=Attendance.Status.PRESENT,
        )

    def test_dashboard_requires_auth(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_dashboard_shape(self):
        self.client.force_authenticate(self.hr)
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        for key in ("company", "today", "pending_actions", "payroll", "charts", "me"):
            self.assertIn(key, response.data)
        self.assertEqual(response.data["company"]["headcount"], 2)
        self.assertEqual(response.data["today"]["present"], 1)

    def test_dashboard_works_for_employee(self):
        self.client.force_authenticate(self.worker)
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["me"]["employee_id"], self.worker.employee.employee_id)

    def test_attendance_trend(self):
        self.client.force_authenticate(self.hr)
        response = self.client.get(reverse("attendance-trend"), {"days": 7})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["days"], 7)
        self.assertEqual(len(response.data["results"]), 1)

    def test_headcount(self):
        self.client.force_authenticate(self.hr)
        response = self.client.get(reverse("headcount"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total"], 2)
        self.assertEqual(len(response.data["monthly"]), 12)

    def test_payroll_trend(self):
        self.client.force_authenticate(self.hr)
        response = self.client.get(reverse("payroll-trend"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["runs"], [])

    def test_department_cost(self):
        department = Department.objects.create(name="Engineering", code="ENG")
        self.worker.employee.department = department
        self.worker.employee.save(update_fields=["department"])
        self.client.force_authenticate(self.hr)
        response = self.client.get(reverse("department-cost"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["results"][0]["headcount"], 1)
        self.assertEqual(response.data["results"][0]["monthly_cost"], Decimal("60000.00"))
