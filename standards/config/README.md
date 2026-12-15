# Tooling configs

| File | Status | Purpose |
| --- | --- | --- |
| `ruff-strict.toml` | reference, not enforced | target lint profile once existing violations are burned down |
| `../../.editorconfig` | enforced by convention | whitespace and indentation |
| `../../.pre-commit-config.yaml` | opt-in locally | ruff, bandit, secret scanning, large-file guard, oxlint |
| `../../backend/ruff.toml` | enforced in CI | current minimal correctness rules |
| `../../frontend/.oxlintrc.json` | enforced in CI | react hooks correctness |

## Enabling pre-commit locally
```powershell
python -m pip install pre-commit
pre-commit install
pre-commit run --all-files
```
The hook is a convenience, not the source of truth: CI runs the same checks independently.

## Deliberately absent
- **mypy/pyright in CI:** the codebase has no type annotations yet, so a strict run would fail
  wholesale. Policy is to annotate new service functions and adopt a checker when coverage is
  meaningful; tracked in `DECISIONS.md` known limitations.
- **prettier:** formatting is owned by oxlint + the existing style; adding both would fight.
- **coverage gate:** coverage is reported as a signal; the mandatory test areas in
  `standards/testing.md` are reviewed instead of chasing a percentage.
