# PeopleOS reference

Full feature, API, environment-variable and troubleshooting guide. The root
[README](../README.md) has the architecture, demo video, local setup and the
definition of done; this file is the detailed reference (it predates the
multi-tenant/PeopleOS rewrite, so treat `MEMORY.md` and `DECISIONS.md` as
authoritative where they differ).

---

## About this build

A complete, working HRMS built with **Django REST Framework** and **React 19**. It covers the
full employee lifecycle: people records, departments and designations, daily attendance,
leave requests and approvals, payroll runs and payslips, recruitment, analytics, and a
tamper-evident audit trail.

Everything in this repository runs out of the box with SQLite and demo data, and it can be
deployed with Docker + MySQL.

---

## Table of contents

- [Feature overview](#feature-overview)
- [Tech stack](#tech-stack)
- [Project structure](#project-structure)
- [Quick start (local)](#quick-start-local)
- [Demo accounts](#demo-accounts)
- [n8n automation](#n8n-automation)
- [Docker deployment](#docker-deployment)
- [Environment variables](#environment-variables)
- [API reference](#api-reference)
- [Roles and permissions](#roles-and-permissions)
- [Payroll rules](#payroll-rules)
- [Testing](#testing)
- [Management commands](#management-commands)
- [Troubleshooting](#troubleshooting)
- [Further reading](#further-reading)

---

## Feature overview

### Authentication and accounts
- Email-based login with JWT access/refresh tokens (SimpleJWT).
- Public self-registration (creates an `EMPLOYEE` account plus an employee profile).
- Automatic token refresh in the React client with request replay.
- Profile page, password change, avatar and contact details.
- Role model: `ADMIN`, `HR`, `MANAGER`, `EMPLOYEE`.

### Dashboard
- Headcount, active/probation/on-leave counts, department count, monthly payroll cost.
- Today's attendance: present, late, absent, on leave, not marked, attendance rate.
- Pending actions: leave requests, open jobs, applications in progress.
- 30-day attendance trend and headcount-by-department charts.
- Upcoming birthdays, recent audit activity, and a personal "my day" card.

### Employees and organisation
- Full employee directory with search, department/status/type filters and pagination.
- Create employees together with their login account (HR/Admin only).
- Employee profile: job, manager, salary, bank details, emergency contact, tenure.
- Departments with heads and headcount; designations with salary bands and validation.
- Employee statistics endpoint for directory summaries.

### Attendance
- One-tap check-in/check-out with automatic worked hours, overtime and late detection.
- Date/employee/department/status filters and full-text search.
- Monthly summary: total hours, overtime, average hours, late count, status breakdown, daily series.
- Bulk marking for a date (HR/Admin) for absences, holidays, WFH, etc.
- Managers see their own records plus direct reports; employees see only their own.

### Leave management
- Six leave types (casual, sick, earned, unpaid, maternity, paternity).
- Employees raise their own requests; HR/managers approve or reject with comments.
- Overlapping-request validation and automatic date normalisation.
- Approving leave writes `LEAVE` attendance rows for every day in the range.
- Per-type balance endpoint with quotas, used days and remaining days.

### Payroll
- Salary structures with basic, HRA, conveyance, medical, special allowance, PF %, tax %.
- One-click default structure generation from base salary.
- Monthly payroll runs with draft ΓåÆ processed ΓåÆ published lifecycle.
- Payslips calculated from salary structure (or a 50/20/30 fallback) and attendance:
  loss of pay, overtime at 1.5├ù, PF, tax, professional tax.
- Publish marks all payslips as paid; only drafts can be deleted.
- Employees can only see their own payslips; HR sees everything.

### Recruitment
- Job postings with department, location, remote flag, salary and experience ranges.
- Public careers endpoint (no authentication) listing open roles.
- Candidate applications with unique job+email constraint.
- Kanban-style stages: APPLIED ΓåÆ SCREENING ΓåÆ INTERVIEW ΓåÆ OFFER ΓåÆ HIRED / REJECTED.
- Move stage, schedule interviews, star ratings, pipeline and stats endpoints.

### AI assistant (Natt AI)
- Private per-user chat threads (`Conversation`/`Message`) backed by OpenRouter
  (Muse Ember 1.1 by default) with Groq as fallback.
- Role-scoped tools: the assistant can only query or change data the signed-in role may see
  (an employee cannot list team leave; a manager cannot read payroll; HR/Admin can).
  Admin can use every tool; managers see only their direct reports; employees see only
  their own records plus company information shared with everyone.
- **Deterministic verifier** (`assistant/services/verifier.py`) ΓÇö the LLM is never trusted:
  1. *Input gate:* prompt-injection and credential-exfiltration attempts are blocked before
     the model is called.
  2. *Tool-call gate:* role check, argument allowlist (the model cannot smuggle `user_id`,
     `role` or salary fields), a write-intent check (a read question can never trigger a
     write), and a row-scope re-check for `employee_code` tools.
  3. *Output gate:* secrets (tokens, keys, PAN, Aadhaar) are redacted, and answers mentioning
     emails/employee codes that no permitted tool returned this turn are blocked.
  Sensitive fields (bank, PAN, passwords, tokens) are also stripped before any data is sent
  to the model provider, and every tool call ΓÇö allowed or blocked ΓÇö is written to the audit log.
- Company information shared with all employees: `get_company_info` (company name,
  departments with headcounts, open roles, today's present/on-leave counts, leave quotas,
  work policy ΓÇö aggregates only, no personal data) and `get_company_leave_info` (who is on
  approved leave today: name, department and dates only ΓÇö no leave type or reason).
- Can answer HR questions and perform actions: apply for leave, approve/reject team leave,
  check in/out, mark attendance, read payslips and payroll summaries.
- Long threads are compacted into a rolling summary; threads idle for
  `NATT_AI_RETENTION_DAYS` (default 30) are pruned per account.
- Gracefully disabled (503) until `GROQ_API_KEY` is set.

### Automation (n8n)
- **Outbound:** domain events are POSTed to `N8N_WEBHOOK_URL` (HMAC-signed when
  `N8N_WEBHOOK_SECRET` is set): `leave.requested/approved/rejected/cancelled`,
  `payroll.generated/published`, `attendance.checked_in/checked_out/bulk_marked`,
  `job.application_received/stage_changed`, `employee.created`, `user.registered`.
  Emission never breaks the request that triggered it and is a no-op when unset.
- **Inbound:** `POST /api/integrations/n8n/` with the shared secret (no user JWT
  needed) supports `ping`, `missing_attendance`, `bulk_mark_attendance`,
  `dashboard_summary` ΓÇö e.g. a scheduled n8n workflow that reminds HR who hasn't
  checked in, or auto-marks absences.
- Importable templates live in `n8n/workflows/` (`hrms-events.json`,
  `hrms-daily-attendance-reminder.json`); replace the placeholder notify URL and
  webhook secret, then activate. See [n8n automation](#n8n-automation).

### Reports and audit
- Dashboard aggregation, attendance trend, headcount, payroll trend, department cost.
- Audit log for every create/update/delete and domain action (approve, generate, publish).
- Audit records capture actor, action, model, object id, description, metadata, IP, user agent.
- Request middleware records mutations automatically.

---

## Tech stack

| Layer | Technology |
| --- | --- |
| Backend | Python 3.12+, Django 6.0, Django REST Framework 3.18 |
| Auth | `djangorestframework-simplejwt` (Bearer tokens) |
| API extras | `django-filter`, `django-cors-headers`, pagination, throttling |
| Database | MySQL 8 (SQLite fallback for quick local runs) |
| Frontend | React 19, Vite 8, React Router 7 |
| Styling | Tailwind CSS v4 (`@tailwindcss/vite`) |
| HTTP | Axios with JWT refresh interceptor |
| Server | Gunicorn (container), Nginx (static + reverse proxy) |
| AI assistant | OpenRouter (Muse Ember 1.1) / Groq fallback ΓÇö "Natt AI" chat with role-scoped tools |
| Automation | n8n (webhook events out, secret-authenticated webhook in) |
| API docs | `drf-spectacular` OpenAPI at `/api/schema/` + Swagger at `/api/docs/` |
| Tests | Django `APITestCase` ΓÇö 117 tests covering all apps |

---

## Project structure

```
HRMS/
Γö£ΓöÇΓöÇ backend/
Γöé   Γö£ΓöÇΓöÇ accounts/            # custom User, JWT auth, registration, profile
Γöé   Γö£ΓöÇΓöÇ employees/           # Department, Designation, Employee + seed_demo
Γöé   Γö£ΓöÇΓöÇ attendence/          # Attendance, LeaveRequest (folder name kept as-is)
Γöé   Γö£ΓöÇΓöÇ payroll/             # SalaryStructure, PayrollRun, Payslip, services.py
Γöé   Γö£ΓöÇΓöÇ jobs/                # JobPosting, JobApplication
Γöé   Γö£ΓöÇΓöÇ audits/              # AuditLog model, middleware, utils.log_action
Γöé   Γö£ΓöÇΓöÇ assistant/           # Natt AI (Groq) conversations, agent, tools
Γöé   Γö£ΓöÇΓöÇ integrations/        # n8n outbound events + inbound webhook
Γöé   Γö£ΓöÇΓöÇ report/              # dashboard and analytics APIViews
Γöé   Γö£ΓöÇΓöÇ config/              # settings, urls, permissions, pagination
Γöé   Γö£ΓöÇΓöÇ requirements.txt
Γöé   ΓööΓöÇΓöÇ manage.py
Γö£ΓöÇΓöÇ frontend/
Γöé   Γö£ΓöÇΓöÇ src/
Γöé   Γöé   Γö£ΓöÇΓöÇ api/             # axios client + one module per domain
Γöé   Γöé   Γö£ΓöÇΓöÇ components/      # Layout, ProtectedRoute, Icon, UI primitives, Toast
Γöé   Γöé   Γö£ΓöÇΓöÇ context/         # AuthContext
Γöé   Γöé   Γö£ΓöÇΓöÇ lib/             # formatting helpers
Γöé   Γöé   ΓööΓöÇΓöÇ pages/           # Dashboard, Employees, Attendance, Leaves, Payroll, ...
Γöé   ΓööΓöÇΓöÇ vite.config.js       # dev proxy to Django
Γö£ΓöÇΓöÇ docker/
Γöé   Γö£ΓöÇΓöÇ Dockerfile.backend
Γöé   Γö£ΓöÇΓöÇ Dockerfile.frontend
Γöé   Γö£ΓöÇΓöÇ entrypoint.sh
Γöé   ΓööΓöÇΓöÇ nginx.conf
Γö£ΓöÇΓöÇ n8n/workflows/           # importable n8n workflow templates
Γö£ΓöÇΓöÇ docker-compose.yml
Γö£ΓöÇΓöÇ decision.md              # architecture decision records
ΓööΓöÇΓöÇ decision-flow.md         # Mermaid flows and role matrix
```

> The attendance app folder is spelled `attendence` (legacy name). The app label, imports and
> API routes are consistent, so this is purely cosmetic.

---

## Quick start (local)

### Prerequisites
- Python **3.12+**
- Node.js **20.19+** or **22.12+** (Vite 8 requirement)
- npm
- MySQL **8.0+** (the Docker stack runs its own MySQL 8 container)

### Database (MySQL)

Create the database and a least-privilege application user once:

```sql
CREATE DATABASE IF NOT EXISTS hrms
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'hrms'@'localhost' IDENTIFIED BY 'change-me';
CREATE USER IF NOT EXISTS 'hrms'@'127.0.0.1' IDENTIFIED BY 'change-me';
GRANT ALL PRIVILEGES ON hrms.* TO 'hrms'@'localhost';
GRANT ALL PRIVILEGES ON hrms.* TO 'hrms'@'127.0.0.1';
FLUSH PRIVILEGES;
```

Then set `DB_ENGINE=mysql`, `DB_NAME=hrms`, `DB_USER=hrms`,
`DB_PASSWORD=change-me`, `DB_HOST=127.0.0.1` and `DB_PORT` (3306 by default;
this workstation runs MySQL on **3307** because another container owns 3306) in
`backend/.env`. `DATABASE_URL=mysql://user:pass@host:port/db` is also supported.

### 1. Backend

PowerShell:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py seed_demo --flush
python manage.py runserver 127.0.0.1:8000
```

macOS / Linux:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_demo --flush
python manage.py runserver 127.0.0.1:8000
```

API health check: <http://127.0.0.1:8000/api/health/> ΓåÆ `{"status": "ok", ...}`.
Django admin: <http://127.0.0.1:8000/admin/>.

### 2. Frontend

In a second terminal:

```powershell
cd frontend
npm install
$env:VITE_PROXY_TARGET='http://127.0.0.1:8000'
npm run dev
```

macOS / Linux:

```bash
cd frontend
npm install
VITE_PROXY_TARGET=http://127.0.0.1:8000 npm run dev
```

Open the URL Vite prints (default <http://localhost:5173>).

### 3. Production build of the frontend

```bash
cd frontend
npm run build     # writes dist/
npm run preview   # serves the production bundle
```

Set `VITE_API_URL` when the API is not served from the same origin:

```bash
VITE_API_URL=https://api.example.com/api npm run build
```

---

## Demo accounts

`python manage.py seed_demo --flush` creates 12 employees, 6 departments, 18 designations,
45 days of weekday attendance history, leave requests, a published payroll run, and a
recruitment pipeline.

| Role | Email | Password |
| --- | --- | --- |
| Admin | `aarav.sharma@acme.test` | `Admin@12345` |
| HR | `priya.nair@acme.test` | `Employee@12345` |
| Manager | `rohan.mehta@acme.test` | `Employee@12345` |
| Employee | `kabir.singh@acme.test` | `Employee@12345` |

> Change these credentials before exposing the app publicly.

---

## n8n automation

The Compose stack includes an `n8n` service on port **5678**
(`http://localhost:5678`). The backend posts events to
`http://n8n:5678/webhook/hrms-events` inside the Docker network.

1. Set a shared secret: `N8N_WEBHOOK_SECRET=<long-random>` (and
   `N8N_ENCRYPTION_KEY` for n8n itself) in the environment / `.env`.
2. `docker compose up --build -d`, open `http://localhost:5678`, create the
   owner account.
3. Import `n8n/workflows/hrms-events.json` (Workflows ΓåÆ Import from File),
   replace the placeholder notify URL in the **Notify Channel** node with your
   Slack/Teams/email webhook, and **Activate** the workflow. The webhook path
   must stay `hrms-events` (n8n allows only one active webhook per path).
4. Optionally import `hrms-daily-attendance-reminder.json`: set the
   `X-HRMS-Webhook-Secret` header value to your secret and a notify URL.
   It runs weekdays at 09:30, asks HRMS who hasn't checked in, and notifies
   only when someone is missing.
5. Verify: approve a leave request in HRMS and watch the n8n execution log.

Local (non-Docker) n8n: run n8n yourself and set
`N8N_WEBHOOK_URL=http://localhost:5678/webhook/hrms-events` in `backend/.env`.

## Docker deployment

The compose stack runs MySQL 8, Django (Gunicorn), the built React app behind
Nginx, and n8n automation on port 5678 (see [n8n automation](#n8n-automation)).
Nginx proxies `/api`, `/admin`, `/static` and `/media` to the backend and serves the SPA
with history fallback.

```bash
# optional overrides
export SECRET_KEY="a-long-random-string"
export DEBUG=False
export WEB_PORT=8080
export SEED_DEMO=true
export SEED_DEMO_FLUSH=true

docker compose up --build -d
docker compose logs -f backend
```

Open <http://localhost:8080>. On first start the entrypoint waits for MySQL, runs
migrations and `collectstatic`, then seeds demo data when `SEED_DEMO=true`.

Common commands:

```bash
docker compose ps
docker compose exec backend python manage.py createsuperuser
docker compose exec backend python manage.py seed_demo --flush
docker compose down            # keep data volumes
docker compose down -v         # delete database and uploads
```

Build the images individually if needed:

```bash
docker build -f docker/Dockerfile.backend -t hrms-backend .
docker build -f docker/Dockerfile.frontend -t hrms-frontend .
```

> Docker Desktop (or another daemon) must be running before building. `docker compose config`
> validates the compose file without a daemon.

---

## Environment variables

Backend (`backend/.env`, see `backend/.env.example`):

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | dev key | Django cryptographic signing key |
| `DEBUG` | `True` | Debug mode (use `False` in production) |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1,testserver` | Comma-separated hostnames |
| `DB_ENGINE` | `mysql` | `mysql` (recommended), `postgres`, or `sqlite` |
| `SQLITE_NAME` | `db.sqlite3` | SQLite file name |
| `DB_NAME` / `DB_USER` / `DB_PASSWORD` | `hrms` | MySQL database and least-privilege app user |
| `DB_HOST` / `DB_PORT` | `127.0.0.1` / `3307` | MySQL location (3306 in Docker) |
| `ACCESS_TOKEN_MINUTES` | `120` | JWT access token lifetime |
| `REFRESH_TOKEN_DAYS` | `7` | JWT refresh token lifetime |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173,...` | Allowed browser origins |
| `TIME_ZONE` | `Asia/Kolkata` | Local timezone for attendance |
| `COMPANY_NAME` | `Acme Corp` | Name shown in the UI/API |
| `WORK_START_HOUR` | `9` | Start of the working day |
| `WORK_END_HOUR` | `18` | End of the working day |
| `LATE_GRACE_MINUTES` | `15` | Minutes after start before "late" |
| `STANDARD_WORK_HOURS` | `8` | Hours before overtime starts |
| `OVERTIME_MULTIPLIER` | `1.5` | Overtime pay multiplier |
| `ANNUAL_LEAVE_QUOTA` | `24` | Default annual leave quota |
| `LOG_LEVEL` | `INFO` | Root logger level |
| `N8N_WEBHOOK_URL` | *(empty = disabled)* | n8n webhook receiving HRMS events |
| `N8N_WEBHOOK_SECRET` | *(empty)* | Shared secret: signs outbound events, authenticates inbound calls |
| `N8N_TIMEOUT` | `5` | Seconds to wait for n8n to accept an event |
| `OPENROUTER_API_KEY` | *(empty = fall back to Groq)* | Natt AI (OpenRouter) API key ΓÇö preferred provider |
| `OPENROUTER_MODEL` | `meta/muse-ember-1.1:free` | OpenRouter model used for Natt AI |
| `GROQ_API_KEY` | *(empty = assistant disabled if no OpenRouter key)* | Natt AI (Groq) fallback API key |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq model used for Natt AI |
| `NATT_AI_RETENTION_DAYS` | `30` | Days of inactivity before a chat thread is pruned |
| `NATT_AI_RATE` | `120/hour` | Per-user chat request throttle |

Frontend (`frontend/.env`, all optional):

| Variable | Default | Purpose |
| --- | --- | --- |
| `VITE_API_URL` | `/api` | API base URL baked into the build |
| `VITE_PROXY_TARGET` | `http://127.0.0.1:8000` | Dev server proxy target |
| `PORT` | `5173` | Vite dev server port |

---

## API reference

Base URL: `/api/`. All endpoints require `Authorization: Bearer <access>` unless marked
**public**. List endpoints are paginated (`count`, `next`, `previous`, `results`), support
`?search=`, `?ordering=` and domain filters, and return `20` rows per page.

### Auth and users

| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/auth/login/` | Public. Returns `access`, `refresh`, `user` |
| `POST` | `/auth/refresh/` | Public. Rotates the refresh token (old one blacklisted) |
| `POST` | `/auth/logout/` | Blacklists the refresh token (server-side revocation) |
| `POST` | `/auth/register/` | Public. Creates an employee account |
| `GET` | `/auth/me/` | Current user profile |
| `PATCH` | `/auth/me/` | Update own profile |
| `POST` | `/auth/change-password/` | Change password |
| `GET/POST` | `/users/` | Admin only. List/create users |
| `GET/PATCH/DELETE` | `/users/{id}/` | Admin only |

### Employees and organisation

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET/POST` | `/employees/` | Directory; create also creates the login |
| `GET/PATCH/DELETE` | `/employees/{id}/` | Employee detail |
| `GET` | `/employees/me/` | Current user's employee record |
| `GET` | `/employees/stats/` | Headcount totals and breakdowns |
| `GET/POST` | `/departments/` | Departments (write: HR/Admin) |
| `GET/POST` | `/designations/` | Designations and salary bands |
| `GET` | `/departments/{id}/` | Department detail |

### Attendance

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET/POST` | `/attendance/` | Records; filters `status`, `employee`, `date__gte`, `date__lte`, `employee__department` |
| `GET` | `/attendance/today/` | Today's record for the current user |
| `POST` | `/attendance/check_in/` | Check in for today |
| `POST` | `/attendance/check_out/` | Check out for today |
| `GET` | `/attendance/summary/` | Monthly aggregates (`?month=&year=`) |
| `POST` | `/attendance/bulk_mark/` | HR/Admin: mark a date for employees |

### Leave

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET/POST` | `/leaves/` | Requests; filters `status`, `leave_type`, `employee` |
| `POST` | `/leaves/{id}/decide/` | Approve/reject (manager or above) |
| `GET` | `/leaves/balance/` | Per-type quota, used and remaining |

### Payroll

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET/POST` | `/salary-structures/` | HR/Admin salary structures |
| `POST` | `/salary-structures/bulk_create_default/` | Create defaults from base salary |
| `GET/POST` | `/payroll-runs/` | HR/Admin monthly runs |
| `POST` | `/payroll-runs/{id}/generate/` | Calculate payslips |
| `POST` | `/payroll-runs/{id}/publish/` | Publish and mark payslips paid |
| `GET` | `/payroll-runs/{id}/payslips/` | Payslips for a run |
| `GET` | `/payroll-runs/latest/` | Most recent run |
| `GET` | `/payslips/` | Scoped payslip list (`?year=&month=`) |
| `GET` | `/payslips/mine/` | Current user's payslips |
| `GET` | `/payslips/stats/` | Gross/net totals and averages |
| `POST` | `/payslips/{id}/mark_paid/` | HR/Admin |

### Recruitment

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET/POST` | `/jobs/` | Job postings |
| `GET` | `/jobs/public/` | **Public** open roles |
| `GET` | `/jobs/{id}/applications/` | Applications for a job |
| `GET` | `/jobs/stats/` | Jobs and pipeline summary |
| `GET/POST` | `/applications/` | Candidate applications |
| `POST` | `/applications/{id}/move_stage/` | Move stage (optional note) |
| `POST` | `/applications/{id}/schedule_interview/` | Set interview date + stage |
| `GET` | `/applications/pipeline/` | Applications grouped by stage |

### Reports and audit

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/reports/dashboard/` | Full dashboard payload |
| `GET` | `/reports/attendance-trend/` | Daily attendance series (`?days=30`) |
| `GET` | `/reports/headcount/` | Headcount, joiners/leavers, breakdowns |
| `GET` | `/reports/payroll-trend/` | Payroll run history |
| `GET` | `/reports/department-cost/` | Headcount and cost by department |
| `GET` | `/audit-logs/` | Audit trail (HR/Admin) |
| `GET` | `/health/` | **Public** health check |
| `GET` | `/schema/` | OpenAPI 3 schema (drf-spectacular) |
| `GET` | `/docs/` | Swagger UI |

### n8n integration

| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/integrations/n8n/` | Inbound webhook (secret/HMAC auth). Actions: `ping`, `missing_attendance`, `bulk_mark_attendance`, `dashboard_summary` |

Outbound events are delivered to `N8N_WEBHOOK_URL` with headers
`X-HRMS-Event: <event>` and `X-HRMS-Signature: sha256=<hmac>` (when a secret is set).
Inbound calls authenticate with `X-HRMS-Webhook-Secret` or the same HMAC signature
over the raw body. Both directions are disabled until configured.

### Example requests

```bash
# Login
curl -X POST http://127.0.0.1:8000/api/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email":"kabir.singh@acme.test","password":"Employee@12345"}'

# Check in
curl -X POST http://127.0.0.1:8000/api/attendance/check_in/ \
  -H "Authorization: Bearer $ACCESS"

# Generate payroll
curl -X POST http://127.0.0.1:8000/api/payroll-runs/1/generate/ \
  -H "Authorization: Bearer $ACCESS"
```

---

## Roles and permissions

| Capability | Admin | HR | Manager | Employee |
| --- | :-: | :-: | :-: | :-: |
| Dashboard / own profile | Γ£à | Γ£à | Γ£à | Γ£à |
| View employee directory | Γ£à | Γ£à | Γ£à | Γ£à |
| Create/edit/delete employees | Γ£à | Γ£à | ΓÇö | ΓÇö |
| Departments and designations | Γ£à | Γ£à | read | read |
| Check in / out, own attendance | Γ£à | Γ£à | Γ£à | Γ£à |
| View team attendance | Γ£à | Γ£à | direct reports | own |
| Bulk mark attendance | Γ£à | Γ£à | ΓÇö | ΓÇö |
| Raise leave | Γ£à | Γ£à | Γ£à | Γ£à |
| Approve/reject leave | Γ£à | Γ£à | Γ£à (scoped) | ΓÇö |
| Salary structures, payroll runs | Γ£à | Γ£à | ΓÇö | ΓÇö |
| View payslips | Γ£à | Γ£à | team | own |
| Job postings and candidates | Γ£à | Γ£à | Γ£à | read |
| Reports | Γ£à | Γ£à | Γ£à | ΓÇö |
| Audit trail | Γ£à | Γ£à | ΓÇö | ΓÇö |
| User administration | Γ£à | ΓÇö | ΓÇö | ΓÇö |

Backend enforcement lives in `config/permissions.py` plus per-view queryset scoping. Frontend
guards (`ProtectedRoute`, sidebar filtering) are for UX only ΓÇö every rule is also enforced by
the API.

---

## Payroll rules

For each active/probation employee in a run:

1. **Components** come from `SalaryStructure` when the monthly gross is greater than zero,
   otherwise from a **50% basic / 20% HRA / 30% allowances** split of `base_salary`.
2. **Working days** are weekdays (MonΓÇôFri) in the run's month.
3. **Present days** count `PRESENT`, `LATE`, `WFH`, `LEAVE` and half of `HALF_DAY`.
4. **Loss of pay (LOP)** = working days ΓêÆ present days (never below zero).
5. **Overtime** = total overtime hours ├ù hourly rate ├ù `OVERTIME_MULTIPLIER`, where the
   hourly rate is monthly gross ├╖ (working days ├ù 8).
6. **Deductions** = PF (% of basic) + tax (% of monthly gross) + professional tax + LOP amount.
7. **Net pay** = gross + overtime ΓêÆ deductions, floored at **zero** so a full month of absence
   can never produce a negative payslip.

Runs move `DRAFT ΓåÆ PROCESSED` on generate and `PROCESSED ΓåÆ PUBLISHED` on publish. Published
payslips are marked `PAID`; only draft runs may be deleted.

---

## Testing

```bash
cd backend
python manage.py test              # 98 tests
python manage.py test payroll      # one app
python manage.py test -v 2         # verbose
```

Coverage includes:

- `accounts` ΓÇö login, refresh, registration, password change, role restrictions.
- `employees` ΓÇö employee profile auto-creation, HR-only creation, directory scoping, stats,
  department/designation CRUD and salary-band validation.
- `attendence` ΓÇö check-in/out rules, late handling, today/summary endpoints, team scoping,
  bulk marking, leave creation/overlap/approval and attendance sync, balances.
- `payroll` ΓÇö working-day maths, component fallback, overtime/half-day handling, payslip
  amounts, negative-net guard, run lifecycle, scoping, salary structures, reports.
- `jobs` ΓÇö posting validation, public endpoint, duplicate applications, stage moves,
  interview scheduling, pipeline.
- `assistant` ΓÇö status endpoint, unconfigured-chat 503, conversation privacy, role-scoped
  tools, company-info sharing, and the deterministic verifier (injection blocking,
  argument allowlist, write-intent, output PII blocking).
- `integrations` ΓÇö n8n event signing/delivery/failure-swallowing, inbound webhook
  auth and actions, workflow-template validity.
- Leave cancellation of approved requests reverts `LEAVE` attendance rows;
  logout blacklists the refresh token.

Frontend checks:

```bash
cd frontend
npm run lint      # oxlint
npm run build     # production build
```

---

## Management commands

```bash
python manage.py seed_demo                 # idempotent demo data
python manage.py seed_demo --flush         # wipe HRMS data, then reseed
python manage.py seed_demo --days 90       # longer attendance history
python manage.py createsuperuser           # Django admin account
python manage.py makemigrations            # after model changes
python manage.py migrate
python manage.py collectstatic             # production static files
```

---

## Troubleshooting

**Port 8000 is blocked or already in use.**
Run the API on another port and point the frontend at it:

```powershell
python manage.py runserver 127.0.0.1:8001
$env:VITE_PROXY_TARGET='http://127.0.0.1:8001'
npm run dev
```

**Frontend opens but API calls fail with 404/ECONNREFUSED.**
Check `VITE_PROXY_TARGET`, restart Vite after changing it, and confirm
`http://127.0.0.1:<port>/api/health/` responds.

**Browser shows CORS errors.**
Add the frontend origin (including port) to `CORS_ALLOWED_ORIGINS` in `backend/.env` and
restart Django.

**`localhost` works but `127.0.0.1` does not (or vice versa).**
Vite may bind to IPv6 only. Use the exact URL printed by Vite, or set
`server.host` in `vite.config.js`.

**Login says "No active account found".**
Use the email address, not the username. Re-run `seed_demo --flush` if you changed data and
forgot the demo passwords.

**Attendance shows the wrong day.**
Set `TIME_ZONE` to your local zone; attendance uses `timezone.localdate()` and late
detection uses local time.

**Docker build fails with "cannot connect to the Docker daemon".**
Start Docker Desktop and re-run `docker compose up --build`.

---

## Further reading

- [`decision.md`](decision.md) ΓÇö architecture decision records and trade-offs.
- [`decision-flow.md`](decision-flow.md) ΓÇö end-to-end flows, role matrix and ER diagram (Mermaid).
- [`backend/.env.example`](backend/.env.example) ΓÇö backend configuration template.
- [`frontend/.env.example`](frontend/.env.example) ΓÇö frontend configuration template.