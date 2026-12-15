from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from policies.models import PolicyDocument
from policies.services import embed, grounded_policy_answer, hybrid_search
from tenancy.models import Organization


def make_policy(tenant, title, text, allowed_roles=None):
    document = PolicyDocument.objects.create(
        tenant=tenant, title=title, filename=f"{title}.md", allowed_roles=allowed_roles or []
    )
    document.chunks.create(
        tenant=tenant,
        section="Sec 2.1",
        content=text,
        embedding=embed(text),
        allowed_roles=allowed_roles or [],
    )
    return document


class HybridRagIsolationTests(TestCase):
    def setUp(self):
        self.tenant_a = Organization.objects.create(
            slug="snapdeal", name="Snapdeal", business_unit="Marketplace", accent_color="rose"
        )
        self.tenant_b = Organization.objects.create(
            slug="unicommerce", name="Unicommerce", business_unit="B2B SaaS", accent_color="sky"
        )
        make_policy(
            self.tenant_a,
            "Snapdeal WFH Policy",
            "Snapdeal WFH Sec 2.1: work from home 2 days per week for marketplace teams.",
        )
        make_policy(
            self.tenant_b,
            "Unicommerce WFH Policy",
            "Unicommerce WFH Sec 2.1: hybrid model minimum 3 days in office per week.",
        )
        make_policy(
            self.tenant_a,
            "Compensation Bands",
            "Salary bands confidential HR only compensation figures.",
            allowed_roles=["HR", "ADMIN"],
        )

    def test_cross_tenant_isolation(self):
        results, _score, _dense, _keyword = hybrid_search("WFH policy Sec 2.1", self.tenant_a, "EMPLOYEE")
        documents = {result["document"] for result in results}
        self.assertIn("Snapdeal WFH Policy", documents)
        self.assertNotIn("Unicommerce WFH Policy", documents)

    def test_role_prefilter_blocks_hr_only_chunks(self):
        results, _score, _dense, _keyword = hybrid_search("salary compensation bands", self.tenant_a, "EMPLOYEE")
        documents = {result["document"] for result in results}
        self.assertNotIn("Compensation Bands", documents)

    def test_grounding_gate_returns_not_covered(self):
        result = grounded_policy_answer(
            "quantum entanglement cafeteria menu rocket", self.tenant_a, "EMPLOYEE"
        )
        self.assertFalse(result["grounded"])
        self.assertEqual(result["citations"], [])
        self.assertIn("Not covered", result["answer"])


class PolicyUploadValidationTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        self.tenant = Organization.objects.create(slug="snapdeal", name="Snapdeal")
        self.hr = get_user_model().objects.create_user(
            username="upload_hr",
            email="upload_hr@snapdeal.demo",
            password="Pass@12345",
            role="HR",
            tenant=self.tenant,
        )
        self.client.force_authenticate(self.hr)

    def _upload(self, name, raw, content_type="application/octet-stream"):
        from django.core.files.uploadedfile import SimpleUploadedFile

        upload = SimpleUploadedFile(name, raw, content_type=content_type)
        return self.client.post(
            reverse("policy-upload"), {"title": "Test policy", "file": upload}, format="multipart"
        )

    def test_text_file_renamed_to_pdf_is_rejected(self):
        response = self._upload("policy.pdf", b"this is plain text", "application/pdf")
        self.assertEqual(response.status_code, 400)
        self.assertIn("magic bytes", response.data["detail"].lower())

    def test_null_bytes_in_markdown_rejected(self):
        response = self._upload("policy.md", b"# Policy\nEmployees\x00 get leave.")
        self.assertEqual(response.status_code, 400)

    def test_oversized_upload_rejected(self):
        response = self._upload("policy.md", b"a" * (5 * 1024 * 1024 + 1))
        self.assertEqual(response.status_code, 400)
        self.assertIn("5 MB", response.data["detail"])

    def test_valid_markdown_is_indexed(self):
        response = self._upload(
            "policy.md",
            b"# Sec 1.1 Leave\nEmployees get 12 casual leave days per year.",
            "text/markdown",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertGreaterEqual(response.data["chunks_created"], 1)
