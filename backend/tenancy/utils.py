from .models import Organization


def get_tenant(request = None, user = None):
    actor = user
    if actor is None and request is not None:
        actor = getattr(request, "user", None)
    locked = None
    if actor is not None and getattr(actor, "is_authenticated", False):
        locked = getattr(actor, "tenant", None)
    tenant = None
    if locked is not None and getattr(actor, "role", "") == "EMPLOYEE":
        tenant = locked
    else:
        slug = ""
        if request is not None:
            slug = (request.headers.get("X-Tenant-Slug") or "").strip().lower()
        if slug:
            tenant = Organization.objects.filter(slug = slug).first()
        if tenant is None and locked is not None:
            tenant = locked
    if tenant is None and request is None:
        tenant = Organization.objects.order_by("id").first()
    if tenant is not None and request is not None:
        from core.tenant_context import push_tenant_context

        push_tenant_context(request, tenant.pk)
    return tenant


def tenant_filter(request = None, user = None):
    tenant = get_tenant(request = request, user = user)
    if tenant is None:
        return {}
    return {"tenant": tenant}
