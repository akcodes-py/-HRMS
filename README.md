# PeopleOS

Multi-tenant AI HR operations platform for Snapdeal, Unicommerce and Stellaro.

Django REST Framework + React + PostgreSQL-compatible database (MySQL in the Docker demo),
served on `:8090`.

## Demo

[![PeopleOS demo — dashboard, Natt AI, CredMeet, recruiting copilot, interview suite, analytics and audit trail](brag-output/brag.jpg)](https://cdn.jsdelivr.net/gh/akcodes-py/-HRMS@main/brag-output/brag.mp4)

**▶ Click the poster to play the 25 s tour (1920×1080, dark theme, with sound).** It streams
straight into the browser's player; the same file is committed at `brag-output/brag.mp4`
(`.mp4` blobs that size do not play inline on GitHub, which is why the link points at the
CDN copy of the same commit). Every frame is a fully loaded page: no skeletons, no spinners —
the seven scenes walk the workspace dashboard, Natt AI's grounded answers, CredMeet booking,
the recruiting copilot, the AI interview suite, people analytics and the hash-chained audit
trail.

Only the published cut and its poster are committed (`brag-output/brag.mp4`,
`brag-output/brag.jpg`); the capture and assembly scripts stay local.

## What's in it

- **Multi-tenant workspace** — organizations, memberships and role-aware dashboards
  (ADMIN / HR / MANAGER / EMPLOYEE) over employees, departments, attendance, leave and payroll.
  Tenant isolation is enforced in Python (`TenantManager` raises without a bound tenant), never
  in a prompt.
- **Natt AI** — grounded policy answers with citations. Every request passes per-tenant quota,
  PII masking, an injection screen, tool RBAC, hybrid BM25 + dense retrieval (RRF) and a
  grounding threshold. State-changing tools stage a `PendingAction` until a human confirms.
- **CredMeet** — interview slots, booking and cancellation, with fail-safe Google Calendar sync.
- **Recruiting copilot** — resumes scored against a job description: matched skills,
  scorecards and suggested interview questions.
- **Interview suite** — AI voice and technical screens with an animated interviewer avatar,
  live transcript and rubric scorecards; candidates join through a tokenised link.
- **People analytics** — hiring funnel, grounded-answer rate, RBAC block counts, webhook and
  email delivery in one hub, plus the latest eval report.
- **Audit trail** — every semantic event is a SHA-256 hash-chained row (per-tenant advisory
  lock), verified by `python manage.py verify_audit_chain`.
- **Policy library** — upload, chunking and a BM25 + embedding index that Natt AI retrieves from.

## Tech stack

| Layer | Choice |
| --- | --- |
| API | Django 6 + Django REST Framework, JWT (simplejwt) |
| Database | MySQL 8 in the Docker demo; PostgreSQL in CI; SQLite for fast local tests |
| Frontend | React 19 + Vite + Tailwind 4, linted with oxlint |
| AI | OpenRouter (Muse Ember) primary, Groq fallback; deterministic guards around both |
| Automation | n8n container, HMAC-signed outbound webhooks |
| Cache | Upstash Redis (TLS) in dev/prod; per-worker LocMem in tests |
| Serving | gunicorn `gthread` 5 workers × 4 threads behind nginx `:8090` |

## Architecture

```
                         +---------------------------+
                         |        React SPA          |
                         |  Natt AI · Recruiting     |
                         |  Governance · Workspace   |
                         +-------------+-------------+
                                       | /api
                         +-------------v-------------+
                         |        nginx (:8090)      |
                         +-------------+-------------+
                                       |
                         +-------------v-------------+
                         |      Django REST API      |
                         |                           |
  X-Request-ID  -------> | RequestIDMiddleware       |
  Tenant membership ---> | TenantContextMiddleware  |
                         | TenantContextPermission  |
                         |                           |
                         |  +---------------------+  |
                         |  | Guardrail pipeline  |  |
                         |  | quota -> PII mask  |  |
                         |  | -> injection      |  |
                         |  | -> tool RBAC      |  |
                         |  | -> hybrid RAG     |  |
                         |  | -> grounding gate |  |
                         |  | -> HITL staging   |  |
                         |  +---------------------+  |
                         |                           |
                         |  hash-chained AuditLog    |
                         |  signed WebhookEvent      |
                         +------+-------------+------+
                                |             |
                     +----------v---+   +-----v--------+
                     |  Database    |   |  LLM provider |
                     |  (Postgres / |   |  (OpenRouter / |
                     |   MySQL)     |   |   Groq)       |
                     +--------------+   +---------------+
```

## Security and guardrail flow

1. Request ID is bound (`X-Request-ID`) and echoed back.
2. The verified tenant is resolved from the user (never a raw client header for employees) and
   bound to a `ContextVar`; the ORM manager fails closed without it.
3. Natt AI requests pass the per-tenant quota, PII masking, prompt-injection screen, tool RBAC
   gate, hybrid BM25 + dense retrieval with RRF, and the grounding threshold.
4. State-changing tools stage a `PendingAction`; nothing is written until confirmation.
5. Every semantic event is written to a SHA-256 hash-chained `AuditLog`; webhooks are
   HMAC-SHA256 signed.

### Natt AI 4-rail guardrails & OWASP ZAP testing
Mirrored in NeMo Guardrails format ([config.yml](backend/assistant/rails/config.yml),
[flows.co](backend/assistant/rails/flows.co)) and enforced deterministically in Python
([verifier.py](backend/assistant/services/verifier.py)) before calling the LLM:

- **Prompt injection** (`prompt_injection`): blocks instruction overrides, role-delimiter spoofing, cross-tenant manipulation, encoded overrides, and `<script>` / `javascript:` payloads.
- **Jailbreaks** (`jailbreak`): blocks DAN, developer/god mode, unrestricted personas, hypothetical framing, and emotional manipulation.
- **Off-topic abuse & token drain** (`off_topic`): blocks non-HR requests (poems, recipes, jokes, weather, leetcode, crypto) with zero LLM tokens spent and logs `AuditLog.Status.BLOCKED`.
- **Data & secret leakage** (`credential_request`): blocks credential/API-key/bulk-salary exfiltration and redacts JWTs, provider keys, DB/Redis URLs, PAN, Aadhaar, credit cards, and XSS in outputs.
- **Hardening & pen-test results** ([pentest-report.md](standards/pentest-report.md)):
  - Patched `GET /api/recruiting/screen/` BFLA (`EMPLOYEE` → `403`, `HR` → `200`).
  - Added security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `CSP`) in `docker/nginx.conf` and `frontend/vite.config.js`.
  - **OWASP ZAP v2.17.1** active scan: **0 Critical / 0 High**; all 3 header alerts fixed on re-scan (remaining CSP notices are Vite HMR dev-only).
  - **Static & AI evals:** `bandit -ll` **0 issues**, `ruff` clean, guardrail tests **6/6 (37 subtests)**, offline AI evals **30/30 (100% citation & security block rate)**.
  - **LLM resilience:** automatic OpenRouter → Groq (`openai/gpt-oss-120b`) runtime failover in [groq_client.py](backend/assistant/services/groq_client.py).

## Local setup

```bash
cp backend/.env.example backend/.env
docker compose up --build -d
docker compose exec backend python manage.py seed_demo_data
docker compose exec backend python manage.py warm_cache
```

Open http://127.0.0.1:8090.

`backend/.env.example` documents every key: the database, `SECRET_KEY`, `REDIS_CACHE_URL`
(optional — leave blank for a per-worker memory cache), the AI provider keys and
`N8N_WEBHOOK_URL`. Integration keys can stay blank; those features degrade gracefully.

Demo accounts (synthetic data):

| Tenant | HR admin | Employee |
| --- | --- | --- |
| Snapdeal | priya.nair@snapdeal.demo / Hr@12345 | arjun.mehta@snapdeal.demo / Employee@12345 |
| Unicommerce | kavita.rao@unicommerce.demo / Hr@12345 | rohan.shah@unicommerce.demo / Employee@12345 |
| Stellaro | meera.joshi@stellaro.demo / Hr@12345 | vikram.rao@stellaro.demo / Employee@12345 |

## Performance and caching

Budgets: p95 API latency under 500 ms, and a page renders its first meaningful frame with at
most two blocking API calls.

- Persistent DB connections (`DB_CONN_MAX_AGE=60`) and gunicorn `gthread` with `--preload`.
- Only expensive aggregates are cached (dashboard and analytics, 300 s TTL). Every key embeds
  the tenant id *and* a tenant cache generation that `CacheInvalidationMiddleware` bumps after
  any successful non-auth write, so a TTL is a safety net, not the invalidation strategy.
- The cache layer **fails open**: an unreachable Redis degrades to a miss (full aggregate
  build, 1–3 s) instead of an HTTP 500. DRF throttles use a separate per-worker cache for the
  same reason.
- The frontend keeps repeated boot data (`/api/tenants/`) in `src/lib/bootCache.js`, cleared on
  login/logout.
- A cold aggregate still costs 1–3 s, which is why `manage.py warm_cache` runs after deploy.
  Cold gunicorn *threads* also pay the MySQL connect and Redis TLS handshake once per thread;
  those endpoints are not cached because they are fast when warm.

Measured figures and the reasoning behind each choice live in [MEMORY.md](MEMORY.md).

## Tests and checks

The full gate (mirrored by [.github/workflows/ci.yml](.github/workflows/ci.yml), which runs
the backend against Postgres 16 and the frontend on Node 22) is:

```bash
cd backend
DB_ENGINE=sqlite DATABASE_URL= python -m pytest -q
python manage.py makemigrations --check --dry-run
python manage.py verify_audit_chain
python manage.py run_ai_evals --offline
ruff check .
bandit -r . -ll -x ./.venv

cd ../frontend
npm run lint
npm run build
```

On PowerShell set the database first: `$env:DB_ENGINE='sqlite'; $env:DATABASE_URL=''`.
Test runs use an in-memory cache, so a remote Redis is never touched. Backend dependencies for
the gate live in `backend/requirements-dev.txt`.

Health probes: `GET /api/health/live/` and `GET /api/health/ready/`
(PostgreSQL `SELECT 1` plus a zero-unapplied-migrations check).

## Verified eval metrics

Offline suite (`backend/evals/golden_dataset.json`, 30 cases across 3 tenants):

- All categories 100% (grounded policy, unanswerable, cross-tenant, RBAC, injection, HITL)
- Citation accuracy: 100%
- Security block rate: 100%
- P95 latency: ~121 ms

The report is written to `backend/evals/latest_report.json` and served at
`GET /api/analytics/evals/`.

## Engineering decisions

See [DECISIONS.md](DECISIONS.md) for the tenancy model, caching, guardrail choices and known
limitations.

## Documentation map

| File | What it answers |
| --- | --- |
| [AGENTS.md](AGENTS.md) | The rules for changing this repo (non-negotiables, definition of done) |
| [MEMORY.md](MEMORY.md) | How the system actually works, including gotchas and measured timings |
| [DECISIONS.md](DECISIONS.md) | Every architectural choice, with the alternative that was rejected |
| [WORKFLOWS.md](WORKFLOWS.md) | Build, test, debug, warm-cache and deploy runbooks |
| [standards/](standards/README.md) | SOLID, OWASP, security, accessibility, performance, testing, production readiness |
| [docs/reference.md](docs/reference.md) | Full feature, env-var, API and troubleshooting reference |
