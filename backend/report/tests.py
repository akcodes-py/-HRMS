from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from audits.models import AuditLog
from employees.models import Employee
from tenancy.models import Organization

User = get_user_model()


class DashboardRbacTests(APITestCase):
    def setUp(self):
        self.tenant = Organization.objects.create(
            slug="snapdeal", name="Snapdeal", business_unit="Marketplace", accent_color="rose"
        )
        self.employee_user = User.objects.create_user(
            username="dash_emp",
            email="dash_emp@example.com",
            password="Pass@12345",
            role=User.Role.EMPLOYEE,
            tenant=self.tenant,
        )
        self.employee, _ = Employee.objects.get_or_create(user=self.employee_user)
        self.employee.tenant = self.tenant
        self.employee.base_salary = 90000
        self.employee.save()
        self.hr_user = User.objects.create_user(
            username="dash_hr",
            email="dash_hr@example.com",
            password="Pass@12345",
            role=User.Role.HR,
            tenant=self.tenant,
        )

    def test_employee_dashboard_hides_company_payroll(self):
        self.client.force_authenticate(self.employee_user)
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["scope"], "employee")
        self.assertEqual(float(response.data["company"]["monthly_payroll_cost"]), 0)
        self.assertIsNone(response.data["payroll"]["last_run"])
        self.assertEqual(response.data["pending_actions"]["leave_requests"], 0)
        self.assertIn("leave_balance", response.data["me"])

    def test_hr_dashboard_shows_payroll(self):
        self.client.force_authenticate(self.hr_user)
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["scope"], "company")
        self.assertGreater(float(response.data["company"]["monthly_payroll_cost"]), 0)

    def test_employee_forbidden_on_analytics(self):
        self.client.force_authenticate(self.employee_user)
        response = self.client.get(
            reverse("analytics-overview"), HTTP_X_TENANT_SLUG="snapdeal"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def _audit(self, tool_name, status, grounded = None, citations = 0, action = None):
        metadata = {}
        if grounded is not None:
            metadata = {"grounded": grounded, "citations": citations}
        if action is None:
            action = "POLICY_QUERY" if tool_name == "search_company_policy" else "AI_TOOL_CALL"
        return AuditLog.objects.create(
            tenant=self.tenant,
            user=self.hr_user,
            role="HR",
            tool_name=tool_name,
            status=status,
            action=action,
            description=f"{tool_name} {status}",
            metadata=metadata,
        )

    def test_grounded_rate_ignores_non_rag_entries(self):
        for citations in (2, 4):
            self._audit("search_company_policy", AuditLog.Status.ALLOWED, True, citations)
        self._audit("screen_input", AuditLog.Status.INJECTION_BLOCKED)
        self._audit("get_payroll_summary", AuditLog.Status.BLOCKED)
        self._audit("draft_leave_request", AuditLog.Status.ACTION_EXECUTED)
        self._audit("get_employee_details", AuditLog.Status.ALLOWED)
        self.client.force_authenticate(self.hr_user)
        response = self.client.get(
            reverse("analytics-overview"), HTTP_X_TENANT_SLUG="snapdeal"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["governance"]["grounded_rate"], 100)
        self.assertEqual(response.data["governance"]["total_policy_queries"], 2)

    def test_grounded_rate_counts_ungrounded_policy_queries(self):
        self._audit("search_company_policy", AuditLog.Status.ALLOWED, True, 3)
        self._audit("search_company_policy", AuditLog.Status.ALLOWED, False, 0)
        self.client.force_authenticate(self.hr_user)
        response = self.client.get(
            reverse("analytics-overview"), HTTP_X_TENANT_SLUG="snapdeal"
        )
        self.assertEqual(response.data["governance"]["grounded_rate"], 50)
        self.assertEqual(response.data["governance"]["grounded_policy_queries"], 1)

    def test_grounded_rate_zero_without_policy_queries(self):
        self._audit("get_employee_details", AuditLog.Status.ALLOWED)
        self.client.force_authenticate(self.hr_user)
        response = self.client.get(
            reverse("analytics-overview"), HTTP_X_TENANT_SLUG="snapdeal"
        )
        self.assertEqual(response.data["governance"]["grounded_rate"], 0)
        self.assertEqual(response.data["governance"]["total_policy_queries"], 0)

    def test_analytics_governance_nonzero_after_events(self):
        AuditLog.objects.create(
            tenant=self.tenant,
            user=self.hr_user,
            role="HR",
            tool_name="search_company_policy",
            status=AuditLog.Status.ALLOWED,
            action="POLICY_QUERY",
            description="Policy search allowed",
            metadata={"grounded": True, "citations": 2},
        )
        AuditLog.objects.create(
            tenant=self.tenant,
            user=self.hr_user,
            role="HR",
            tool_name="get_payroll_summary",
            status=AuditLog.Status.BLOCKED,
            action="AI_TOOL_CALL",
            description="Payroll blocked",
        )
        AuditLog.objects.create(
            tenant=self.tenant,
            user=self.hr_user,
            role="HR",
            tool_name="INTEGRITY_FLAG",
            status=AuditLog.Status.BLOCKED,
            action="OTHER",
            description="Integrity flag: tab_switch",
        )
        self.client.force_authenticate(self.hr_user)
        response = self.client.get(
            reverse("analytics-overview"), HTTP_X_TENANT_SLUG="snapdeal"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreater(response.data["governance"]["grounded_rate"], 0)
        self.assertGreaterEqual(response.data["governance"]["rbac_blocks"], 1)
        self.assertGreaterEqual(response.data["governance"]["integrity_flags"], 1)
