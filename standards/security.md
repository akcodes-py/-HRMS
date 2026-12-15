# Security policy

## Secrets
- Real values live in `backend/.env` only (gitignored) or the platform secret store.
- `.env.example` lists keys with empty or placeholder values — never real credentials.
- A credential pasted into chat, a ticket or a commit is considered compromised: rotate it, then
  record the rotation in `DECISIONS.md`.
- Redis, database and provider URLs are never logged, echoed in API responses or exposed to the
  frontend. `MEMORY.md` lists variable names, not values.

## Tokens and sessions
- Access tokens are short-lived; refresh tokens rotate and are revoked on logout.
- The frontend stores tokens in `tokenStore` only. No tokens in `localStorage` keys invented ad hoc,
  no tokens in URLs.
- 401 handling triggers one refresh and one replay; a second failure logs out.

## Data handling
- PII is masked before it reaches any model provider (`assistant` guardrail pipeline).
- Logs carry `request_id`, route, status and duration. They never carry request bodies, prompts,
  tokens, email addresses or file contents.
- Uploads validate size, extension **and magic bytes**; unknown types are rejected.
- Database backups and dumps are treated as production data: never committed, never attached to
  an issue.

## Dependencies
- Ranges are pinned in `requirements.txt` / `package.json`; upgrades arrive as their own PR.
- CI runs `pip-audit` and `npm audit`; a high-severity advisory blocks release.
- Adding a dependency requires: licence check, maintenance signal, and a line in `DECISIONS.md`.

## Environment hardening
- `DEBUG=False` by default; `ALLOWED_HOSTS` explicit; CORS allowlist explicit.
- `manage.py check --deploy` runs in CI with `--fail-level ERROR`.
- Containers run as a non-root user (`appuser`) and expose only the app port.
- Health probes expose liveness/readiness only — no versions, no config, no stack traces.

## Incident response (local/demo scope)
1. Rotate the affected secret and restart the affected container.
2. Pull `X-Request-ID`s from logs around the window; the audit trail is the system of record.
3. Run `verify_audit_chain`; an integrity flag means the audit table was modified out of band.
4. Write the finding, the fix and the detection step into `DECISIONS.md` and `MEMORY.md`.

## Threat-model deltas
Any new integration (provider, webhook, OAuth scope) adds a short section to `standards/owasp.md`
covering: what it can read, what it can write, what happens when it is down, and how it is
revoked.
