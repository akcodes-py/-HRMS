# Architecture decisions

This document records the significant technical decisions behind the HRMS, why they were
made, and what they cost. It is written as a lightweight set of ADRs (Architecture Decision
Records) so future changes can be made with the original constraints in view.

**Status legend:** Accepted · Superseded · Proposed

---

## ADR-001 — Single repository with separate backend and frontend

**Status:** Accepted

**Context.** The project is a full-stack HRMS with a Django API and a React SPA. The two
halves have different toolchains, dependency managers and deployment targets.

**Decision.** Keep both applications in one repository (`backend/`, `frontend/`) with a shared
root for Docker assets and documentation. Backend and frontend remain independently runnable
and independently deployable.

**Consequences.**
- One clone gives a complete working system; onboarding and CI are simple.
- Paths in Dockerfiles and docs are stable (`backend/...`, `frontend/...`).
- No shared type generation between Python and JavaScript; the API contract is documented in
  the README instead. A future OpenAPI schema export would remove this gap.

---

## ADR-002 — Django + Django REST Framework for the API

**Status:** Accepted

**Context.** The domain is relational (employees, departments, attendance, payroll,
applications) with heavy filtering, permissions and admin needs.

**Decision.** Use Django 6 with DRF, `django-filter`, SimpleJWT and a conventional
app-per-domain layout. Keep business logic in services or models, not in views.

**Consequences.**
- Batteries included: ORM, migrations, admin, validation, auth, testing.
- DRF viewsets give consistent CRUD, pagination and filtering with little code.
- Django's synchronous request model is fine at HRMS scale; heavy payroll runs can later move
  to a background worker without rewriting the domain layer.

**Alternatives considered.** FastAPI + SQLAlchemy (more assembly required for admin/auth),
Node/NestJS (would duplicate language tooling with the frontend but lose Django admin).

---

## ADR-003 — Custom user model with email login and an explicit role field

**Status:** Accepted

**Context.** HRMS access is role-driven (`ADMIN`, `HR`, `MANAGER`, `EMPLOYEE`), and users log
in with an email address. The default Django user is username-first and has no HR roles.

**Decision.** Define `accounts.User(AbstractUser)` with:
- `email` unique and `USERNAME_FIELD = "email"`;
- a `role` choice field;
- convenience properties `is_admin`, `is_hr`, `is_manager`, `can_manage_people`;
- a custom manager that lowercases email addresses.

**Consequences.**
- One identity row holds authentication *and* HR role, so permission checks are direct.
- Email changes require care because it is the login identifier.
- Django's `is_superuser` is treated as admin, so `createsuperuser` always yields full access.
- Starting with a custom user avoids the painful mid-project `AUTH_USER_MODEL` migration.

**Alternatives considered.** Django `Group`/`Permission` (more flexible but overkill and
harder to query in the UI), separate `Profile.role` (extra join and split identity).

---

## ADR-004 — JWT access/refresh tokens instead of session cookies

**Status:** Accepted

**Context.** The React SPA is served from a different origin during development (Vite proxy or
CORS), and the API should be usable by future mobile clients.

**Decision.** Use `djangorestframework-simplejwt` with:
- 120-minute access tokens, 7-day refresh tokens (configurable);
- refresh rotation enabled;
- a single Axios interceptor that refreshes on `401`, queues concurrent requests, replays the
  original request, and logs out on refresh failure.

**Consequences.**
- Stateless API, no CSRF token plumbing for normal API calls, works across origins.
- Tokens live in `localStorage`, which is readable by JavaScript; a strict CSP and short access
  lifetime reduce the blast radius. For higher security, move refresh tokens to
  `HttpOnly` cookies and enable SimpleJWT's blacklist app.
- Logout is client-side only (tokens are discarded); server-side revocation requires the
  blacklist app.

**Alternatives considered.** Session auth + CSRF (safe but awkward across origins and mobile),
OAuth2/OIDC via an external IdP (better for enterprise SSO, too heavy for this scope).

---

## ADR-005 — One Django app per business domain

**Status:** Accepted

**Context.** A single `core` app would mix unrelated models and permissions.

**Decision.** Split into `accounts`, `employees`, `attendence`, `payroll`, `jobs`, `audits`
and `report`. Each app owns its models, serializers, views, URLs and tests. Cross-cutting
pieces live in `config/` (`permissions.py`, `pagination.py`, settings).

**Consequences.**
- Clear ownership and small, testable modules.
- Cross-app imports exist in a few places (payroll reads attendance and employees; reports
  read everything). These are one-directional and deliberate.
- App names appear in router basenames and URL names (`payroll-run`, `salary-structure`), which
  the frontend relies on.

---

## ADR-006 — Keep the misspelled `attendence` app folder

**Status:** Accepted

**Context.** The original scaffold used `attendence` (with an "e"), and the app label, imports,
migration history and URL includes all referenced it. The broken `configs/` package also
referenced `config.settings`.

**Decision.** Rename `backend/configs/` to `backend/config/` because every reference already
pointed at `config`. Leave `attendence/` untouched: the folder, app label and imports are
mutually consistent, so renaming adds risk without user-visible benefit.

**Consequences.**
- No churn in migrations or imports for attendance.
- New contributors may be surprised by the spelling; the README calls it out explicitly.
- If a rename is ever desired, it should be done as a dedicated change that updates the app
  label, `apps.py`, `INSTALLED_APPS`, migrations and imports together.

---

## ADR-007 — Employee profiles are created by a signal, except for admins

**Status:** Accepted

**Context.** Most users are employees, and a user without an employee record breaks attendance,
leave, payroll and profile screens. Administrators, however, are often system operators who
are not on payroll.

**Decision.** A `post_save` signal on `User` creates an `Employee` for every non-admin user
(including HR, managers and self-registered users). `employees/signals.py` also assigns the
next `EMP####` identifier. Admin users may still be given an employee record explicitly.

**Consequences.**
- Self-registration and HR-created logins are immediately usable.
- Seed data and tests can rely on `user.employee` for non-admins.
- Deleting an employee does not delete the user (cascade goes user → employee); the signal only
  fires on user creation, so an employee record is not recreated automatically.
- The `Employee.employee_id` allocator is app-level and not perfectly race-safe under high
  concurrency; a database sequence would be safer at scale.

---

## ADR-008 — One attendance row per employee per day

**Status:** Accepted

**Context.** Attendance needs to support check-in/out, manual HR corrections, leave marking and
payroll aggregation.

**Decision.** `Attendance` has `unique_together = ("employee", "date")`. Check-in/out operate on
today's row via `get_or_create`. Derived fields (`worked_hours`, `overtime_hours`, `is_late`,
`status`) are recomputed by `Attendance.recalculate()` using policy values from
`settings.HRMS`.

**Consequences.**
- Aggregation and payroll are simple (`Sum`, `Count`) and duplicate rows are impossible.
- Late detection depends on `TIME_ZONE`; an employee checking in from another timezone is
  evaluated in company-local time, which matches office policy.
- Overnight shifts are not modelled; a check-out after midnight would still belong to the
  check-in date's row (or fail uniqueness for the new day). This is acceptable for a standard
  day-shift policy and is a known limitation.

---

## ADR-009 — Approving leave writes attendance rows

**Status:** Accepted

**Context.** Payroll counts paid attendance statuses, and dashboards show who is on leave. If
leave lived only in `LeaveRequest`, every consumer would need to merge two sources and handle
overlaps.

**Decision.** When a leave request is approved, iterate the date range and
`update_or_create` an `Attendance` row with status `LEAVE` and zero worked hours. Rejecting a
request leaves attendance untouched. Approval is idempotent because it can only run on a
pending request and uses `update_or_create`.

**Consequences.**
- One source of truth for "who was paid/available on a date".
- Approval overwrites an existing attendance row for those days, including a check-in. This is
  intentional for HR corrections but should be surfaced in the UI if partial-day leave is added.
- Rejected or cancelled leave that was previously approved does not automatically revert
  attendance; an explicit correction is required. A future improvement is to store the previous
  status and restore it on cancellation.

---

## ADR-010 — Payroll calculation lives in a service module

**Status:** Accepted

**Context.** Payroll maths is the most error-prone part of an HRMS and is needed by the API,
the seed command and future scheduled jobs.

**Decision.** Put calculations in `payroll/services.py` as framework-light functions
(`money`, `working_days_in_month`, `components_for`, `attendance_for`,
`generate_payroll_run`). Views only validate input, call the service and serialize the result.
`payroll/models.py` keeps `Payslip.recalculate()` for line-item totals.

Rules:
- structure components when monthly gross > 0, else 50/20/30 of base salary;
- weekdays are working days;
- `PRESENT`, `LATE`, `WFH`, `LEAVE` count as full days, `HALF_DAY` as 0.5;
- overtime = hours × hourly rate × multiplier;
- LOP = working days − present days;
- net pay is floored at zero.

**Consequences.**
- Reusable and directly unit-testable without HTTP.
- The whole run is wrapped in `transaction.atomic`, so a failure leaves no partial payslips.
- Regeneration is blocked once a run leaves `DRAFT`; correcting payroll means deleting draft
  runs or adding an explicit adjustment flow (not yet implemented).
- Tax is a flat percentage, not progressive slabs. This is a deliberate simplification.

---

## ADR-011 — Centralised role permissions plus queryset scoping

**Status:** Accepted

**Context.** Row-level visibility matters: employees must not read colleagues' payslips or
attendance, while managers need their reports and HR needs everything.

**Decision.** Two layers:
1. **Capability permissions** in `config/permissions.py` (`IsAdmin`, `IsAdminOrHR`,
   `IsManagerOrAbove`, `IsAdminOrHRorReadOnly`, `IsSelfOrAdminOrHR`).
2. **Queryset scoping** in each viewset's `get_queryset()` for row visibility (own records,
   direct reports, or all).

The frontend mirrors the matrix in `ProtectedRoute` and the sidebar, purely for UX.

**Consequences.**
- Permission logic is discoverable in one file, and object-level leaks are blocked at query
  time rather than by serializers.
- Every new viewset must remember to scope its queryset; tests cover the main cases.
- Manager scoping uses `employee__manager=request.user.employee`, so it only sees *direct*
  reports, not the full reporting subtree.

---

## ADR-012 — Audit logging through middleware plus explicit domain events

**Status:** Accepted

**Context.** HR data is sensitive; "who changed this and when" is a core requirement, and
generic CRUD logging alone misses meaningful actions like "payroll published".

**Decision.** `audits.middleware.AuditMiddleware` records mutating API requests (method, path,
status, duration, IP, user agent). Domain code additionally calls
`audits.utils.log_action(...)` with a semantic action (`APPROVE`, `GENERATE`, `REJECT`, ...)
and a human-readable description. The dashboard surfaces the latest entries.

**Consequences.**
- Two complementary records: request-level trace and business-level event.
- Logging failures are swallowed so they can never break the primary operation.
- The audit table is append-only by convention; there is no database-level immutability or
  retention policy. Add periodic archival for long-lived deployments.
- Sensitive request bodies are not stored, avoiding password/token leakage.

---

## ADR-013 — SQLite by default, PostgreSQL by configuration

**Status:** Accepted

**Context.** Reviewers should be able to run the project with zero infrastructure, while
production needs a real database.

**Decision.** `config/settings.py` selects SQLite unless `DB_ENGINE=postgres`, in which case it
reads `DB_*` variables. Docker Compose always uses PostgreSQL 16 with a healthcheck; the backend
entrypoint waits for the database and runs migrations.

**Consequences.**
- `python manage.py runserver` works immediately after `pip install`.
- SQLite has weaker concurrency and no `SELECT ... FOR UPDATE` semantics; payroll is wrapped in
  a transaction but concurrent runs should be prevented at the application level in production.
- `psycopg[binary]` is included in `requirements.txt`, so the same image supports both modes.
- `db.sqlite3` is gitignored; demo data is reproducible through `seed_demo`.

---

## ADR-014 — Reports are dedicated aggregation endpoints

**Status:** Accepted

**Context.** The dashboard needs many small aggregates (headcount, today's attendance, trends,
birthdays, recent audit logs). Composing these from list endpoints in the browser would be
slow and chatty.

**Decision.** Implement `report/views.py` as `APIView`s returning purpose-built payloads:
`DashboardView`, `AttendanceTrendView`, `HeadcountView`, `PayrollTrendView`,
`DepartmentCostView`. Aggregation happens in the database with `Count`, `Sum`, `Avg` and
conditional `Q` filters.

**Consequences.**
- One dashboard request instead of a dozen; the frontend stays simple.
- Payload shape is a contract; changing it requires updating the Dashboard/Reports pages.
- Some values are computed for *all* employees regardless of role (company-wide aggregates).
  This is acceptable for an HR dashboard but should be revisited if managers should see only
  their own team's numbers.

---

## ADR-015 — React 19 + Vite 8 + Tailwind v4 with a small design system

**Status:** Accepted

**Context.** The UI needs to be responsive, role-aware and consistent without adding a heavy
component library.

**Decision.** Use Vite for fast builds, React Router for routing, Tailwind v4 via
`@tailwindcss/vite` for styling, and a small set of local primitives (`ui.jsx`, `Icon.jsx`,
`Toast.jsx`). Theme tokens and component classes live in `index.css`. Pages compose primitives
rather than duplicating markup.

**Consequences.**
- No runtime CSS-in-JS and no component-library lock-in; the bundle stays small.
- Tailwind v4 cannot `@apply` custom component classes, so shared styles are written as plain
  CSS selector lists, and variants are expressed with utility classes in JSX.
- Icons are a hand-rolled SVG set, so adding an icon means editing `Icon.jsx`.
- `oxlint` reports only fast-refresh export warnings for files that export both components and
  helpers; these are non-blocking.

---

## ADR-016 — Axios module per domain with a shared refresh interceptor

**Status:** Accepted

**Context.** Every page needs authenticated calls, consistent error messages, and paginated
list normalisation.

**Decision.** `api/axios.js` owns token storage, the request interceptor and a single-flight
refresh queue. Domain modules (`employeeApi`, `attendanceApi`, `payrollApi`, ...) expose small
functions. `asList()` normalises DRF's paginated and plain responses; `errorMessage()` turns
DRF error objects into readable text. `AuthContext` restores the session from `localStorage`
and verifies it with `/auth/me/`.

**Consequences.**
- Pages never touch tokens or raw URLs.
- Concurrent 401s trigger one refresh request, not a stampede.
- Token storage is client-side; see ADR-004 for the security trade-off.

---

## ADR-017 — Demo data as an idempotent management command

**Status:** Accepted

**Context.** A blank HRMS is hard to evaluate. Manually clicking through the UI to create data
is slow and inconsistent.

**Decision.** `employees/management/commands/seed_demo.py` creates departments, designations,
12 users with roles and reporting lines, salary structures, 45 days of weekday attendance,
leave requests, a published payroll run and a recruitment pipeline. It is idempotent by default
and accepts `--flush` and `--days`. Docker can run it on first boot via `SEED_DEMO`.

**Consequences.**
- Reviewers see a realistic dashboard immediately, with known credentials.
- Demo passwords are intentionally weak and must never be used in production.
- `--flush` deletes users, employees and transactional data; it is destructive by design and is
  never run automatically outside the opt-in container flag.

---

## ADR-018 — API tests across every domain

**Status:** Accepted

**Context.** The project must be demonstrably working, not just compilable.

**Decision.** Use DRF `APITestCase` with `force_authenticate` and `reverse()` so tests exercise
routing, permissions, serializers and services together. Cover happy paths, permission denials,
validation failures, scoping and state transitions. Run against a temporary test database.

**Consequences.**
- 98 tests currently pass (`python manage.py test`, ~2s with the test-only fast password hasher).
- The suite already caught a real defect: `bulk_create_default` multiplied `Decimal` by `float`
  and returned HTTP 500; it now uses `Decimal` factors.
- Tests create their own users, so the employee-profile signal is exercised implicitly.
- Tests are integration-oriented; very small pure functions are still unit-tested directly
  (`working_days_in_month`, `components_for`).

---

## ADR-019 — Multi-stage Docker build with Nginx in front

**Status:** Accepted

**Context.** Production deployment should not require Node or a Python toolchain on the host,
and the SPA needs history fallback plus API proxying on one origin.

**Decision.**
- `docker/Dockerfile.backend`: `python:3.12-slim`, install requirements, run Gunicorn as a
  non-root user, migrate/collectstatic through `entrypoint.sh`.
- `docker/Dockerfile.frontend`: Node build stage → Nginx runtime with `nginx.conf`.
- `docker-compose.yml`: PostgreSQL with healthcheck, backend depending on it, frontend on
  `${WEB_PORT:-8080}`, named volumes for database, media and static.
- `SEED_DEMO` / `SEED_DEMO_FLUSH` control demo seeding in containers.

**Consequences.**
- One origin in production means no CORS configuration for the browser.
- The backend entrypoint performs migrations on every start; with multiple replicas this must
  move to a one-shot migration job to avoid races.
- Static files are collected to a shared volume and proxied; WhiteNoise or object storage would
  remove the Nginx dependency for static assets.
- Docker must be running to build; `docker compose config` can validate the file without it.

---

## ADR-020 — n8n automation via signed outbound events and a secret-authenticated inbound webhook

**Status:** Accepted

**Context.** Notifications and scheduled HR chores (remind who hasn't checked in,
announce payroll, chase new applications) should not be hard-coded into the HRMS.
n8n is the automation layer; it must never hold user credentials.

**Decision.** Two directions, both disabled until configured:
- **Outbound:** `integrations.n8n.emit_event()` POSTs domain events
  (`leave.*`, `payroll.*`, `attendance.*`, `job.*`, `employee.created`,
  `user.registered`) to `N8N_WEBHOOK_URL`, HMAC-signed with
  `N8N_WEBHOOK_SECRET` when set. Emission never raises (same contract as audit
  logging) and is a no-op without a URL.
- **Inbound:** `POST /api/integrations/n8n/` authenticates by HMAC signature or
  `X-HRMS-Webhook-Secret` header and exposes an allowlist of actions
  (`ping`, `missing_attendance`, `bulk_mark_attendance`, `dashboard_summary`).
- Importable workflow templates live in `n8n/workflows/`; Compose runs n8n on
  port 5678 with the backend pointed at `http://n8n:5678/webhook/hrms-events`.

**Consequences.**
- HRMS stays notification-agnostic; Slack/email routing lives in n8n.
- n8n needs no JWT/user account in HRMS.
- One active webhook per path in n8n, so a single combined `hrms-events`
  workflow routes all event types instead of one workflow per event.

---

## ADR-021 — Refresh-token blacklist on rotation and logout

**Status:** Accepted (extends ADR-004)

**Context.** ADR-004 left server-side revocation to a future step: logout was
client-side only and rotated refresh tokens stayed valid until expiry.

**Decision.** Install `rest_framework_simplejwt.token_blacklist`, set
`BLACKLIST_AFTER_ROTATION=True`, and add `POST /auth/logout/` which blacklists
the presented refresh token. The React client calls it (best effort) before
clearing local storage.

**Consequences.**
- A logged-out or rotated refresh token can no longer be replayed.
- Requires running `migrate` (blacklist tables) on existing databases.
- Access tokens still live until their short expiry; refresh tokens are no
  longer readable-by-JS-only concern mitigated further by HttpOnly cookies
  (still future work).

---

## Known limitations and future work

| Area | Limitation | Suggested next step |
| --- | --- | --- |
| Auth | Refresh tokens in `localStorage` (blacklist on rotation/logout done, ADR-021) | `HttpOnly` cookies, CSP |
| Attendance | Day shifts only; no overnight or multiple shifts | Shift model with expected start/end and cross-midnight handling |
| Leave | ~~Cancelling approved leave does not revert attendance~~ **Fixed:** cancel deletes `LEAVE` rows with no check-in/out | Store previous attendance state for partial-day leave |
| Payroll | Flat tax %, no arrears, bonuses, reimbursements | Tax slabs, adjustment lines, payslip PDF, bank export |
| Payroll | Long runs are synchronous | Celery/RQ worker with progress reporting |
| Notifications | ~~No alerts~~ **Done via n8n webhooks (ADR-020)**; no in-app notification model | In-app notification model if needed |
| Recruitment | Resumes stored as URLs only | File uploads to media/S3 with validation |
| Reporting | Company-wide aggregates visible to managers | Team-scoped report querysets |
| Audit | Application-level append-only, no retention policy | Immutable storage/export and archival |
| Multi-tenancy | Single company per deployment | Tenant model and scoped querysets |
| API contract | ~~Hand-written docs~~ **Done:** `drf-spectacular` at `/api/schema/` + `/api/docs/` (plain `APIView`s without serializers are skipped) | Generated client |
| i18n | English only | Django/React translation layers |

---

## Decision summary

| # | Decision | Primary reason |
| --- | --- | --- |
| 001 | Monorepo, separate apps | Simple onboarding and deployment |
| 002 | Django + DRF | Relational domain, admin, batteries included |
| 003 | Custom user with roles | HR permissions are first-class |
| 004 | JWT auth | Cross-origin SPA and future mobile clients |
| 005 | App per domain | Clear ownership, testability |
| 006 | Keep `attendence` name | Avoid risky churn for no user benefit |
| 007 | Auto employee profiles | Users are immediately usable |
| 008 | One attendance row/day | Simple aggregation, enforced uniqueness |
| 009 | Leave writes attendance | One source of truth for payroll |
| 010 | Payroll service layer | Reusable, testable, transactional |
| 011 | Central permissions + scoping | Capability and row-level safety |
| 012 | Middleware + domain audit | Request trace plus business events |
| 013 | SQLite default, Postgres option | Zero-setup demo, production ready |
| 014 | Dedicated report endpoints | Fewer requests, DB-side aggregation |
| 015 | React + Vite + Tailwind v4 | Fast UI with a small design system |
| 016 | Axios domain modules | Consistent auth and errors |
| 017 | Idempotent demo seeder | Evaluable out of the box |
| 018 | API-level tests | Prove flows and permissions work |
| 019 | Docker + Nginx | Reproducible production deployment |
| 020 | n8n signed events + secret webhook | Automation without embedding notifications |
| 021 | JWT blacklist on rotation/logout | Server-side token revocation |
