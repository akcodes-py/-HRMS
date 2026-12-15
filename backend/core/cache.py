"""Fail-open cache helpers.

A cache must never be able to break a request: every operation swallows
backend errors (a remote Redis that is slow, unreachable or misconfigured) and
falls back to building the value from the database. Read helpers are also
bounded by the socket timeouts configured in ``CACHES["default"]["OPTIONS"]``.
"""

import logging
import time

from django.core.cache import cache

from core.tenant_context import get_active_tenant_id

logger = logging.getLogger(__name__)

KEY_VERSION = "v1"
GENERATION_TTL_SECONDS = 1.0

_generation_memo = {}


def cache_key(*parts):
    return ":".join([KEY_VERSION, *[str(part) for part in parts]])


def safe_get(key, default = None):
    try:
        return cache.get(key, default)
    except Exception as exc:
        logger.warning("cache read failed key=%s error=%s", key, exc)
        return default


def safe_set(key, value, timeout):
    try:
        cache.set(key, value, timeout)
        return True
    except Exception as exc:
        logger.warning("cache write failed key=%s error=%s", key, exc)
        return False


def safe_delete(key):
    try:
        cache.delete(key)
        return True
    except Exception as exc:
        logger.warning("cache delete failed key=%s error=%s", key, exc)
        return False


def generation_key(tenant_id):
    return cache_key("generation", tenant_id or 0)


def tenant_generation(tenant_id):
    """Tenant cache generation, memoised in-process for one second.

    The memo keeps the steady-state cost of an invalidation-aware cache hit to a
    single cache round trip while still letting a write in another gunicorn
    worker invalidate this worker within a second.
    """

    key = generation_key(tenant_id)
    now = time.monotonic()
    memo = _generation_memo.get(key)
    if memo is not None and memo[1] > now:
        return memo[0]
    try:
        value = cache.get(key, 0)
    except Exception as exc:
        logger.warning("cache generation read failed key=%s error=%s", key, exc)
        value = 0
    value = int(value or 0)
    _generation_memo[key] = (value, now + GENERATION_TTL_SECONDS)
    return value


def bump_tenant_generation(tenant_id):
    """Invalidate every generation-scoped cache entry for one tenant."""

    key = generation_key(tenant_id)
    try:
        try:
            value = cache.incr(key)
        except ValueError:
            cache.set(key, 1, None)
            value = 1
        if not value:
            cache.set(key, 1, None)
            value = 1
    except Exception as exc:
        logger.warning("cache invalidation failed key=%s error=%s", key, exc)
        _generation_memo.pop(key, None)
        return
    _generation_memo[key] = (int(value), time.monotonic() + GENERATION_TTL_SECONDS)


def scoped_key(scope, request, tenant_id = None):
    """Key that isolates tenants, roles and users.

    Tenant isolation is part of the key, not just the value, so a stale entry
    can never leak across organisations.
    """

    if tenant_id is None:
        tenant_id = get_active_tenant_id()
    user = getattr(request, "user", None)
    user_id = getattr(user, "pk", None) or 0
    role = getattr(user, "role", "") or ""
    return cache_key(scope, tenant_id or 0, tenant_generation(tenant_id), role, user_id)


def cached_payload(scope, request, timeout, builder, tenant_wide = False):
    """Return a cached payload for the current tenant/user, or build and store it.

    ``tenant_wide`` entries are shared by every user in the tenant (the caller is
    responsible for only using it when the payload does not depend on the user).
    """

    tenant_id = get_active_tenant_id()
    if tenant_wide:
        key = cache_key(scope, tenant_id or 0, tenant_generation(tenant_id))
    else:
        key = scoped_key(scope, request, tenant_id)
    hit = safe_get(key)
    if hit is not None:
        return hit
    payload = builder()
    safe_set(key, payload, timeout)
    return payload
