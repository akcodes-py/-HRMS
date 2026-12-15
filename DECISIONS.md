# Decisions

## Monolithic DRF + PostgreSQL over microservices
One Django process, one database and one React SPA fit the deployment target (an 8 GB Windows machine, Docker on `:8090`). Microservices would multiply memory, networking and operational surface without solving an HR-domain problem. The multi-tenant boundary is enforced in the ORM and in explicit tenant filters, not by service boundaries.

## ContextVar ORM tenancy
`core/tenant_context.py` keeps the active tenant in a `ContextVar` and a `TenantManager` filters every tenant-owned query, raising `TenantContextMissingError` when no tenant is bound. This makes the unsafe path fail closed and keeps request state thread-safe. `.unscoped` stays available for migrations, seed commands and cross-tenant integrity tests. The context is bound by middleware for session auth and by a DRF permission after JWT authentication, since JWT resolves the user inside the view, not in Django middleware.

## In-memory BM25 index
Policy chunks are tokenised once per tenant and cached with their embeddings, invalidated on upload, re-index and delete. A vector database would add a service and memory cost that the dataset does not justify. The trade-off is per-process cache duplication under multiple gunicorn workers; correctness is unaffected because the cache is keyed by tenant and rebuilt deterministically.

## Regex and Presidio over ML classifiers
Deterministic guards (regex PII, injection patterns, role allowlists, grounding thresholds) are explainable, testable and cheap on CPU. An ML classifier would add model weights, latency and nondeterminism to a security decision. Presidio is optional; the regex fallback always runs.

## Hash-chained audit log
Each row stores `sequence_no`, `prev_hash` and a SHA-256 `row_hash` over canonical JSON. Writes take a per-tenant advisory lock (`pg_advisory_xact_lock` on PostgreSQL, `GET_LOCK` on MySQL, a process lock on SQLite) so concurrent writers cannot fork the chain. `verify_audit_chain` detects edits, reordering and deletions. Legacy rows are renumbered by `seed_demo_data`.

## Idempotency records
`Idempotency-Key` responses are stored for 24 hours with a payload SHA-256. Replays return the stored response; a different payload returns `409`. Records are scoped by tenant, key and endpoint.

## Persistent database connections
Every API call was opening and closing a MySQL connection, and the Docker Desktop handshake dominated the measured 100 ms–1.2 s per call while Django itself answered in 2–320 ms. `CONN_MAX_AGE` is now 60 s with `CONN_HEALTH_CHECKS` enabled, and SQLite forces 0 because it has no remote handshake to amortise. Alternative rejected: per-view query reductions first — the cost was per request, not per query, so it would not have moved the number.

## gthread workers over extra sync workers
A page fires four API calls at once. With three sync workers they queued behind each other. The image now runs `gthread` with 5 workers × 4 threads, which gives concurrency inside a worker instead of one-request-per-process. Alternative rejected: raising to ten sync workers, which multiplies memory on an 8 GB machine without fixing per-request blocking on I/O.

## Cache aggregates, not cheap reads
The shared cache is remote (~46 ms from the host, ~58 ms from the container), which is more expensive than a warm `auth/me` (11 ms) or `assistant/status` (2 ms). Caching those would have made pages slower. Only `report:dashboard` and `report:analytics` are cached, at a 300 s TTL, because they cost 200–800 ms each. Alternative rejected: caching every endpoint, and rejecting Redis entirely — both ignore the measured per-command cost.

## Tenant generation instead of TTL-only or key scanning
Cached keys embed `v1:<scope>:<tenant>:<generation>:<role>:<user>`. `CacheInvalidationMiddleware` increments the tenant's generation after any successful non-auth write, so the next read rebuilds without waiting for the TTL and without `SCAN`-ing keys. The generation is memoised in-process for one second to keep a cache hit to a single round trip. Alternative rejected: TTL-only invalidation (stale dashboards after an edit), and delete-by-pattern (expensive and racy across seven key shapes).

## Cache failures fail open
Core Django's `RedisCache` has no `IGNORE_EXCEPTIONS` (that is the third-party `django-redis`), and it raises on a stalled server. That surfaced in production: one 0.5 s Redis timeout during DRF throttle lookups turned `/api/reports/dashboard/` and `/api/system/email-logs/` into HTTP 500s. Two layers now protect the request path: `core.cache_backend.FailOpenRedisCache` wraps every backend primitive (get/set/add/delete/incr/…) and degrades to a miss, and `core/cache.py` adds a second guard for the cache helpers. Socket timeouts are 0.5 s connect / 0.75 s read with retries disabled, so an unhealthy Upstash instance can never add seconds to a page. Alternative rejected: adopting `django-redis` for one flag, and treating the cache as required infrastructure.

## Tests never touch the remote cache
`settings.TESTING` forces `LocMemCache` under pytest and `manage.py test`, and an autouse fixture clears it between tests. A shared remote cache in tests would create order-dependent results and would leak demo data into a production-grade instance. Alternative rejected: a separate test settings module, which would drift from the real `CACHES` block.

## Frontend boot cache for tenant list
`/api/tenants/` was refetched on every hard page load. `src/lib/bootCache.js` keeps the tenant list for five minutes, refreshes on window focus, and is cleared on login/logout. Alternative rejected: putting the tenant list in `localStorage` (survives across users on a shared machine) and a service worker (far more surface than the problem).

## Documentation scaffold as executable policy
`AGENTS.md`, `MEMORY.md`, `DECISIONS.md`, `WORKFLOWS.md` and `standards/` are part of the repository rather than a wiki, so a change and its rationale land in the same review. `AGENTS.md` §9 is mirrored by CI. Alternative rejected: per-team conventions in chat, which do not survive handovers.

## Known limitations
- The 4-view UI consolidation is partial: the primary views exist, but legacy CRUD routes (attendance, payroll, leave, employees) are still registered.
- The `TenantManager` is applied to `IdempotencyRecord` and `TenantUsageQuota`; rolling it onto every legacy model needs a per-app migration and test-context pass.
- The concurrency regression test runs on PostgreSQL/MySQL only; SQLite shared-cache cannot exercise row locks.
- Live eval mode is not enabled in this build; `run_ai_evals --offline` is the deterministic CI path.
- Presidio is optional and not installed; the regex PII fallback is the active path.
