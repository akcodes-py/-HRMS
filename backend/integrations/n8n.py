"""Outbound n8n event emission.

When ``N8N_WEBHOOK_URL`` is configured, domain events are POSTed to n8n as
JSON ``{"event", "timestamp", "company", "data"}`` with an
``X-HRMS-Event`` header and, when ``N8N_WEBHOOK_SECRET`` is set, an
``X-HRMS-Signature: sha256=<hmac>`` header over the raw body so the n8n
workflow can verify authenticity.

Emission never raises and is a no-op when no URL is configured, so it can
be called unconditionally from views/services (same contract as audit
logging in ``audits.utils.log_action``).
"""

import hashlib
import hmac
import http.client
import json
import logging

from urllib.parse import urlparse

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


def webhook_url():
    return getattr(settings, "N8N_WEBHOOK_URL", "") or ""


def webhook_urls():
    """All configured webhook URLs (comma-separated in N8N_WEBHOOK_URL).

    Multiple URLs let specialised workflows (e.g. an AI leave assistant on
    its own path) subscribe alongside the general HRMS Events workflow.
    """
    return [url.strip() for url in webhook_url().split(",") if url.strip()]


def webhook_secret():
    return getattr(settings, "N8N_WEBHOOK_SECRET", "") or ""


def sign(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_signature(body: bytes, signature: str, secret: str) -> bool:
    if not secret or not signature:
        return False
    return hmac.compare_digest(sign(body, secret), signature)


def build_payload(event, data=None):
    return {
        "event": event,
        "timestamp": timezone.now().isoformat(),
        "company": settings.HRMS.get("COMPANY_NAME", ""),
        "data": data or {},
    }


def _send(url, body: bytes, headers: dict):
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Webhook URL must be http or https.")
    connection_class = (
        http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
    )
    timeout = getattr(settings, "N8N_TIMEOUT_SECONDS", 5)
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


def emit_event(event, data=None, tenant=None) -> bool:
    """POST a domain event to every configured n8n webhook.

    Every call also records a WebhookEvent row (tenant-scoped when a tenant is
    supplied) so the analytics webhook feed reflects activity even when no
    external endpoint is configured.

    Returns True if at least one delivery succeeded. A failing endpoint
    never prevents delivery to the others, and never raises.
    """
    urls = webhook_urls()
    body = json.dumps(build_payload(event, data)).encode()
    headers = {"Content-Type": "application/json", "X-HRMS-Event": event}
    secret = webhook_secret()
    if secret:
        headers["X-HRMS-Signature"] = sign(body, secret)
    delivered = False
    for url in urls:
        try:
            _send(url, body, headers)
            delivered = True
        except Exception:  # never break the primary operation
            logger.exception("Failed to emit n8n event %s to %s", event, url)
    try:
        from .models import WebhookEvent

        WebhookEvent.objects.create(
            tenant=tenant,
            event_type=event,
            payload=build_payload(event, data),
            target_url=", ".join(urls),
            status=(
                WebhookEvent.Status.DELIVERED
                if delivered
                else WebhookEvent.Status.QUEUED
                if urls
                else WebhookEvent.Status.LOCAL
            ),
            response_code=200 if delivered else None,
        )
    except Exception:
        logger.exception("Failed to record webhook event %s", event)
    return delivered
