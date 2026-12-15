from django.db import models
from django.utils import timezone

from core.tenant_context import TenantScopedModel


class Organization(models.Model):
    slug = models.SlugField(max_length = 60, unique = True)
    name = models.CharField(max_length = 120)
    business_unit = models.CharField(max_length = 120, blank = True)
    accent_color = models.CharField(max_length = 30, default = "indigo")
    webhook_url = models.URLField(max_length = 500, blank = True)
    webhook_secret = models.CharField(max_length = 64, blank = True)
    created_at = models.DateTimeField(auto_now_add = True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class TenantUsageQuota(TenantScopedModel):
    tenant = models.OneToOneField(
        Organization,
        on_delete = models.CASCADE,
        related_name = "usage_quota",
    )
    daily_request_limit = models.PositiveIntegerField(default = 1000)
    daily_token_limit = models.PositiveIntegerField(default = 200000)
    requests_used = models.PositiveIntegerField(default = 0)
    tokens_used = models.PositiveIntegerField(default = 0)
    window_date = models.DateField(default = timezone.localdate)
    updated_at = models.DateTimeField(auto_now = True)

    def __str__(self):
        return f"{self.tenant.slug} quota {self.requests_used}/{self.daily_request_limit}"


class IdempotencyRecord(TenantScopedModel):
    tenant = models.ForeignKey(
        Organization,
        on_delete = models.CASCADE,
        related_name = "idempotency_records",
    )
    key = models.CharField(max_length = 120)
    endpoint = models.CharField(max_length = 160)
    request_body_sha256 = models.CharField(max_length = 64)
    response_status = models.PositiveSmallIntegerField(default = 200)
    response_json = models.JSONField(default = dict, blank = True)
    created_at = models.DateTimeField(auto_now_add = True, db_index = True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields = ["tenant", "key", "endpoint"],
                name = "uniq_idempotency_tenant_key_endpoint",
            )
        ]

    def __str__(self):
        return f"{self.endpoint} {self.key[:12]}"
