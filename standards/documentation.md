# Documentation standard

## The five documents
| File | Audience | Changes when |
| --- | --- | --- |
| `AGENTS.md` | anyone making changes, human or AI | a rule, standard or definition-of-done changes |
| `MEMORY.md` | the next developer | the system's shape, env vars, gotchas or baseline numbers change |
| `DECISIONS.md` | reviewers and future maintainers | a technical choice is made or reversed |
| `WORKFLOWS.md` | whoever builds, tests, debugs or deploys | a command or procedure changes |
| `standards/*` | reviewers | a policy is added or tightened |

`README.md` is the public surface: what it is, how to run it, endpoints, ports.

## Writing rules
- Write for the person who arrives in six months with no context.
- State the decision and the rejected alternative; a decision without its alternative cannot be
  reviewed.
- Measurements beat adjectives: "p95 120 ms", not "fast".
- No inline comments in code; explain *why* in docstrings or in these documents.
- One concept per heading, tables for matrices, code blocks that actually run.
- Never document a command you have not executed in this repository.

## What must be documented with a change
- New endpoint → `README.md` inventory + endpoint gate answers in the PR.
- New env var → `.env.example`, `MEMORY.md`, and the deploy section if it affects operations.
- New dependency → `DECISIONS.md` (why, alternatives) and `requirements*.txt` / `package.json`.
- Schema change → `MEMORY.md` if the shape is load-bearing, plus the migration itself.
- Performance change → before/after numbers in `MEMORY.md` and an entry in `DECISIONS.md`.
- Security fix → `standards/security.md` incident section and a regression test.

## ADR format (`DECISIONS.md`)
```
## Short title in sentence case
Context in one or two sentences: what forced a decision.
The decision, in the present tense, with the concrete mechanism.
Alternative rejected: what else was considered and why it lost.
```
Keep them short. If an ADR needs a diagram, the design is probably too complicated.

## API documentation
- `drf-spectacular` generates the schema; it is the source of truth for request/response shapes.
- Role requirements belong in the view's permission classes **and** in the endpoint gate answers.
- Breaking changes get a note in `README.md` under the endpoint they affect.

## Review checklist for docs
1. Does the changed behaviour appear in exactly one canonical place, with links from the others?
2. Are the commands runnable as written (PowerShell, Windows paths)?
3. Did any stale statement survive the change? Delete it rather than appending a contradiction.
