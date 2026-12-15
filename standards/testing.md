# Testing standard

## The pyramid we actually use
| Kind | Count | Tool | Runs |
| --- | --- | --- | --- |
| Unit (pure logic, guards, parsers) | many | pytest + `SimpleTestCase` | every save |
| API/integration (DRF client, DB) | many | pytest-django `TestCase` | every save |
| Contract/evals (AI guardrails, grounding) | few | `run_ai_evals --offline` | CI |
| End-to-end (browser) | few, manual | scripted browser checks | before release |

## What must be tested
- **Tenancy:** a request from tenant A never returns tenant B rows; a query without tenant context
  raises `TenantContextMissingError`.
- **Authorization:** each role × each protected endpoint, at least one allow and one 403.
- **Guardrails:** PII masking, injection blocking, grounding threshold, quota `429`, degraded mode.
- **Idempotency:** replay returns the stored response, different payload returns 409.
- **Audit chain:** write → verify passes; tamper → verify fails.
- **Caching:** second call is served from cache, and a write invalidates it (`core/test_cache.py` is
  the reference).
- **Validation:** upload magic bytes, size limits, serializer field whitelists.
- **Time logic:** attendance/leave boundaries at midnight in `Asia/Kolkata`, not UTC.

## What does not need a test
Getters, serializer field lists that mirror the model, Tailwind class changes, copy edits.

## Writing tests
- Name states behaviour: `test_employee_cannot_read_analytics`, not `test_analytics_2`.
- Arrange with factories/helpers in the app's `tests.py`; do not duplicate a 40-line setUp per test.
- Assert on the contract (status, key fields), not on the whole payload blob.
- One behaviour per test; a failure should name the rule that broke.
- Tests must be order-independent: `conftest.py` clears the local cache between tests, and no test
  may depend on data created by another.
- Never `@skip` to make CI pass. If a test is environment-bound (SQLite vs Postgres locks), skip with
  a reason string and cover it in CI on Postgres.

## Coverage expectations
Line coverage is a signal, not a target. The mandatory areas above must be covered; a drop in them is
a review blocker regardless of the total percentage.

## Failure triage
1. Reproduce with `pytest -q -x --tb=short <node>`.
2. Decide which side is wrong: the test encodes a standard, the code violated it, or the standard
   changed (then update `standards/` and `DECISIONS.md` in the same PR).
3. Never "fix" by loosening the assertion. If the assertion was wrong, say why in the commit body.

## CI parity
`.github/workflows/ci.yml` runs exactly the commands in `AGENTS.md` §9 plus migrations, audit-chain
verification and offline evals. A local pass that CI fails is a local environment bug — fix the
environment, do not special-case CI.
