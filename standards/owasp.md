# OWASP baseline

Two checklists: OWASP Top 10 (web) and OWASP API Top 10. Every new endpoint is walked against the
"endpoint gate" before merge.

## OWASP Top 10 (2021) — how it is handled here
| Risk | Control in this repo |
| --- | --- |
| A01 Broken access control | `IsAuthenticated` + explicit role permission on every view; `IsHRAdmin`; EMPLOYEE gets 403 on HR surfaces; tenant scoping enforced by `TenantManager` |
| A02 Cryptographic failures | JWT (HS256, short-lived) with rotation; TLS to Redis and calendar providers; secrets only in `.env`; no PII at rest outside business tables |
| A03 Injection | ORM/parameterised queries only; no raw SQL with interpolation; SQL is limited to advisory locks with bound parameters |
| A04 Insecure design | Deterministic guardrails, quotas, idempotency, audit chain; threat model updated with each new surface |
| A05 Security misconfiguration | `DEBUG` off by default, `X_FRAME_OPTIONS=DENY`, CORS allowlist, `ALLOWED_HOSTS` explicit, `check --deploy` in CI |
| A06 Vulnerable components | Pinned ranges, `pip-audit` and `npm audit` in CI, small dependency surface |
| A07 Auth failures | Password validators, refresh revocation on logout, rate limits and throttles on auth and AI |
| A08 Integrity failures | Hash-chained audit log verified in CI and on release; signed webhooks (HMAC) |
| A09 Logging failures | `request_id` on every log line, audit entries for mutating calls, no PII/tokens in logs |
| A10 SSRF | Outbound calls only to configured providers; user input never becomes a hostname |

## OWASP API Top 10 (2023)
| Risk | Control |
| --- | --- |
| API1 BOLA | Every queryset scoped by tenant; object access re-checks ownership |
| API2 Broken auth | SimpleJWT with short access tokens; refresh rotation; logout revokes |
| API3 BOPLA | Serializers whitelist fields; role-based `tools_for`; no writable `tenant` field |
| API4 Resource consumption | `NattAIThrottle`, quota gate returning `429` + `Retry-After`, upload size limits |
| API5 BFLA | Function-level permissions per view (`IsHRAdmin`, role sets) |
| API6 Business flow abuse | Idempotency keys on bookings/confirmations; one-shot pending actions |
| API7 SSRF | Same as A10 |
| API8 Misconfiguration | Health probes are unauthenticated but reveal nothing; docs/Swagger gated by role |
| API9 Inventory | `README.md` + `drf-spectacular` schema are the endpoint inventory |
| API10 Unsafe consumption | Provider responses validated before use; calendar/webhook failures never block a user action |

## Endpoint gate (answer all six, in the PR description)
1. **Authn** — which authentication is required?
2. **Authz** — which roles may call it, and where is that expressed in code?
3. **Tenant** — how is the tenant bound, and what happens with no tenant context?
4. **Input** — what validation, size limit and content-type check applies?
5. **Abuse** — throttle, quota or idempotency? What is the worst case for one caller?
6. **Audit/log** — what is recorded, and does it avoid PII?

## Security headers (served by nginx / Django)
`Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`,
`X-Frame-Options: DENY`, HSTS when served over TLS.

## Reported-vs-exploitable
A finding is only closed when there is a test that fails without the fix. Advisories without a
reachable path are documented in `DECISIONS.md` under known limitations with the reasoning.
