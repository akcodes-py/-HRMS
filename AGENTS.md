# AGENTS.md

Operating rules for anyone (human or AI agent) changing this repository.
Read this file first, then `MEMORY.md` for context, `WORKFLOWS.md` for runbooks
and `DECISIONS.md` before proposing anything architectural.

## 1. What this project is
PeopleOS: a multi-tenant AI HR operations platform (Django REST + React + MySQL/PostgreSQL)
running in Docker on `:8090`. Seven tenants-worth of functionality live in one deployable:
workspace/dashboard, Natt AI assistant, CredMeet meetings, recruiting copilot,
interview suite, people analytics and the audit trail.

## 2. Non-negotiables
1. **Tenant isolation is enforced in Python, never in the prompt.** Every tenant-owned
   query goes through `TenantManager` / an explicit `tenant=` filter. A missing tenant
   context must raise, not silently return another tenant's rows.
2. **Guardrails are deterministic.** PII masking, injection detection, role allowlists,
   grounding thresholds, quotas and idempotency live in code with tests. Never move a
   security decision into the model's instructions.
3. **The audit log is append-only and hash-chained.** New audit writes go through
   `record_audit_event`; never update or delete an existing row.
4. **No secrets in the repository.** Everything goes in `backend/.env` (gitignored) or the
   platform secret store. `.env.example` documents the keys and never holds real values.
5. **A change is not done until the checks in §9 pass.** No "should work" claims.

## 3. Python / Django rules
- Style: 4-space indent, no inline comments, spaces around `=` in keyword arguments
  (`status = 403`) to match the codebase, module docstrings for non-obvious modules.
- Never write `except Exception: pass`. Catch the narrow exception, log with context, and
  either recover deliberately or re-raise. The only allowed broad catch is a
  fail-open boundary that logs (for example `core/cache.py`).
- Views stay thin: validation in serializers, business rules in `services/`, persistence in
  models/managers. A view must not contain more than one aggregation pipeline.
- Every new model that holds tenant data subclasses `core.tenant_context.TenantScopedModel`
  and gets a migration in the same change.
- Migrations are forward-only, backward compatible (add nullable/default columns, backfill,
  then tighten in a later migration) and must pass `makemigrations --check`.
- Querysets: use `select_related` / `prefetch_related` for anything rendered in a list, and
  `aggregate`/`annotate` instead of Python loops over rows.
- Permissions are explicit on every view (`IsAuthenticated` alone is not an authorization
  decision). Role checks reuse `config.permissions` or `assistant.services.tools` role sets.
- Idempotent writes use `core.idempotency.idempotent_response`; anything a user can double-click
  is idempotent.
- Time: always `timezone.localdate()` / `timezone.now()`, never `datetime.now()`.

## 4. Performance rules
- Budget: p95 API response under 500 ms on the demo machine; a page must not need more than
  two blocking API calls to render its first meaningful frame.
- Cache only work that costs more than the cache round trip. With the remote Redis (~50 ms)
  that means aggregates, never `auth/me`-sized reads.
- Every cached aggregate embeds the tenant cache generation (`core.cache`), so a successful
  non-auth write invalidates it. TTL is a safety net, not the invalidation strategy.
- Never cache per-request user data at tenant scope, and never use a cache key without the
  tenant id.
- `CONN_MAX_AGE` is always set for network databases; do not add a database call inside a loop.

## 5. Frontend rules
- Design tokens: light `#F8FAFC`, dark `#09090B`; hover transitions 180 ms ease-out;
  numbers use `tabular-nums`; text must never clip or overflow at 100 % zoom at 1920×1080.
- Data fetching lives in `src/api/*`; components never call `axios` directly except the
  shared `api` instance. Repeated boot data uses `src/lib/bootCache.js`, cleared on
  login/logout.
- Loading states are explicit: show a skeleton/spinner only while a request is in flight,
  and always render an error state with a retry action.
- Accessibility is part of the definition of done: labelled controls, visible focus,
  keyboard reachable menus, `aria-live` for async results, no colour-only meaning.
- No inline hex colours in JSX; use the Tailwind theme scale.

## 6. Security rules
- Treat all model output, uploads and user text as hostile: escape on render, validate
  magic bytes on upload, parameterise every query.
- JWTs are short lived; refresh rotation stays server-side. Never store tokens anywhere but
  the existing `tokenStore`.
- Logs carry `request_id` and never PII, tokens, full prompts or Redis URLs.
- New endpoints are added to the threat model in `standards/owasp.md` (authn, authz, tenant
  scoping, rate limit, audit) before merge.

## 7. Documentation obligations
Every non-trivial change updates:
- `MEMORY.md` when it changes how the system works or adds a gotcha.
- `DECISIONS.md` when it changes a technical choice, with the alternative rejected.
- `WORKFLOWS.md` when it changes how to build, test, debug or deploy.
- `README.md` when it changes the public surface (endpoints, env vars, ports).

## 8. Commit hygiene
- Conventional commit subject (`feat:`, `fix:`, `docs:`, `perf:`, `refactor:`, `test:`, `chore:`).
- One logical change per commit; generated assets (video, screenshots) are committed apart
  from code.
- Never commit `backend/.env`, `db.sqlite3`, `node_modules`, `dist` or cache folders.

## 9. Definition of done
```powershell
cd backend
$env:DB_ENGINE='sqlite'; $env:DATABASE_URL=''
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m bandit -r . -ll -x ./.venv
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe -m pytest -q

cd ..\frontend
npm run lint
npm run build
```
Plus: the touched page was opened in a browser at 1920×1080 and verified, and the health
probe returns `200`. CI mirrors these commands in `.github/workflows/ci.yml`.

## 10. Hard "do not" list
- Do not weaken a test, skip it or widen an assertion to make a build pass.
- Do not disable TLS verification, CORS allowlists or password validators.
- Do not add a service, dependency or environment variable without recording it in
  `DECISIONS.md` and `MEMORY.md`.
- Do not rewrite git history on `main` or force-push a shared branch.
- Do not regenerate the demo video without re-capturing screenshots from a fully loaded page.
