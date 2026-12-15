import threading
import uuid
import contextvars
import logging

from contextlib import contextmanager

from django.db import connection


_request_id = contextvars.ContextVar("peopleos_request_id", default=None)
_thread_locks = {}
_registry_lock = threading.Lock()


def get_request_id():
    return _request_id.get() or ""


class RequestIDMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = (request.headers.get("X-Request-ID") or "").strip()[:64]
        request_id = incoming or uuid.uuid4().hex
        request.request_id = request_id
        token = _request_id.set(request_id)
        try:
            response = self.get_response(request)
        finally:
            _request_id.reset(token)
        response["X-Request-ID"] = request_id
        return response


class TenantContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from core.tenant_context import (
            get_active_tenant_id,
            pop_tenant_context,
            push_tenant_context,
        )

        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            from tenancy.utils import get_tenant

            tenant = get_tenant(request = request, user = user)
            if tenant is not None:
                push_tenant_context(request, tenant.pk)
        try:
            response = self.get_response(request)
        finally:
            pop_tenant_context(request)
        return response


class RequestIDLogFilter(logging.Filter):
    def filter(self, record):
        record.request_id = get_request_id()
        return True


class CacheInvalidationMiddleware:
    """Bump the tenant cache generation after a successful write.

    Reads of aggregated tenant payloads embed the generation in their cache key,
    so every worker stops serving stale aggregates as soon as one write lands.
    Auth and health routes are skipped: they never change tenant data and would
    otherwise invalidate the dashboard on every token refresh.
    """

    WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
    SKIP_PREFIXES = ("/api/auth/", "/api/health/", "/admin/", "/static/", "/media/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.method not in self.WRITE_METHODS:
            return response
        if response.status_code >= 400:
            return response
        path = getattr(request, "path", "") or ""
        if path.startswith(self.SKIP_PREFIXES):
            return response
        from core.cache import bump_tenant_generation
        from core.tenant_context import get_active_tenant_id

        tenant_id = get_active_tenant_id()
        if tenant_id:
            bump_tenant_generation(tenant_id)
        return response


@contextmanager
def tenant_chain_lock(tenant_id):
    key = int(tenant_id or 0)
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [key])
        yield
        return
    if connection.vendor == "mysql":
        name = f"peopleos_chain_{key}"
        with connection.cursor() as cursor:
            cursor.execute("SELECT GET_LOCK(%s, 10)", [name])
        try:
            yield
        finally:
            with connection.cursor() as cursor:
                cursor.execute("SELECT RELEASE_LOCK(%s)", [name])
        return
    with _registry_lock:
        lock = _thread_locks.setdefault(key, threading.Lock())
    with lock:
        yield
