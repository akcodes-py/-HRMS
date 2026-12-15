from django.test import TestCase

from core.tenant_context import (
    TenantContextMissingError,
    get_active_tenant_id,
    reset_active_tenant,
    set_active_tenant,
)
from tenancy.models import IdempotencyRecord, Organization


class TenantContextTests(TestCase):
    def setUp(self):
        self.tenant_a = Organization.objects.create(slug="snapdeal", name="Snapdeal")
        self.tenant_b = Organization.objects.create(slug="unicommerce", name="Unicommerce")
        IdempotencyRecord.unscoped.create(
            tenant=self.tenant_a,
            key="a",
            endpoint="/api/x/",
            request_body_sha256="a" * 64,
            response_status=200,
            response_json={},
        )
        IdempotencyRecord.unscoped.create(
            tenant=self.tenant_b,
            key="b",
            endpoint="/api/x/",
            request_body_sha256="b" * 64,
            response_status=200,
            response_json={},
        )

    def tearDown(self):
        self.assertIsNone(get_active_tenant_id())

    def test_missing_context_raises_fail_closed(self):
        with self.assertRaises(TenantContextMissingError):
            list(IdempotencyRecord.objects.all())

    def test_context_filters_to_active_tenant(self):
        token = set_active_tenant(self.tenant_a.pk)
        try:
            rows = list(IdempotencyRecord.objects.all())
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].tenant_id, self.tenant_a.pk)
            token_b = set_active_tenant(self.tenant_b.pk)
            try:
                self.assertEqual(IdempotencyRecord.objects.count(), 1)
                self.assertEqual(IdempotencyRecord.objects.get().key, "b")
            finally:
                reset_active_tenant(token_b)
        finally:
            reset_active_tenant(token)

    def test_unscoped_manager_sees_every_tenant(self):
        self.assertEqual(IdempotencyRecord.unscoped.count(), 2)
