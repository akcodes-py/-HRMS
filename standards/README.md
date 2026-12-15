# Standards

Engineering standards for PeopleOS. These are normative: a change that violates one needs an
entry in `DECISIONS.md` explaining why, approved in review.

| File | Question it answers |
| --- | --- |
| `solid.md` | How do we structure modules, services and interfaces? |
| `owasp.md` | How do we defend against the OWASP Top 10 and API Top 10? |
| `security.md` | What is our secret, token, data and dependency policy? |
| `accessibility.md` | What must be true for a screen to be shippable? |
| `performance.md` | What are the latency budgets and caching rules? |
| `testing.md` | What must be tested, and with which kind of test? |
| `production-readiness.md` | Is this deployable and operable? |
| `documentation.md` | What must be written down, and where? |
| `tech-references.md` | Which versions and canonical docs do we build against? |
| `config/` | Ready-to-copy tooling configs (editorconfig, pre-commit, strict ruff) |

## How these are enforced
- **Automated:** ruff, bandit, oxlint, pytest, `makemigrations --check`, `check --deploy`, and the
  CI workflow. A violation fails the build, not a review.
- **Reviewed:** SOLID boundaries, accessibility semantics, threat-model updates and documentation
  obligations.
- **Manual, per release:** the release checklist in `WORKFLOWS.md` §10.

## Style conventions used throughout
- Python keyword arguments are written with spaces around `=` (`status = 403`) to match the
  existing codebase.
- No inline comments in Python; use a docstring or a named constant instead.
- Frontend: 2-space indent, single quotes, no semicolons (oxlint + existing style).
- Documentation: Markdown, one concern per file, tables for matrices, no screenshots of text.
