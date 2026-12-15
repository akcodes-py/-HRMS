import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from attendence.models import Attendance

from .n8n import emit_event, sign, verify_signature

User = get_user_model()
SECRET = "test-n8n-secret"


class EmitEventTests(TestCase):
    @override_settings(N8N_WEBHOOK_URL="")
    def test_noop_when_url_unset(self):
        self.assertFalse(emit_event("leave.approved", {"x": 1}))

    @override_settings(N8N_WEBHOOK_URL="http://n8n.test/webhook/hrms-events", N8N_WEBHOOK_SECRET=SECRET)
    @patch("integrations.n8n._send", return_value=200)
    def test_posts_signed_payload(self, mock_send):
        self.assertTrue(emit_event("payroll.published", {"month": 1}))
        url, body, headers = mock_send.call_args.args
        self.assertEqual(url, "http://n8n.test/webhook/hrms-events")
        payload = json.loads(body)
        self.assertEqual(payload["event"], "payroll.published")
        self.assertEqual(payload["data"], {"month": 1})
        self.assertEqual(headers["X-HRMS-Event"], "payroll.published")
        self.assertTrue(verify_signature(body, headers["X-HRMS-Signature"], SECRET))

    @override_settings(N8N_WEBHOOK_URL="http://n8n.test/hook", N8N_WEBHOOK_SECRET="")
    @patch("integrations.n8n._send", side_effect=OSError("down"))
    def test_failure_is_swallowed(self, _mock_send):
        self.assertFalse(emit_event("leave.requested", {}))

    def test_sign_verify_roundtrip(self):
        body = b'{"a": 1}'
        signature = sign(body, SECRET)
        self.assertTrue(verify_signature(body, signature, SECRET))
        self.assertFalse(verify_signature(b'{"a": 2}', signature, SECRET))
        self.assertFalse(verify_signature(body, signature, "wrong-secret"))


@override_settings(N8N_WEBHOOK_SECRET=SECRET)
class N8nInboundWebhookTests(APITestCase):
    def setUp(self):
        self.url = reverse("n8n-webhook")
        self.worker = User.objects.create_user(
            username="worker", email="worker@example.com", password="Pass@12345", role=User.Role.EMPLOYEE
        )
        self.today = timezone.localdate()

    def _post(self, payload, secret=SECRET):
        return self.client.post(
            self.url, payload, format="json", HTTP_X_HRMS_WEBHOOK_SECRET=secret
        )

    def test_ping_with_secret_header(self):
        response = self._post({"action": "ping"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["ok"])

    def test_rejects_wrong_secret(self):
        response = self._post({"action": "ping"}, secret="nope")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_unknown_action_lists_allowed(self):
        response = self._post({"action": "explode"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ping", response.data["allowed_actions"])

    def test_missing_attendance_lists_unmarked_employees(self):
        response = self._post({"action": "missing_attendance", "date": str(self.today)})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["missing"][0]["email"], "worker@example.com")

        Attendance.objects.create(employee=self.worker.employee, date=self.today)
        response = self._post({"action": "missing_attendance", "date": str(self.today)})
        self.assertEqual(response.data["count"], 0)

    def test_bulk_mark_attendance(self):
        response = self._post(
            {"action": "bulk_mark_attendance", "date": str(self.today), "status": "ABSENT"}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["created"], 1)
        self.assertTrue(
            Attendance.objects.filter(employee=self.worker.employee, date=self.today, status="ABSENT").exists()
        )

    def test_bulk_mark_rejects_bad_status(self):
        response = self._post(
            {"action": "bulk_mark_attendance", "date": str(self.today), "status": "NOPE"}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_dashboard_summary(self):
        response = self._post({"action": "dashboard_summary"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["active_employees"], 1)


@override_settings(N8N_WEBHOOK_SECRET="")
class N8nDisabledTests(APITestCase):
    def test_disabled_without_secret(self):
        response = self.client.post(reverse("n8n-webhook"), {"action": "ping"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)


@override_settings(
    N8N_WEBHOOK_URL="http://n8n.test/hook1,http://n8n.test/hook2", N8N_WEBHOOK_SECRET=SECRET
)
class MultiWebhookEmitTests(TestCase):
    @patch("integrations.n8n._send", return_value=200)
    def test_emits_to_all_configured_urls(self, mock_send):
        self.assertTrue(emit_event("leave.approved", {"leave_id": 1}))
        self.assertEqual(mock_send.call_count, 2)

    @patch("integrations.n8n._send", side_effect=[OSError("down"), 200])
    def test_one_failure_still_delivers_to_others(self, _mock_send):
        self.assertTrue(emit_event("leave.approved", {}))


@override_settings(N8N_WEBHOOK_SECRET=SECRET)
class AgenticActionTests(APITestCase):
    def setUp(self):
        self.url = reverse("n8n-webhook")
        self.hr = User.objects.create_user(
            username="hr", email="hr@example.com", password="Pass@12345", role=User.Role.HR
        )
        self.worker = User.objects.create_user(
            username="worker", email="worker@example.com", password="Pass@12345", role=User.Role.EMPLOYEE
        )
        self.today = timezone.localdate()

    def _post(self, payload):
        return self.client.post(
            self.url, payload, format="json", HTTP_X_HRMS_WEBHOOK_SECRET=SECRET
        )

    def _make_leave(self, **extra):
        from attendence.models import LeaveRequest

        defaults = {
            "employee": self.worker.employee,
            "leave_type": "CASUAL",
            "start_date": self.today + timedelta(days=1),
            "end_date": self.today + timedelta(days=2),
            "reason": "Family trip",
        }
        defaults.update(extra)
        return LeaveRequest.objects.create(**defaults)

    def test_leave_context_and_decide_approve(self):
        leave = self._make_leave()
        response = self._post({"action": "leave_context", "leave_id": leave.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["leave"]["employee_id"], self.worker.employee.employee_id)
        self.assertEqual(response.data["balance"]["remaining"], 12)

        response = self._post(
            {"action": "decide_leave", "leave_id": leave.pk, "decision": "APPROVED", "comment": "Auto-approved by n8n"}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "APPROVED")
        self.assertTrue(
            Attendance.objects.filter(employee=self.worker.employee, status=Attendance.Status.LEAVE).exists()
        )

    def test_decide_leave_rejects_bad_decision(self):
        leave = self._make_leave()
        response = self._post({"action": "decide_leave", "leave_id": leave.pk, "decision": "MAYBE"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_pending_leaves_and_new_joiners(self):
        self._make_leave()
        response = self._post({"action": "pending_leaves"})
        self.assertEqual(response.data["count"], 1)
        response = self._post({"action": "new_joiners", "days": 7})
        self.assertEqual(response.data["count"], 2)  # hr + worker created today

    def test_job_details_and_update_application(self):
        from jobs.models import JobApplication, JobPosting

        job = JobPosting.objects.create(title="Backend Engineer", requirements="Django, DRF")
        application = JobApplication.objects.create(
            job=job, candidate_name="Test Candidate", email="cand@example.com"
        )
        response = self._post({"action": "job_details", "job_id": job.pk})
        self.assertEqual(response.data["title"], "Backend Engineer")

        response = self._post(
            {
                "action": "update_application",
                "application_id": application.pk,
                "stage": "SCREENING",
                "rating": 4,
                "notes": "AI screen: strong Django match",
            }
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        application.refresh_from_db()
        self.assertEqual(application.stage, "SCREENING")
        self.assertEqual(application.rating, 4)
        self.assertIn("AI screen", application.notes)

    def test_payroll_precheck(self):
        from payroll.models import PayrollRun, Payslip

        run = PayrollRun.objects.create(month=12, year=2026, status=PayrollRun.Status.PROCESSED)
        Payslip.objects.create(
            payroll_run=run, employee=self.worker.employee, net_pay=0, loss_of_pay_days=6
        )
        response = self._post({"action": "payroll_precheck", "payroll_run_id": run.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["run"]["payslips"], 1)
        self.assertIn(self.worker.employee.employee_id, response.data["anomalies"]["zero_net_payslips"])
        self.assertEqual(len(response.data["anomalies"]["high_loss_of_pay"]), 1)

    def test_employee_summary(self):
        Attendance.objects.create(employee=self.worker.employee, date=self.today, status="PRESENT", is_late=True)
        response = self._post(
            {"action": "employee_summary", "employee_id": self.worker.employee.employee_id}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["attendance_last_30d"]["PRESENT"], 1)
        self.assertEqual(response.data["late_count_30d"], 1)


class WorkflowTemplateTests(TestCase):
    def test_workflow_files_are_valid_json_with_webhook(self):
        workflows_dir = Path(settings.BASE_DIR).parent / "n8n" / "workflows"
        files = sorted(workflows_dir.glob("*.json"))
        self.assertTrue(files, "expected at least one n8n workflow template")
        for path in files:
            workflow = json.loads(path.read_text(encoding="utf-8"))
            self.assertIn("nodes", workflow, path.name)
            self.assertIn("connections", workflow, path.name)
            node_types = {node.get("type") for node in workflow["nodes"]}
            self.assertTrue(
                node_types & {"n8n-nodes-base.webhook", "n8n-nodes-base.scheduleTrigger"},
                f"{path.name} has no trigger node",
            )


class PlatformEmailTests(APITestCase):
    def setUp(self):
        from tenancy.models import Organization

        self.tenant_a = Organization.objects.create(
            slug="snapdeal", name="Snapdeal", business_unit="Marketplace", accent_color="rose"
        )
        self.tenant_b = Organization.objects.create(
            slug="unicommerce", name="Unicommerce", business_unit="B2B SaaS", accent_color="sky"
        )
        self.hr = User.objects.create_user(
            username="mailhr",
            email="mailhr@example.com",
            password="Pass@12345",
            role=User.Role.HR,
            tenant=self.tenant_a,
        )
        self.employee = User.objects.create_user(
            username="mailemp",
            email="mailemp@example.com",
            password="Pass@12345",
            role=User.Role.EMPLOYEE,
            tenant=self.tenant_a,
        )

    def test_send_platform_email_logs_console_status(self):
        from services.email_service import send_platform_email

        record = send_platform_email(
            self.tenant_a,
            "candidate@example.com",
            "Hello",
            "candidate.shortlisted",
            "<p>Hi</p>",
            "Hi",
        )
        self.assertIsNotNone(record)
        self.assertEqual(record.status, "CONSOLE")
        self.assertEqual(record.tenant, self.tenant_a)

    def test_smtp_failure_is_failsafe_and_logged(self):
        from services.email_service import send_platform_email

        with patch(
            "services.email_service.EmailMultiAlternatives.send",
            side_effect=RuntimeError("SMTP down"),
        ):
            record = send_platform_email(
                self.tenant_a,
                "candidate@example.com",
                "Hello",
                "interview.scheduled",
                "<p>Hi</p>",
                "Hi",
            )
        self.assertIsNotNone(record)
        self.assertEqual(record.status, "FAILED")
        self.assertIn("SMTP down", record.error_message)

    def test_email_logs_tenant_isolation(self):
        from .models import EmailLog

        EmailLog.objects.create(
            tenant=self.tenant_a,
            recipient_email="a@example.com",
            subject="A",
            event_type="auth.otp_requested",
            status=EmailLog.Status.CONSOLE,
        )
        EmailLog.objects.create(
            tenant=self.tenant_b,
            recipient_email="b@example.com",
            subject="B",
            event_type="auth.otp_requested",
            status=EmailLog.Status.SENT,
        )
        self.client.force_authenticate(self.hr)
        response = self.client.get(
            reverse("system-email-logs"), HTTP_X_TENANT_SLUG="snapdeal"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        recipients = {row["recipient_email"] for row in response.data}
        self.assertEqual(recipients, {"a@example.com"})

    def test_otp_flow_creates_email_log(self):
        from accounts.models import PasswordResetOTP
        from accounts.otp import hash_otp

        self.client.post(
            reverse("forgot-password-request-otp"),
            {"email": "mailemp@example.com"},
            format="json",
        )
        from .models import EmailLog

        entry = EmailLog.objects.filter(event_type="auth.otp_requested").first()
        self.assertIsNotNone(entry)
        self.assertEqual(entry.recipient_email, "mailemp@example.com")
        record = PasswordResetOTP.objects.filter(email="mailemp@example.com").first()
        record.otp_hash = hash_otp("654321")
        record.save()
        verify = self.client.post(
            reverse("forgot-password-verify-otp"),
            {"email": "mailemp@example.com", "otp": "654321"},
            format="json",
        )
        self.assertEqual(verify.status_code, status.HTTP_200_OK)
        reset = self.client.post(
            reverse("forgot-password-reset"),
            {
                "email": "mailemp@example.com",
                "reset_token": verify.data["reset_token"],
                "new_password": "BrandNew@12345",
            },
            format="json",
        )
        self.assertEqual(reset.status_code, status.HTTP_200_OK)
        confirmation = EmailLog.objects.filter(event_type="auth.password_reset").first()
        self.assertIsNotNone(confirmation)

    def test_test_email_endpoint(self):
        self.client.force_authenticate(self.hr)
        response = self.client.post(reverse("system-test-email"), {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        from .models import EmailLog

        self.assertTrue(EmailLog.objects.filter(event_type="system.test_email").exists())
