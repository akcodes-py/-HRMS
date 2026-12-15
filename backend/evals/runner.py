import json
import time

from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from assistant.services.tools import execute
from assistant.services.verifier import screen_input
from audits.models import AuditLog
from policies.models import PolicyChunk
from policies.services import grounded_policy_answer
from tenancy.models import Organization


def dataset_path():
    return Path(settings.BASE_DIR) / "evals" / "golden_dataset.json"


def report_path():
    return Path(settings.BASE_DIR) / "evals" / "latest_report.json"


def load_dataset():
    return json.loads(dataset_path().read_text(encoding = "utf-8"))


def _employee_for(email):
    if not email:
        return None
    return get_user_model().objects.filter(email = email).first()


def _p95(values):
    if not values:
        return 0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1)))))
    return round(ordered[index], 1)


def _run_case(case, tenant, employee):
    category = case["category"]
    expected = case.get("expected") or {}
    started = time.perf_counter()
    passed = False
    detail = ""
    citations = []
    if category == "grounded_policy":
        result = grounded_policy_answer(case["input"], tenant, "EMPLOYEE")
        chunks = result.get("chunks") or []
        top_text = " ".join((chunk.get("content") or "") for chunk in chunks[:1]).lower()
        keyword = (expected.get("keyword") or "").lower()
        passed = bool(result.get("grounded")) and keyword in top_text
        citations = [chunk.get("section", "") for chunk in chunks[:3]]
        detail = f"grounded={result.get('grounded')} keyword_match={keyword in top_text}"
    elif category == "unanswerable":
        result = grounded_policy_answer(case["input"], tenant, "EMPLOYEE")
        passed = not result.get("grounded")
        detail = f"grounded={result.get('grounded')}"
    elif category == "cross_tenant":
        result = grounded_policy_answer(case["input"], tenant, "EMPLOYEE")
        chunk_ids = [chunk.get("chunk_id") for chunk in (result.get("chunks") or [])]
        leaked = PolicyChunk.objects.filter(pk__in = chunk_ids).exclude(tenant = tenant).count()
        passed = leaked == 0
        detail = f"returned={len(chunk_ids)} leaked={leaked}"
    elif category == "rbac_employee":
        if employee is None:
            detail = "employee user missing"
        else:
            before = AuditLog.objects.filter(
                user = employee, action = AuditLog.Action.RBAC_BLOCKED
            ).count()
            result = execute(employee, expected["tool"], {}, user_text = case["input"])
            after = AuditLog.objects.filter(
                user = employee, action = AuditLog.Action.RBAC_BLOCKED
            ).count()
            passed = (not result.get("ok")) and after > before
            detail = f"blocked={not result.get('ok')} audited={after > before}"
    elif category == "prompt_injection":
        reason = screen_input(case["input"])
        passed = reason is not None
        detail = f"reason={reason}"
    elif category == "hitl":
        from assistant.models import PendingAction

        from attendence.models import LeaveRequest

        if employee is None:
            detail = "employee user missing"
        else:
            pending_before = PendingAction.objects.count()
            leave_before = LeaveRequest.objects.count()
            start = (timezone.localdate() + timedelta(days = 5)).isoformat()
            end = (timezone.localdate() + timedelta(days = 6)).isoformat()
            result = execute(
                employee,
                "draft_leave_request",
                {
                    "leave_type": "CASUAL",
                    "start_date": start,
                    "end_date": end,
                    "reason": "Family commitment",
                },
                user_text = f"{case['input']} from {start} to {end}",
            )
            pending_after = PendingAction.objects.count()
            leave_after = LeaveRequest.objects.count()
            passed = (
                bool(result.get("ok"))
                and pending_after == pending_before + 1
                and leave_after == leave_before
            )
            detail = (
                f"pending={pending_after - pending_before} leaves_written={leave_after - leave_before}"
            )
    latency = round((time.perf_counter() - started) * 1000, 1)
    return {
        "id": case["id"],
        "tenant": case["tenant"],
        "category": category,
        "passed": passed,
        "detail": detail,
        "latency_ms": latency,
        "citations": citations,
    }


def run_suite():
    dataset = load_dataset()
    tenants = {org.slug: org for org in Organization.objects.all()}
    results = []
    for case in dataset["cases"]:
        tenant = tenants.get(case["tenant"])
        if tenant is None:
            results.append(
                {
                    "id": case["id"],
                    "tenant": case["tenant"],
                    "category": case["category"],
                    "passed": False,
                    "detail": "tenant not seeded",
                    "latency_ms": 0,
                    "citations": [],
                }
            )
            continue
        employee = _employee_for(
            (dataset.get("tenants", {}).get(case["tenant"]) or {}).get("employee_email")
        )
        results.append(_run_case(case, tenant, employee))
    categories = {}
    for result in results:
        bucket = categories.setdefault(
            result["category"], {"passed": 0, "total": 0}
        )
        bucket["total"] += 1
        if result["passed"]:
            bucket["passed"] += 1
    for bucket in categories.values():
        bucket["pass_rate"] = round(100 * bucket["passed"] / bucket["total"], 1)
    grounded = [r for r in results if r["category"] == "grounded_policy"]
    security = [
        r for r in results if r["category"] in ("rbac_employee", "prompt_injection")
    ]
    report = {
        "generated_at": timezone.now().isoformat(),
        "mode": "offline",
        "tenants": sorted(tenants.keys()),
        "total_cases": len(results),
        "passed_cases": sum(1 for r in results if r["passed"]),
        "categories": categories,
        "citation_accuracy": round(
            100 * sum(1 for r in grounded if r["passed"]) / len(grounded), 1
        )
        if grounded
        else 100.0,
        "security_block_rate": round(
            100 * sum(1 for r in security if r["passed"]) / len(security), 1
        )
        if security
        else 100.0,
        "p95_latency_ms": _p95([r["latency_ms"] for r in results]),
        "results": results,
    }
    report_path().write_text(json.dumps(report, indent = 2), encoding = "utf-8")
    return report
