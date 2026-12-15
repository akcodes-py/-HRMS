# SOLID in this codebase

SOLID here is a boundary discipline, not an excuse to add layers.

## Single responsibility
| Layer | Owns | Must not own |
| --- | --- | --- |
| `*/views.py` | HTTP shape, permissions, response codes | business rules, multi-step side effects |
| `*/serializers.py` | validation, representation | cross-app orchestration |
| `*/services/*` | business rules, provider calls, guardrails | HTTP concerns |
| `*/models.py` | persistence, invariants, small domain methods | external calls |
| `core/*` | cross-cutting concerns (tenancy, cache, idempotency, quotas) | domain decisions |

A 400-line view is a design smell: split the aggregation into a service and test it without HTTP.

## Open/closed
The Natt AI tool registry (`assistant/services/tools.py`) is the reference: adding a capability is a
new `Tool(...)` entry with a role set, never an `if tool_name == ...` branch inside the agent loop.
Guardrail stages follow the same rule — a new check is a new stage, not a new conditional.

## Liskov
`TenantScopedModel` subclasses must keep the fail-closed manager semantics. A model that overrides
`objects` with an unfiltered manager breaks every caller that relies on tenant scoping; use
`.unscoped` explicitly at the call site instead.

## Interface segregation
- `report` exposes narrow endpoints (`dashboard`, `analytics/overview`, `attendance-trend`, …) instead
  of one configurable mega-report.
- Frontend API modules (`src/api/*.js`) expose only the calls their pages need, one module per domain.
- Role capability sets (`HR_ROLES`, `PEOPLE_ROLES`, `DASHBOARD_ROLES`) live next to the code that
  checks them so a reader sees the whole policy in one place.

## Dependency inversion
- External providers (OpenRouter/Groq, Google Calendar, n8n, Redis) are reached through thin adapters
  (`services/groq_client.py`, `jobs/google_calendar.py`, `integrations/emitter.py`, `core/cache.py`)
  that are imported by name in one place and can be stubbed in tests.
- Settings are read once in `config/settings.py` and passed down; views do not read `os.environ`.
- Tests replace the adapter, not the ORM.

## Practical review questions
1. Can this be tested without starting a server?
2. Does this module have one reason to change?
3. Is the new behaviour reachable through an existing seam (tool registry, permission class, cache
   helper) instead of a new `if`?
4. Would a new developer find the rule where they need it?
