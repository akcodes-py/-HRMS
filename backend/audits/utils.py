import logging

from .models import AuditLog

logger = logging.getLogger(__name__)


def get_client_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_action(
    request,
    action,
    model_name="",
    object_id=None,
    description="",
    metadata=None,
    user=None,
    status_code=None,
):
    """Persist an audit entry.

    Never raises: auditing must not break the request pipeline.
    """
    try:
        actor = user
        if actor is None and request is not None:
            candidate = getattr(request, "user", None)
            if candidate is not None and getattr(candidate, "is_authenticated", False):
                actor = candidate

        if request is not None:
            request._audit_logged = True

        return AuditLog.objects.create(
            user=actor if getattr(actor, "pk", None) else None,
            action=action,
            model_name=model_name or "",
            object_id=str(object_id) if object_id is not None else "",
            description=description,
            path=getattr(request, "path", "")[:255] if request else "",
            method=getattr(request, "method", "")[:10] if request else "",
            status_code=status_code,
            ip_address=get_client_ip(request),
            user_agent=(request.META.get("HTTP_USER_AGENT", "")[:300] if request else ""),
            metadata=metadata or {},
        )
    except Exception:  # pragma: no cover - defensive
        logger.exception("Failed to write audit log")
        return None
