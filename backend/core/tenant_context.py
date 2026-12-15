import contextvars

from django.db import models
from rest_framework.permissions import BasePermission


class TenantContextMissingError(RuntimeError):
    """Raised when tenant-scoped data is queried without an active tenant context."""


_active_tenant_id = contextvars.ContextVar("peopleos_active_tenant_id", default=None)


def get_active_tenant_id():
    return _active_tenant_id.get()


def set_active_tenant(tenant_id):
    return _active_tenant_id.set(tenant_id)


def reset_active_tenant(token):
    _active_tenant_id.reset(token)


def push_tenant_context(request, tenant_id):
    raw = getattr(request, "_request", request)
    token = set_active_tenant(tenant_id)
    tokens = getattr(raw, "_tenant_context_tokens", None)
    if tokens is None:
        tokens = []
        raw._tenant_context_tokens = tokens
    tokens.append(token)


def pop_tenant_context(request):
    raw = getattr(request, "_request", request)
    for token in reversed(getattr(raw, "_tenant_context_tokens", [])):
        reset_active_tenant(token)
    raw._tenant_context_tokens = []


class TenantContextPermission(BasePermission):
    """Binds the verified active tenant after DRF authentication runs."""

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            from tenancy.utils import get_tenant

            tenant = get_tenant(request = request, user = user)
            if tenant is not None:
                push_tenant_context(request, tenant.pk)
        return True


class TenantQuerySet(models.QuerySet):
    def unscoped(self):
        return self.model.unscoped.using(self.db).all()


class TenantManager(models.Manager.from_queryset(TenantQuerySet)):
    """Fail-closed manager: every query is filtered to the active tenant."""

    def get_queryset(self):
        queryset = super().get_queryset()
        tenant_id = get_active_tenant_id()
        if tenant_id is None:
            raise TenantContextMissingError(
                "No active tenant in context. Use Model.unscoped for migrations, "
                "management commands or cross-tenant tests."
            )
        return queryset.filter(tenant_id=tenant_id)


class TenantScopedModel(models.Model):
    objects = TenantManager()
    unscoped = models.Manager()

    class Meta:
        abstract = True
