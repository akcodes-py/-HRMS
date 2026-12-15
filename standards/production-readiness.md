# Production-readiness standard

A change is release-ready only when every box below can be ticked with evidence, not intent.

## 1. Configuration
- [ ] All new settings are environment variables with a safe default, documented in `.env.example`
      and `MEMORY.md`.
- [ ] `DEBUG=False` path exercised; `ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS` include only real hosts.
- [ ] No secret in a tracked file (`git status` clean of `.env`, tokens, dumps).
- [ ] `manage.py check --deploy --fail-level ERROR` passes.

## 2. Data
- [ ] Migrations are additive and reversible in practice (add → backfill → remove across releases).
- [ ] `makemigrations --check --dry-run` reports no missing migrations.
- [ ] Seed data is idempotent and never touches production tenants unless explicitly requested.
- [ ] `verify_audit_chain` passes after deploy.

## 3. Reliability
- [ ] `/api/health/live/` and `/api/health/ready/` return 200 after deploy.
- [ ] External providers (AI, calendar, n8n, Redis) are fail-open: an outage degrades the feature, it
      does not 500 the page.
- [ ] Requests have timeouts on every outbound call; no unbounded retries.
- [ ] Concurrency-sensitive writes (audit chain, bookings) use a lock or a unique constraint.
- [ ] Idempotency on user-retryable mutations.

## 4. Security
- [ ] Endpoint gate in `standards/owasp.md` answered for every new route.
- [ ] Tenant scoping and role checks covered by tests (positive and negative).
- [ ] Logs contain no PII, tokens or provider URLs.
- [ ] Dependencies audited (`pip-audit`, `npm audit`).

## 5. Performance
- [ ] Budgets in `standards/performance.md` met on touched pages, measured in the browser.
- [ ] Cache entries are tenant-keyed with TTL and generation invalidation.
- [ ] No N+1 in new list endpoints.

## 6. Observability
- [ ] The new surface logs at the right level with `request_id`.
- [ ] Failures are distinguishable from successes in logs (status code + route).
- [ ] A degraded provider state is visible to the user (banner/disabled control), not silent.

## 7. User experience
- [ ] Loading, empty and error states exist for every new view.
- [ ] Accessibility checklist in `standards/accessibility.md` passed manually.
- [ ] Verified at 1920×1080, 100 % zoom, both themes, no clipped layout.
- [ ] No spinner or skeleton remains after the page settles (this is what broke the demo video).

## 8. Operations
- [ ] Deploy and rollback steps in `WORKFLOWS.md` still correct after the change.
- [ ] `MEMORY.md`, `DECISIONS.md`, `WORKFLOWS.md`, `README.md` updated where affected.
- [ ] CI green on the merge commit.

## Demo-specific extras
- [ ] Demo users and tenants seeded; audit chain verified.
- [ ] Screens recorded only after full load (see `WORKFLOWS.md` §9).
- [ ] Ports unchanged (`:8090`), containers healthy, n8n workflow templates present.
