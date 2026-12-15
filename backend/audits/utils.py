import logging

from django.db import transaction

from core.middleware import get_request_id, tenant_chain_lock

from .chain import compute_row_hash
from .models import AuditLog

logger = logging.getLogger(__name__)


def get_client_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def mark_audit_logged(request):
    if request is None:
        return
    request._audit_logged = True
    underlying = getattr(request, "_request", None)
    if underlying is not None:
        underlying._audit_logged = True


def _create_chained_entry(values):
    tenant = values.get("tenant")
    tenant_id = getattr(tenant, "pk", None)
    with transaction.atomic():
        with tenant_chain_lock(tenant_id):
            previous = (
                AuditLog.objects.select_for_update()
                .filter(tenant = tenant)
                .order_by("-sequence_no")
                .first()
            )
            sequence_no = (previous.sequence_no or 0) + 1 if previous else 1
            entry = AuditLog.objects.create(
                **values,
                sequence_no = sequence_no,
                prev_hash = previous.row_hash if previous else "",
            )
            entry.row_hash = compute_row_hash(entry)
            entry.save(update_fields = ["row_hash"])
            return entry


def log_action(
    request,
    action,
    model_name="",
    object_id=None,
    description="",
    metadata=None,
    user=None,
    status_code=None,
    tenant=None,
    audit_status="ALLOWED",
    tool_name="",
    reason="",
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
            mark_audit_logged(request)

        resolved_tenant = tenant or getattr(actor, "tenant", None)
        return _create_chained_entry(
            {
                "tenant": resolved_tenant,
                "user": actor if getattr(actor, "pk", None) else None,
                "role": getattr(actor, "role", "") or "",
                "tool_name": tool_name or (metadata or {}).get("tool", ""),
                "status": audit_status,
                "reason": reason or (metadata or {}).get("error", "")[:300],
                "action": action,
                "model_name": model_name or "",
                "object_id": str(object_id) if object_id is not None else "",
                "description": description,
                "path": getattr(request, "path", "")[:255] if request else "",
                "method": getattr(request, "method", "")[:10] if request else "",
                "status_code": status_code,
                "ip_address": get_client_ip(request),
                "user_agent": (
                    request.META.get("HTTP_USER_AGENT", "")[:300] if request else ""
                ),
                "metadata": metadata or {},
                "request_id": get_request_id(),
            }
        )
    except Exception:  # pragma: no cover - defensive
        logger.exception("Failed to write audit log")
        return None


def record_audit_event(
    tenant,
    actor,
    action,
    status,
    summary,
    request_id="",
    tool_name="",
    metadata=None,
    model_name="",
    object_id=None,
    request=None,
):
    """Central semantic audit writer used by AI, booking and policy flows."""
    return log_action(
        request,
        action = action,
        model_name = model_name,
        object_id = object_id,
        description = summary,
        metadata = metadata,
        user = actor,
        tenant = tenant,
        audit_status = status,
        tool_name = tool_name,
        reason = summary[:300],
    )
