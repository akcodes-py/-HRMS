import json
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
