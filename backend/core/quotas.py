from datetime import timedelta

from django.utils import timezone


def _seconds_until_midnight():
    now = timezone.now()
    tomorrow = (now + timedelta(days = 1)).replace(hour = 0, minute = 0, second = 0, microsecond = 0)
    return max(1, int((tomorrow - now).total_seconds()))


def quota_gate(tenant):
    from tenancy.models import TenantUsageQuota

    if tenant is None:
        return None
    today = timezone.localdate()
    quota, _created = TenantUsageQuota.unscoped.get_or_create(
        tenant = tenant,
        defaults = {
            "daily_request_limit": 1000,
            "daily_token_limit": 200000,
            "window_date": today,
        },
    )
    if quota.window_date != today:
        quota.requests_used = 0
        quota.tokens_used = 0
        quota.window_date = today
        quota.save(update_fields = ["requests_used", "tokens_used", "window_date"])
    if quota.requests_used >= quota.daily_request_limit:
        return _seconds_until_midnight()
    if quota.tokens_used >= quota.daily_token_limit:
        return _seconds_until_midnight()
    quota.requests_used += 1
    quota.save(update_fields = ["requests_used"])
    return None


def quota_add_tokens(tenant, tokens):
    from django.db.models import F

    from tenancy.models import TenantUsageQuota

    if tenant is None or tokens <= 0:
        return
    TenantUsageQuota.unscoped.filter(tenant = tenant).update(
        tokens_used = F("tokens_used") + tokens
    )

