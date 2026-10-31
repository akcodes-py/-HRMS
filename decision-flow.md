# Decision flows

End-to-end flows for the HRMS: how a request is authenticated, how each domain moves through
its states, and where the key decisions are enforced. All diagrams are Mermaid and render on
GitHub, GitLab and most Markdown viewers.

- [1. System context](#1-system-context)
- [2. Request lifecycle](#2-request-lifecycle)
- [3. Authentication](#3-authentication)
- [4. Role-based access](#4-role-based-access)
- [5. Attendance](#5-attendance)
- [6. Leave approval](#6-leave-approval)
- [7. Payroll](#7-payroll)
- [8. Recruitment](#8-recruitment)
- [9. Audit trail](#9-audit-trail)
- [10. Data model](#10-data-model)
- [11. Role matrix](#11-role-matrix)
- [12. Deployment topology](#12-deployment-topology)

---

## 1. System context

```mermaid
flowchart LR
    subgraph Browser["Browser"]
        UI["React 19 SPA<br/>Vite + Tailwind"]
    end

    subgraph Server["Django 6 application"]
        API["DRF API<br/>/api/*"]
        AUTH["SimpleJWT<br/>auth endpoints"]
        PERM["Role permissions<br/>+ queryset scoping"]
        SVC["Domain services<br/>payroll/services.py"]
        AUD["Audit middleware<br/>+ log_action"]
    end

    DB[("SQLite<br/>or PostgreSQL")]
    ADMIN["Django admin<br/>/admin"]
    PUBLIC["Public careers page<br/>/api/jobs/public/"]

    UI -->|"Axios + Bearer token"| API
    UI -->|"login / refresh"| AUTH
    API --> PERM
    PERM --> SVC
    SVC --> DB
    API --> AUD
    AUD --> DB
    ADMIN --> DB
    PUBLIC --> API
```

**Decision:** the SPA talks only to the API; there are no server-rendered templates. The public
careers endpoint is the single intentionally anonymous API surface.

---

## 2. Request lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant SPA as React page
    participant AX as Axios
    participant API as DRF view
    participant P as Permission class
    participant Q as Scoped queryset
    participant DB as Database
    participant A as Audit

    U->>SPA: Interact (load, submit)
    SPA->>AX: api.get / api.post
    AX->>AX: Attach Bearer access token
    AX->>API: HTTP request
    API->>API: JWT authentication
    alt No / invalid token
        API-->>AX: 401 Unauthorized
        AX->>AX: Refresh token (single flight)
        AX->>API: Retry original request
    end
    API->>P: has_permission(role, method)
    alt Not allowed
        P-->>API: False
        API-->>SPA: 403 Forbidden
    else Allowed
        API->>Q: get_queryset(user)
        Q->>DB: SELECT ... WHERE scope
        DB-->>Q: Rows
        Q-->>API: Visible objects
        API-->>SPA: 200 + JSON
    end
    opt Mutating request
        API->>A: Middleware + log_action
        A->>DB: INSERT AuditLog
    end
    SPA-->>U: Render / toast
```

**Decision:** authorization happens twice — capability permissions reject the request, then
queryset scoping hides rows the role may not see. Frontend guards are cosmetic.

---

## 3. Authentication

### 3.1 Login

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant L as Login page
    participant C as AuthContext
    participant API as /api/auth/login/
    participant DB as Database
    participant LS as localStorage

    U->>L: Email + password
    L->>C: login(credentials)
    C->>API: POST { email, password }
    API->>DB: Find user by lowercase email
    alt Invalid credentials
        DB-->>API: No match / bad password
        API-->>C: 401
        C-->>L: Error message
    else Valid
        API->>DB: Update last_login
        API-->>C: access, refresh, user
        C->>LS: Store tokens + user
        C->>L: Authenticated
        L->>L: Redirect to /dashboard
    end
```

### 3.2 Token refresh and replay

```mermaid
flowchart TD
    A["API call returns 401"] --> B{"Refresh token<br/>present?"}
    B -->|No| Z["Clear session<br/>redirect to /login"]
    B -->|Yes| C{"Refresh already<br/>in flight?"}
    C -->|Yes| D["Await existing promise"]
    C -->|No| E["POST /auth/refresh/"]
    E --> F{"Refresh succeeded?"}
    F -->|Yes| G["Store rotated tokens"]
    G --> D
    D --> H["Replay original request"]
    H --> I["Return response to page"]
    E -->|"No"| Z
    F -->|"No"| Z
    I --> J["Original request marked _retry<br/>so it cannot loop"]
```

**Decision:** refresh is single-flight. Without the shared promise, a dashboard that fires six
requests with an expired token would rotate the refresh token six times and race itself.

### 3.3 Registration

```mermaid
flowchart LR
    A["POST /auth/register/"] --> B{"Passwords match?"}
    B -->|No| E["400 validation error"]
    B -->|Yes| C["Create User<br/>role = EMPLOYEE"]
    C --> D["post_save signal"]
    D --> F["Create Employee profile<br/>EMP#### id"]
    F --> G["Return 201 + user"]
```

**Decision:** public sign-up can only create an `EMPLOYEE`; elevated roles are assigned by an
admin through `/api/users/` or the Django admin.

---

## 4. Role-based access

```mermaid
flowchart TD
    L["User authenticated"] --> R{"role"}

    R -->|ADMIN| A["All modules<br/>+ user administration"]
    R -->|HR| H["People, attendance, leave,<br/>payroll, recruitment, audit"]
    R -->|MANAGER| M["Own data + direct reports<br/>reports, recruitment"]
    R -->|EMPLOYEE| E["Own profile, attendance,<br/>leave, payslips"]

    A --> S["API permission check"]
    H --> S
    M --> S
    E --> S

    S --> T{"Capability allowed?"}
    T -->|No| F["403 Forbidden"]
    T -->|Yes| Q["Apply queryset scope"]
    Q --> V{"Row in scope?"}
    V -->|No| N["404 / excluded from list"]
    V -->|Yes| OK["200 OK"]
```

| Layer | Location | Responsibility |
| --- | --- | --- |
| Route guard | `frontend/src/App.jsx` | Hide pages a role cannot use |
| Navigation | `components/Layout.jsx` | Hide menu entries |
| Capability | `config/permissions.py` | Allow/deny the action |
| Row scope | each `get_queryset()` | Own / team / all records |
| Object scope | `IsSelfOrAdminOrHR` | Protect single objects |

**Decision:** the browser is never trusted. Removing a route guard must not grant data access.

---

## 5. Attendance

### 5.1 Check-in / check-out

```mermaid
flowchart TD
    A["POST /attendance/check_in/"] --> B{"Employee profile?"}
    B -->|No| X1["400 No employee profile"]
    B -->|Yes| C{"Row for today?"}

    C -->|No| D["Create row with check_in = now"]
    C -->|Yes| E{"Already checked in?"}
    E -->|Yes| X2["400 Already checked in"]
    E -->|No| F["Set check_in = now"]

    D --> G["status = PRESENT"]
    F --> G
    G --> H["recalculate()"]
    H --> I{"Local check-in after<br/>start + grace?"}
    I -->|Yes| J["is_late = True<br/>status = LATE"]
    I -->|No| K["is_late = False<br/>status = PRESENT"]
    J --> L["Save + audit log"]
    K --> L
    L --> M["201 with record"]

    N["POST /attendance/check_out/"] --> O{"Row with check_in?"}
    O -->|No| X3["400 Check in first"]
    O -->|Yes| P{"Already checked out?"}
    P -->|Yes| X4["400 Already checked out"]
    P -->|No| Q["check_out = now<br/>recalculate()"]
    Q --> R["worked_hours = duration<br/>overtime = max(0, hours - 8)"]
    R --> S["Save + audit log"]
```

**Decision:** `recalculate()` is the single place that derives hours, overtime and lateness, so
manual HR edits and self-service check-ins follow identical rules.

### 5.2 Visibility scope

```mermaid
flowchart LR
    U["Request user"] --> A{"ADMIN or HR?"}
    A -->|Yes| ALL["All attendance rows"]
    A -->|No| B{"MANAGER?"}
    B -->|Yes| TEAM["Own rows<br/>OR employee.manager = self"]
    B -->|No| OWN["Only own rows"]
    ALL --> R["Filters, search,<br/>pagination, summary"]
    TEAM --> R
    OWN --> R
```

### 5.3 Bulk marking (HR)

```mermaid
sequenceDiagram
    autonumber
    participant HR as HR user
    participant API as /attendance/bulk_mark/
    participant DB as Database
    participant A as AuditLog

    HR->>API: { date, status, employees[] }
    API->>API: Check role ADMIN/HR
    alt Not allowed
        API-->>HR: 403
    else Allowed
        API->>DB: Employees (all, or selected ids)
        loop Each employee
            API->>DB: get_or_create(employee, date)
            Note over DB: Existing rows are left untouched
        end
        API->>A: log_action(CREATE, count)
        API-->>HR: { created, date, status }
    end
```

**Decision:** bulk marking is idempotent — running it twice creates zero duplicates, so it is
safe to retry after a timeout.

---

## 6. Leave approval

```mermaid
sequenceDiagram
    autonumber
    participant E as Employee
    participant API as /api/leaves/
    participant V as Serializer
    participant M as Manager / HR
    participant DB as Database
    participant AT as Attendance

    E->>API: POST leave request
    API->>V: Validate dates + overlap
    alt End before start or overlap
        V-->>E: 400 validation error
    else Valid
        V->>DB: LeaveRequest (PENDING, employee = self)
        API-->>E: 201
    end

    M->>API: POST /leaves/{id}/decide/ { APPROVED | REJECTED }
    API->>API: Permission IsManagerOrAbove
    API->>DB: Load leave in manager scope
    alt Not pending
        API-->>M: 400 Only pending can be reviewed
    else Pending
        API->>DB: status, reviewer, reviewed_at, comment
        opt APPROVED
            loop Every date in range
                API->>AT: update_or_create(status = LEAVE, hours = 0)
            end
        end
        API->>DB: AuditLog APPROVE / REJECT
        API-->>M: 200 updated leave
    end
```

```mermaid
stateDiagram-v2
    [*] --> PENDING: Employee submits
    PENDING --> APPROVED: Manager/HR approves
    PENDING --> REJECTED: Manager/HR rejects
    PENDING --> CANCELLED: Employee cancels
    APPROVED --> [*]: Attendance rows written
    REJECTED --> [*]
    CANCELLED --> [*]
```

**Decision:** only `PENDING` requests can be decided, and approval writes attendance so payroll
has a single source of truth. Cancelling approved leave does not restore attendance yet (see
`decision.md`, ADR-009).

### 6.1 Balance calculation

```mermaid
flowchart LR
    A["GET /leaves/balance/?year="] --> B["Find approved requests<br/>starting in year"]
    B --> C["Sum days per leave_type"]
    C --> D["Quota map<br/>CASUAL 12, SICK 8, EARNED 15,<br/>UNPAID 0, MATERNITY 182, PATERNITY 15"]
    D --> E["remaining = max(0, quota - used)"]
    E --> F["Return all types,<br/>including unused ones"]
```

---

## 7. Payroll

### 7.1 Run lifecycle

```mermaid
stateDiagram-v2
    [*] --> DRAFT: HR creates run (month, year)
    DRAFT --> PROCESSED: generate
    PROCESSED --> PUBLISHED: publish
    PUBLISHED --> [*]
    DRAFT --> [*]: delete allowed
    note right of DRAFT
        Only drafts may be deleted
        or regenerated.
    end note
    note right of PUBLISHED
        All payslips marked PAID.
        Immutable from the API.
    end note
```

### 7.2 Generation

```mermaid
flowchart TD
    A["POST /payroll-runs/{id}/generate/"] --> B{"Run is DRAFT?"}
    B -->|No| X["400 Only draft runs"]
    B -->|Yes| C["Begin transaction.atomic"]
    C --> D["Select ACTIVE + PROBATION employees<br/>(or explicit ids)"]
    D --> E["For each employee"]

    E --> F["components_for()"]
    F --> F1{"Salary structure<br/>gross > 0?"}
    F1 -->|Yes| F2["Use structure components<br/>PF %, tax %, prof tax"]
    F1 -->|No| F3["50% basic / 20% HRA /<br/>30% allowances of base"]

    F2 --> G["attendance_for(month)"]
    F3 --> G
    G --> H["present days + overtime hours"]
    H --> I["working_days = weekdays in month"]

    I --> J["LOP = max(0, working - present)"]
    J --> K["overtime = hours × hourly × 1.5"]
    K --> L["PF, tax, professional tax,<br/>LOP deduction"]
    L --> M["Payslip.recalculate()"]
    M --> N{"Deductions > gross?"}
    N -->|Yes| O["net_pay = 0"]
    N -->|No| P["net_pay = gross - deductions"]
    O --> Q["Save payslip, accumulate totals"]
    P --> Q

    Q --> R{"More employees?"}
    R -->|Yes| E
    R -->|No| S["Set totals, PROCESSED, processed_at"]
    S --> T["Commit + audit GENERATE"]
```

**Decision:** all amounts are `Decimal` and quantised half-up; floats never enter payroll maths.
Net pay has a hard floor of zero.

### 7.3 Publishing and visibility

```mermaid
sequenceDiagram
    autonumber
    participant HR
    participant API as PayrollRunViewSet
    participant DB as Database
    participant E as Employee

    HR->>API: POST /payroll-runs/{id}/publish/
    API->>DB: Load run
    alt Run is DRAFT
        API-->>HR: 400 Generate first
    else Processed
        API->>DB: status = PUBLISHED
        API->>DB: all payslips status = PAID
        API->>DB: AuditLog APPROVE
        API-->>HR: 200 published run
    end

    E->>API: GET /payslips/mine/
    API->>DB: filter employee = self
    API-->>E: Own payslips only
```

### 7.4 Payslip visibility scope

```mermaid
flowchart LR
    U["Request user"] --> A{"ADMIN or HR?"}
    A -->|Yes| ALL["All payslips"]
    A -->|No| B{"MANAGER?"}
    B -->|Yes| TEAM["Own + direct reports"]
    B -->|No| OWN["Own only"]
    ALL --> F["Optional year / month filter"]
    TEAM --> F
    OWN --> F
```

---

## 8. Recruitment

```mermaid
stateDiagram-v2
    [*] --> DRAFT: Create posting
    DRAFT --> OPEN: Publish
    OPEN --> ON_HOLD: Pause
    ON_HOLD --> OPEN: Resume
    OPEN --> CLOSED: Close
    ON_HOLD --> CLOSED: Close
    CLOSED --> [*]
```

```mermaid
flowchart TD
    A["Job posting OPEN"] --> B["Public careers endpoint<br/>GET /api/jobs/public/"]
    B --> C["Candidate applies<br/>POST /api/applications/"]
    C --> D{"Same job + email<br/>already applied?"}
    D -->|Yes| X["400 duplicate"]
    D -->|No| E["Stage = APPLIED"]

    E --> F["move_stage / schedule_interview"]
    F --> G{"New stage"}
    G -->|SCREENING| H["Recruiter review"]
    G -->|INTERVIEW| I["Interview scheduled<br/>interview_date set"]
    G -->|OFFER| J["Offer released"]
    G -->|HIRED| K["Candidate hired"]
    G -->|REJECTED| L["Closed as rejected"]

    H --> F
    I --> F
    J --> F
    K --> M["Stats: hired +1"]
    L --> N["Stats: pipeline updated"]
```

**Decision:** stage transitions are free-form via one endpoint rather than a rigid state
machine, because real recruiting pipelines skip and backtrack. Any note supplied is appended to
the candidate's notes, preserving history.

---

## 9. Audit trail

```mermaid
flowchart TD
    R["Mutating API request"] --> M["AuditMiddleware"]
    M --> U{"Authenticated?"}
    U -->|No| S["Record action as anonymous<br/>or skip"]
    U -->|Yes| C["Call view"]
    C --> D{"Domain action?"}
    D -->|"create / approve /<br/>generate / publish"| L["log_action(...)<br/>semantic event"]
    D -->|Plain CRUD| P["Middleware record<br/>method, path, status"]
    L --> DB[("AuditLog")]
    P --> DB
    DB --> V["GET /api/audit-logs/<br/>HR / Admin only"]
    DB --> DASH["Dashboard:<br/>recent activity"]
    M -.->|"Logging failure"| I["Swallow error<br/>never break request"]
```

**Decision:** logging is best-effort. A failure to write an audit row must never fail payroll or
attendance; the trade-off is that a database outage can lose audit entries.

### 9.1 What is captured

```mermaid
flowchart LR
    A["AuditLog"] --> B["user + role"]
    A --> C["action<br/>CREATE / UPDATE / DELETE /<br/>APPROVE / REJECT / GENERATE"]
    A --> D["model_name + object_id"]
    A --> E["description"]
    A --> F["metadata JSON"]
    A --> G["IP address + user agent"]
    A --> H["created_at"]
```

---

## 10. Data model

```mermaid
erDiagram
    USER ||--o| EMPLOYEE : "has profile"
    DEPARTMENT ||--o{ EMPLOYEE : "employs"
    DEPARTMENT ||--o{ DESIGNATION : "defines"
    DEPARTMENT ||--o{ JOB_POSTING : "hires for"
    DESIGNATION ||--o{ EMPLOYEE : "titles"
    EMPLOYEE ||--o{ EMPLOYEE : "manages"
    EMPLOYEE ||--o{ ATTENDANCE : "logs"
    EMPLOYEE ||--o{ LEAVE_REQUEST : "requests"
    EMPLOYEE ||--o| SALARY_STRUCTURE : "earns"
    EMPLOYEE ||--o{ PAYSLIP : "receives"
    PAYROLL_RUN ||--o{ PAYSLIP : "contains"
    JOB_POSTING ||--o{ JOB_APPLICATION : "receives"
    USER ||--o{ AUDIT_LOG : "acts"
    USER ||--o{ LEAVE_REQUEST : "reviews"
    USER ||--o{ PAYROLL_RUN : "processes"
    USER ||--o{ JOB_POSTING : "posts"

    USER {
        int id PK
        string email UK
        string role
        string first_name
        string last_name
        string phone
        string avatar
    }
    EMPLOYEE {
        int id PK
        string employee_id UK
        int user_id FK
        int department_id FK
        int designation_id FK
        int manager_id FK
        decimal base_salary
        string status
        date date_of_joining
    }
    DEPARTMENT {
        int id PK
        string name UK
        string code UK
        int head_id FK
    }
    DESIGNATION {
        int id PK
        string title
        int department_id FK
        decimal min_salary
        decimal max_salary
    }
    ATTENDANCE {
        int id PK
        int employee_id FK
        date date
        datetime check_in
        datetime check_out
        string status
        decimal worked_hours
        decimal overtime_hours
        bool is_late
    }
    LEAVE_REQUEST {
        int id PK
        int employee_id FK
        string leave_type
        date start_date
        date end_date
        string status
        int reviewed_by_id FK
    }
    SALARY_STRUCTURE {
        int id PK
        int employee_id FK
        decimal basic
        decimal hra
        decimal tax_percent
        decimal provident_fund_percent
    }
    PAYROLL_RUN {
        int id PK
        int month
        int year
        string status
        decimal total_net
    }
    PAYSLIP {
        int id PK
        int payroll_run_id FK
        int employee_id FK
        decimal gross
        decimal total_deductions
        decimal net_pay
        string status
    }
    JOB_POSTING {
        int id PK
        string title
        int department_id FK
        string status
        date closing_date
    }
    JOB_APPLICATION {
        int id PK
        int job_id FK
        string candidate_name
        string email
        string stage
    }
    AUDIT_LOG {
        int id PK
        int user_id FK
        string action
        string model_name
        string object_id
        string description
        datetime created_at
    }
```

**Uniqueness rules worth remembering**

| Constraint | Why |
| --- | --- |
| `User.email` unique | Email is the login identifier |
| `Attendance (employee, date)` unique | One row per person per day, safe for payroll sums |
| `PayrollRun (month, year)` unique | No duplicate payroll periods |
| `Payslip (payroll_run, employee)` unique | Regeneration cannot duplicate lines |
| `JobApplication (job, email)` unique | One application per candidate per role |
| `Department.name` / `Department.code` unique | Stable organisation keys |
| `Designation (title, department)` unique | No duplicate titles inside a department |

---

## 11. Role matrix

```mermaid
flowchart LR
    subgraph Admin
        A1["Users + roles"]
        A2["Everything HR can do"]
    end
    subgraph HR
        H1["Employees"]
        H2["Departments"]
        H3["Attendance (all)"]
        H4["Leave approvals"]
        H5["Payroll"]
        H6["Recruitment"]
        H7["Audit trail"]
    end
    subgraph Manager
        M1["Own profile"]
        M2["Team attendance"]
        M3["Team leave approvals"]
        M4["Team payslips"]
        M5["Recruitment + reports"]
    end
    subgraph Employee
        E1["Own profile"]
        E2["Check in / out"]
        E3["Raise leave"]
        E4["Own payslips"]
    end
```

| Action | Endpoint | ADMIN | HR | MANAGER | EMPLOYEE |
| --- | --- | :-: | :-: | :-: | :-: |
| List users | `GET /users/` | ✅ | — | — | — |
| Create employee | `POST /employees/` | ✅ | ✅ | — | — |
| Edit employee | `PATCH /employees/{id}/` | ✅ | ✅ | — | — |
| View directory | `GET /employees/` | ✅ | ✅ | ✅ | ✅ |
| Manage departments | `POST /departments/` | ✅ | ✅ | — | — |
| Check in | `POST /attendance/check_in/` | ✅ | ✅ | ✅ | ✅ |
| View all attendance | `GET /attendance/` | ✅ | ✅ | team | own |
| Bulk mark | `POST /attendance/bulk_mark/` | ✅ | ✅ | — | — |
| Raise leave | `POST /leaves/` | ✅ | ✅ | ✅ | ✅ |
| Decide leave | `POST /leaves/{id}/decide/` | ✅ | ✅ | ✅ | — |
| Manage salary structures | `/salary-structures/` | ✅ | ✅ | — | — |
| Generate payroll | `POST /payroll-runs/{id}/generate/` | ✅ | ✅ | — | — |
| Publish payroll | `POST /payroll-runs/{id}/publish/` | ✅ | ✅ | — | — |
| View payslips | `GET /payslips/` | ✅ | ✅ | team | own |
| Create job posting | `POST /jobs/` | ✅ | ✅ | — | — |
| View applications | `GET /applications/` | ✅ | ✅ | ✅ | — |
| Move candidate stage | `POST /applications/{id}/move_stage/` | ✅ | ✅ | ✅ | — |
| Reports | `GET /reports/*` | ✅ | ✅ | ✅ | — |
| Audit logs | `GET /audit-logs/` | ✅ | ✅ | — | — |

**Decision:** manager access is scoped by the reporting line (`employee.manager`), so it applies
to direct reports only. HR and Admin are global. Employees are always limited to their own rows,
even if they guess an object id.

---

## 12. Deployment topology

### 12.1 Local development

```mermaid
flowchart LR
    B["Browser<br/>localhost:5173"] --> V["Vite dev server"]
    V -->|"/api proxy<br/>VITE_PROXY_TARGET"| D["Django<br/>127.0.0.1:8000"]
    D --> S[("SQLite<br/>db.sqlite3")]
    V -->|"React HMR"| B
```

### 12.2 Docker Compose

```mermaid
flowchart LR
    B["Browser<br/>localhost:8080"] --> N["Nginx<br/>SPA + reverse proxy"]
    N -->|"/api, /admin, /static, /media"| G["Gunicorn<br/>Django backend"]
    G --> P[("PostgreSQL 16<br/>volume: pgdata")]
    G --> M[("Media volume")]
    G --> S[("Static volume")]
    G -.->|"entrypoint: migrate,<br/>collectstatic, optional seed"| P
```

```mermaid
sequenceDiagram
    autonumber
    participant DC as docker compose
    participant DB as postgres:16
    participant BE as backend
    participant FE as frontend
    participant U as User

    DC->>DB: Start + healthcheck (pg_isready)
    DB-->>DC: Healthy
    DC->>BE: Start (depends_on: service_healthy)
    BE->>BE: entrypoint waits for DB
    BE->>DB: migrate
    BE->>BE: collectstatic
    opt SEED_DEMO = true
        BE->>DB: seed_demo (optionally --flush)
    end
    BE->>BE: gunicorn config.wsgi
    DC->>FE: Build Vite app, serve with Nginx
    U->>FE: http://localhost:8080
    FE->>BE: /api via Nginx
```

**Decision:** Nginx fronts both apps on one origin, removing CORS from the production path.
Migrations run at container start for simplicity; with multiple replicas, move them to a
one-shot deploy job.

---

## 13. End-to-end "first five minutes" flow

```mermaid
journey
    title Reviewer journey with demo data
    section Start
      Clone repository: 5: Reviewer
      Create venv + install: 4: Reviewer
      Migrate + seed: 5: Reviewer
    section Explore as Admin
      Log in: 5: Admin
      See dashboard metrics: 5: Admin
      Open employee directory: 4: Admin
      Review payroll run: 4: Admin
    section Explore as Employee
      Log in as Kabir: 5: Employee
      Check in: 5: Employee
      Raise leave: 4: Employee
      View payslip: 5: Employee
    section Verify
      Run 77 tests: 5: Reviewer
```

---

## Related documents

- [`README.md`](README.md) — setup, API reference, environment variables, troubleshooting.
- [`decision.md`](decision.md) — ADRs with context, consequences and known limitations.
