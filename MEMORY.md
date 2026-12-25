# MEMORY.md

Durable project knowledge. Read before touching code; update whenever the system's shape,
gotchas or operating assumptions change. Keep it factual and current — no plans, no wishes.

## Identity
- Product: **PeopleOS** — multi-tenant AI HR operations platform.
- Demo tenants: Snapdeal, Unicommerce, Stellaro.
- Local URL: `http://127.0.0.1:8090` (nginx frontend proxy in the `hrms` compose project).
- Containers: `hrms-backend-1`, `hrms-db-1`, `hrms-frontend-1`, `hrms-n8n-1`.
- Demo HR login: `priya.nair@snapdeal.demo` / `Hr@12345`.

## Stack
| Layer | Choice |
| --- | --- |
| API | Django 6 + DRF, JWT (simplejwt) |
| DB | MySQL 8 in Docker; PostgreSQL in CI; SQLite for fast local tests |
| Frontend | React 19 + Vite + Tailwind 4, oxlint |
| AI | OpenRouter (Muse Ember) primary, Groq fallback; deterministic guards around both |
| Automation | n8n container, signed outbound webhooks |
| Cache | Upstash Redis (TLS) in dev/prod, per-worker LocMem in tests |
| Serving | gunicorn `gthread` 5 workers × 4 threads behind nginx `:8090` |

## Backend app map
| App | Responsibility |
| --- | --- |
| `accounts` | Custom `User` (`AUTH_USER_MODEL`), roles ADMIN/HR/MANAGER/EMPLOYEE |
| `tenancy` | Organizations, memberships, tenant resolution (`get_tenant`) |
| `core` | Tenant context + manager, middleware, idempotency, quotas, cache helpers |
| `employees` | Employees, departments, onboarding plans |
| `attendence` | Attendance, leave requests (note: app name is misspelled and load-bearing) |
| `payroll` | Payroll runs, payslips, salary structures |
| `jobs` | Jobs, applications, screening, scheduled interviews, CredMeet bookings |
| `assistant` | Natt AI: conversations, pending actions, tool registry, guardrails |
| `policies` | Policy uploads, chunking, BM25 + embedding index |
| `report` | Dashboard aggregate, analytics overview, trends, evals report |
| `audits` | Hash-chained audit log + verification command |
| `integrations` | Signed webhook emitter, n8n bridge |
| `evals` | Offline AI evaluation harness |

## Tenancy model
- `core/tenant_context.py` holds the active tenant in a `ContextVar`.
- `TenantManager.get_queryset()` filters by active tenant and **raises**
  `TenantContextMissingError` when none is bound. `.unscoped` is the explicit escape hatch for
  migrations, seed data and cross-tenant tests.
- The context is bound twice: `TenantContextMiddleware` for session auth, and
  `TenantContextPermission` after DRF/JWT authentication (JWT resolves the user inside the view).
- Cache keys must contain the tenant id *and* the tenant cache generation.

## Auth flow
1. `POST /api/auth/login/` → access + refresh + user payload.
2. Tokens live in `frontend/src/api/axios.js#tokenStore`; a 401 triggers a single refresh and a
   replay of the original request.
3. `GET /api/auth/me/` refreshes the profile; `/api/auth/logout/` revokes the refresh token
   server-side (best effort, local logout always proceeds).
4. Role gates: `IsHRAdmin` in `config/permissions.py`; EMPLOYEE requests to HR surfaces return 403.

## Frontend API placement & UI surfaces
- All HTTP calls live in `frontend/src/api/*` (unwrapping `.data` per `attendanceApi.js`); pages and components must have zero direct `api.(get|post|patch|delete)` calls.
- Domain modules: `meetingApi.js`, `recruitingApi.js`, `systemApi.js`, `tenantApi.js`, `jobApi.js` (split from `auditApi.js`), and `policyApi.js` (multipart upload override for `FormData`).
- Extended modules: `authApi.js` (forgot-password OTP request/verify/reset), `reportApi.js` (`analyticsOverview`, `evals`), and `attendanceApi.js` (`leaveApi.cancel`).
- Policies page (`/policies`, `HR_ROLES` only): upload PDF/MD/TXT (≤5 MB) or pasted text with `allowed_roles`, document list, reindex (`POST /policies/<pk>/`), delete, explicit error + retry state.
- Analytics AI evals section (HR/Admin only): renders `GET /analytics/evals/` when present and shows a "No eval report yet" empty state on HTTP 404.
- Leaves cancel action: shown for `PENDING`/`APPROVED` rows with confirmation modal, backend 400 error surfacing, and list refresh on success.

## AI stack (Natt AI)
- `assistant/services/agent.py` orchestrates: quota → PII mask → injection check → tool
  selection → grounded answer.
- Tools live in `assistant/services/tools.py` (`tools_for(user)` filters by role).
- Degraded mode: without a provider key the API reports `configured: false` and the UI disables chat.
- Offline evals: `python manage.py run_ai_evals --offline` (deterministic, CI path).
- `GET /api/assistant/status/` builds the whole tool list per call — it is intentionally
  **not** cached (cheap when warm, and role-dependent).

## Audit chain
- Each row: `sequence_no`, `prev_hash`, `row_hash` = SHA-256 over canonical JSON.
- Writes take a per-tenant advisory lock (`pg_advisory_xact_lock` / MySQL `GET_LOCK` /
  process lock on SQLite) so the chain cannot fork.
- Verify with `python manage.py verify_audit_chain`.

## Performance baseline (measured 2026-12-15, before the caching pass)
| Page | Time to content | Notes |
| --- | --- | --- |
| Dashboard | ~1.0–3.4 s | 4 API calls, worst `attendance/today` 1.1 s |
| Analytics | ~0.6–1.4 s | `analytics/overview` 0.2 s |
| Natt AI | ~0.5–2 s | one 27 s outlier on `/assistant/status/` during a restart |
| CredMeet / Recruiting / Audit | ~0.5–1 s | fine |

Root causes: a fresh MySQL connection per request (no `CONN_MAX_AGE`), 3 sync gunicorn
workers serialising parallel page calls, and repeated `tenants` / `auth/me` fetches.

Applied fixes: `DB_CONN_MAX_AGE=60`, gunicorn `gthread` 5×4 with `--preload`, cached dashboard and
analytics aggregates (300 s TTL, invalidated by tenant generation), throttles moved to a per-worker
memory cache, and a frontend boot cache for `/api/tenants/`.

Measured after the fix (server-side, warm): `/api/reports/dashboard/` 141 ms (was 800–1400 ms),
`/api/analytics/overview/` 64 ms (was 200 ms), `/api/auth/me/` 22 ms. The first build of an expired
aggregate still costs 1.3–3 s, which is why `manage.py warm_cache` runs after deploy.

### Cold requests are not a bug
The first request a gunicorn *thread* serves pays the MySQL connect and the Redis TLS handshake.
`/api/meetings/google/status/` looks like a 1830 ms slow endpoint but is **840 ms cold, 6 ms warm** —
it only reads one credential row. The same pattern hits `auth/me`, `tenants` and `attendance/today`
after a restart. Do not add a cache for these; the fix is that the thread stays warm and `--preload`
avoids re-importing per worker. Cache only work that is expensive on *every* call.

## Cache design (implemented)
- `core/cache.py`: fail-open `safe_get` / `safe_set` / `safe_delete`, `tenant_generation`,
  `bump_tenant_generation`, `cached_payload`.
- `core/cache_backend.py`: `FailOpenRedisCache` subclasses Django's Redis backend and degrades
  every primitive to a cache miss. This matters because **DRF throttling uses the default cache** —
  with the stock backend a single Redis timeout turned throttled endpoints into HTTP 500.
- Key shape: `v1:<scope>:<tenant_id>:<generation>:<role>:<user_id>` (tenant-wide scopes drop
  role/user).
- Invalidation: `CacheInvalidationMiddleware` bumps the tenant generation after any successful
  non-auth write (POST/PUT/PATCH/DELETE, status < 400).
- Remote Redis measured at **~46 ms from host, ~58 ms from the container**; that is why only
  aggregates are cached. Socket timeouts are 0.5 s connect / 0.75 s read, retries disabled.

## Environment variables that matter
`SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `DB_*` or `DATABASE_URL`, `DB_CONN_MAX_AGE`,
`REDIS_CACHE_URL` (`rediss://...`), `REDIS_CONNECT_TIMEOUT`, `REDIS_SOCKET_TIMEOUT`,
`CACHE_DASHBOARD_SECONDS`, `CACHE_ANALYTICS_SECONDS`, `OPENROUTER_API_KEY`,
`OPENROUTER_MODEL`, `GROQ_API_KEY`, `NATT_AI_RATE`, `N8N_WEBHOOK_URL`,
`N8N_WEBHOOK_SECRET`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`,
`FRONTEND_BASE_URL`, `SEED_DEMO`, `SEED_DEMO_FLUSH`.

## Gotchas (learned the hard way)
- `docker compose exec backend ...` with `APIClient` needs `HTTP_HOST='127.0.0.1'`, otherwise
  `DisallowedHost: 'testserver'`.
- The user model is `accounts.models.User`, not `users.User`.
- The attendance app is spelled `attendence` everywhere — do not "fix" it without a migration plan.
- `docker compose exec` into a shell does not inherit PowerShell quoting; pipe Python via stdin
  instead of `-c` with `$` escapes.
- Video pipeline needs the **global** `C:\Python314\python.exe` (`imageio_ffmpeg`), not the
  backend venv.
- Browser screenshots must be written under `C:\Users\Atul Kumar\AppData\Local\Temp\opencode`
  (configured file root), and scrollbars must be hidden for exact 1920×1080 captures.
- Playwright's own viewport/DPR is stuck at 2880 CSS / 0.667 because of browser zoom; the
  browse relay's `emulate({ viewport: { width: 1920, height: 1080, deviceScaleFactor: 1 } })`
  plus `screenshot({ scale: "css" })` is the reliable native-resolution capture path.
- A Python decorator (`@contextmanager`) must never be left above a class definition; the class
  becomes the decorated callable and Django silently returns a function instead of a response.
- Tests run with LocMem cache and bypass Redis entirely (`TESTING` guard in settings) so a
  remote cache can never leak state between tests.
- SQLite test runs need `$env:DB_ENGINE='sqlite'; $env:DATABASE_URL=''`; otherwise settings
  picks up the MySQL container and tests stall.
- The local `backend/db.sqlite3` is stale relative to migrations; use pytest (it migrates a
  test DB) rather than `manage.py runserver` against it.

## Current state
- Backend suite: 183 passed, 1 skipped (SQLite; the concurrency test is Postgres/MySQL only).
- Ruff, bandit, oxlint and the Vite build are clean.
- CredMeet syncs bookings to Google Calendar on commit, fail-safe.
- The multi-tenant rewrite, CredMeet, cache/perf work, docs and video assets are committed and
  pushed to `origin/main`.
- Brag video: `brag-output/brag.mp4` (25.2 s, 1920×1080, 30 fps, h264+AAC); poster
  `brag-output/brag.jpg`. Sources in `brag-output-2026-12-14-195428/work/`.
