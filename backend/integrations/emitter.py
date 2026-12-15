import hashlib
import hmac
import http.client
import json
import logging

from datetime import timedelta
from urllib.parse import urlparse

from django.conf import settings
from django.utils import timezone

from core.middleware import get_request_id

from .models import WebhookEvent

logger = logging.getLogger(__name__)


def signature_for(secret, body):
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def post_json(url, body, headers, timeout):
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Webhook URL must be http or https.")
    connection_class = (
        http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
    )
    connection = connection_class(parsed.hostname, parsed.port, timeout = timeout)
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"
    try:
        connection.request("POST", path, body = body, headers = headers)
        response = connection.getresponse()
        return response.status
    finally:
        connection.close()


def emit_webhook_event(event_type, payload, tenant = None):
    try:
        target_url = ""
        if tenant is not None and getattr(tenant, "webhook_url", ""):
            target_url = tenant.webhook_url
        if not target_url:
            target_url = (getattr(settings, "N8N_WEBHOOK_URL", "") or "").split(",")[0].strip()
        request_id = get_request_id()
        body_data = {
            "event": event_type,
            "timestamp": timezone.now().isoformat(),
            "tenant": getattr(tenant, "slug", "") if tenant else "",
            "request_id": request_id,
            "data": payload or {},
        }
        body = json.dumps(body_data, default = str).encode()
        secret = getattr(tenant, "webhook_secret", "") if tenant else ""
        signature = signature_for(secret, body) if secret else ""
        record = WebhookEvent.objects.create(
            tenant = tenant,
            event_type = event_type,
            request_id = request_id,
            payload = body_data,
            target_url = target_url,
            signature_preview = signature[:27] if signature else "",
            status = WebhookEvent.Status.QUEUED if target_url else WebhookEvent.Status.SIMULATED,
        )
        if not target_url:
            return record
        headers = {
            "Content-Type": "application/json",
            "X-PeopleOS-Event": event_type,
            "X-Request-ID": request_id,
        }
        if signature:
            headers["X-PeopleOS-Signature"] = signature
        timeout = getattr(settings, "N8N_TIMEOUT_SECONDS", 5)
        try:
            status_code = post_json(target_url, body, headers, timeout)
            record.status = WebhookEvent.Status.DELIVERED
            record.response_code = status_code
            record.http_status = status_code
        except Exception as exc:
            record.status = WebhookEvent.Status.FAILED
            record.last_error = str(exc)[:300]
            record.next_retry_at = timezone.now() + timedelta(minutes = 5)
        record.save(
            update_fields = [
                "status",
                "response_code",
                "http_status",
                "last_error",
                "next_retry_at",
            ]
        )
        return record
    except Exception:
        logger.exception("Failed to emit webhook event %s", event_type)
        return None
