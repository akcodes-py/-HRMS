import hashlib
import json

from .models import AuditLog


def canonical_payload(entry):
    return {
        "tenant_id": entry.tenant_id,
        "sequence_no": entry.sequence_no,
        "actor": entry.user.email if entry.user else "",
        "action": entry.action,
        "status": entry.status,
        "request_id": entry.request_id or "",
        "summary": entry.description or "",
        "metadata": entry.metadata or {},
        "created_at": entry.created_at.isoformat() if entry.created_at else "",
        "prev_hash": entry.prev_hash or "",
    }


def compute_row_hash(entry):
    canonical = json.dumps(
        canonical_payload(entry),
        sort_keys = True,
        separators = (",", ":"),
        default = str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def backfill_chain(tenant):
    entries = list(
        AuditLog.objects.filter(tenant = tenant).order_by("created_at", "pk")
    )
    AuditLog.objects.filter(tenant = tenant).update(sequence_no = None)
    previous_hash = ""
    for index, entry in enumerate(entries, start = 1):
        entry.sequence_no = index
        entry.prev_hash = previous_hash
        entry.row_hash = ""
        entry.save(update_fields = ["sequence_no", "prev_hash", "row_hash"])
        entry.row_hash = compute_row_hash(entry)
        entry.save(update_fields = ["row_hash"])
        previous_hash = entry.row_hash
    return len(entries)


def verify_chain(tenant):
    entries = list(
        AuditLog.objects.filter(tenant = tenant).order_by("sequence_no", "created_at")
    )
    previous_hash = ""
    expected = 1
    for entry in entries:
        if entry.sequence_no != expected:
            return False, f"sequence gap at {expected} (found {entry.sequence_no})"
        if (entry.prev_hash or "") != previous_hash:
            return False, f"prev_hash mismatch at sequence {entry.sequence_no}"
        if compute_row_hash(entry) != entry.row_hash:
            return False, f"row_hash mismatch at sequence {entry.sequence_no}"
        previous_hash = entry.row_hash
        expected += 1
    return True, f"{len(entries)} rows verified"
