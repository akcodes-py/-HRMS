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

The cut is reproducible: `brag-output-2026-12-14-195428/work/compose_scenes.py` →
`assemble_v4.py` → `bake_poster.py`, published as `brag-output/brag.mp4` and
`brag-output/brag.jpg`. See [brag-output/brag-plan.md](brag-output/brag-plan.md).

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

## Local setup

```bash
cp backend/.env.example backend/.env
docker compose up --build -d
docker compose exec backend python manage.py seed_demo_data
```

Open http://127.0.0.1:8090.

Demo accounts (synthetic data):

| Tenant | HR admin | Employee |
| --- | --- | --- |
| Snapdeal | priya.nair@snapdeal.demo / Hr@12345 | arjun.mehta@snapdeal.demo / Employee@12345 |
| Unicommerce | kavita.rao@unicommerce.demo / Hr@12345 | rohan.shah@unicommerce.demo / Employee@12345 |
| Stellaro | meera.joshi@stellaro.demo / Hr@12345 | vikram.rao@stellaro.demo / Employee@12345 |

## Tests and checks

```bash
cd backend
DB_ENGINE=sqlite DATABASE_URL= python manage.py test
python manage.py verify_audit_chain
python manage.py run_ai_evals --offline
ruff check .
bandit -r . -ll

cd ../frontend
npm run lint
npm run build
```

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
