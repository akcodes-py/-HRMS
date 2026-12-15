import hashlib
import json

from datetime import timedelta

from django.db import IntegrityError
from django.utils import timezone
from rest_framework.response import Response


def request_body_hash(request):
    payload = request.data
    if hasattr(payload, "dict"):
        payload = payload.dict()
    serialized = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def idempotent_response(request, endpoint, handler):
    key = (request.headers.get("Idempotency-Key") or "").strip()[:120]
    if not key:
        return handler()
    from tenancy.models import IdempotencyRecord

    tenant = getattr(request.user, "tenant", None)
    digest = request_body_hash(request)
    existing = IdempotencyRecord.unscoped.filter(
        tenant=tenant, key=key, endpoint=endpoint
    ).first()
    if existing is not None:
        if existing.created_at < timezone.now() - timedelta(hours=24):
            existing.delete()
        elif existing.request_body_sha256 != digest:
            return Response(
                {"detail": "Idempotency-Key was reused with a different payload."},
                status=409,
            )
        else:
            return Response(existing.response_json, status=existing.response_status)
    response = handler()
    if 200 <= response.status_code < 300:
        stored = json.loads(json.dumps(response.data, default=str))
        try:
            IdempotencyRecord.unscoped.create(
                tenant=tenant,
                key=key,
                endpoint=endpoint,
                request_body_sha256=digest,
                response_status=response.status_code,
                response_json=stored,
            )
        except IntegrityError:
            existing = IdempotencyRecord.unscoped.filter(
                tenant=tenant, key=key, endpoint=endpoint
            ).first()
            if existing is not None:
                return Response(existing.response_json, status=existing.response_status)
    return response

