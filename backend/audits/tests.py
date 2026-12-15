from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from audits.chain import verify_chain
from audits.utils import log_action
from tenancy.models import Organization

from .models import AuditLog

User = get_user_model()


class SemanticAuditTests(APITestCase):
    def setUp(self):
        self.tenant = Organization.objects.create(
            slug="snapdeal", name="Snapdeal", business_unit="Marketplace", accent_color="rose"
        )
        self.user = User.objects.create_user(
            username="audit_hr",
            email="audit_hr@snapdeal.demo",
            password="Pass@12345",
            role=User.Role.HR,
            tenant=self.tenant,
        )

    def test_login_writes_single_semantic_audit_row(self):
        response = self.client.post(
            reverse("login"),
            {"email": self.user.email, "password": "Pass@12345"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        rows = AuditLog.objects.filter(path__contains="/api/auth/login/")
        self.assertEqual(rows.count(), 1)
        row = rows.get()
        self.assertEqual(row.action, "AUTH_LOGIN")
        self.assertEqual(row.user, self.user)
        self.assertNotEqual(row.description, "POST /api/auth/login/")

    def test_refresh_writes_no_generic_audit_row(self):
        response = self.client.post(
            reverse("token-refresh"), {"refresh": "not-a-real-token"}, format="json"
        )
        self.assertGreaterEqual(response.status_code, 400)
        self.assertEqual(
            AuditLog.objects.filter(path__contains="/api/auth/refresh/").count(), 0
        )


class AuditHashChainTests(TestCase):
    def setUp(self):
        self.tenant = Organization.objects.create(slug="snapdeal", name="Snapdeal")
        self.user = User.objects.create_user(
            username="chain_hr",
            email="chain_hr@snapdeal.demo",
            password="Pass@12345",
            role=User.Role.HR,
            tenant=self.tenant,
        )

    def _write_entries(self):
        for index in range(3):
            log_action(
                None,
                action="POLICY_QUERY",
                model_name="AssistantTool",
                description=f"Policy query {index}",
                user=self.user,
                tenant=self.tenant,
                audit_status=AuditLog.Status.ALLOWED,
                tool_name="search_company_policy",
                metadata={"grounded": True, "citations": index + 1},
            )

    def test_chain_is_sequential_and_verifies(self):
        self._write_entries()
        entries = list(AuditLog.objects.filter(tenant=self.tenant).order_by("sequence_no"))
        self.assertEqual([entry.sequence_no for entry in entries], [1, 2, 3])
        self.assertEqual(entries[0].prev_hash, "")
        self.assertEqual(entries[1].prev_hash, entries[0].row_hash)
        self.assertEqual(entries[2].prev_hash, entries[1].row_hash)
        valid, _message = verify_chain(self.tenant)
        self.assertTrue(valid)

    def test_tampered_row_fails_verification(self):
        self._write_entries()
        AuditLog.objects.filter(tenant=self.tenant, sequence_no=2).update(
            description="tampered summary"
        )
        valid, message = verify_chain(self.tenant)
        self.assertFalse(valid)
        self.assertIn("row_hash mismatch", message)
        with self.assertRaises(SystemExit) as raised:
            call_command("verify_audit_chain")
        self.assertEqual(raised.exception.code, 1)

    def test_deleted_row_fails_verification(self):
        self._write_entries()
        AuditLog.objects.filter(tenant=self.tenant, sequence_no=2).delete()
        valid, message = verify_chain(self.tenant)
        self.assertFalse(valid)
        self.assertIn("sequence gap", message)
