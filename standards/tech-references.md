# Tech references

Versions this repository is built against, and the canonical source for each. When a version moves,
update this table in the same commit as the bump.

## Backend
| Component | Version | Canonical reference |
| --- | --- | --- |
| Python | 3.12 (container), 3.14 available locally | https://docs.python.org/3.12/ |
| Django | 6.0.x | https://docs.djangoproject.com/en/6.0/ |
| Django cache framework | 6.0 | https://docs.djangoproject.com/en/6.0/topics/cache/ |
| Django Redis backend | `django.core.cache.backends.redis.RedisCache` | https://docs.djangoproject.com/en/6.0/topics/cache/#redis |
| DRF | 3.16.x | https://www.django-rest-framework.org/ |
| SimpleJWT | 5.4.x | https://django-rest-framework-simplejwt.readthedocs.io/ |
| drf-spectacular | 0.28–0.29 | https://drf-spectacular.readthedocs.io/ |
| PyMySQL | 1.1.x | https://pymysql.readthedocs.io/ |
| psycopg | 3.2.x | https://www.psycopg.org/psycopg3/docs/ |
| redis-py | 8.x (`redis[hiredis]`) | https://redis-py.readthedocs.io/ |
| gunicorn | 23.x, `gthread` worker | https://docs.gunicorn.org/en/stable/settings.html |
| pytest / pytest-django | latest | https://pytest-django.readthedocs.io/ |
| bandit | latest | https://bandit.readthedocs.io/ |
| ruff | latest | https://docs.astral.sh/ruff/ |
| Groq SDK | 0.13+ | https://console.groq.com/docs |
| OpenRouter | HTTP API | https://openrouter.ai/docs |

## Frontend
| Component | Version | Reference |
| --- | --- | --- |
| React | 19.2 | https://react.dev/ |
| React Router | 7 | https://reactrouter.com/ |
| Vite | 8 | https://vite.dev/guide/ |
| Tailwind CSS | 4.3 (vite plugin) | https://tailwindcss.com/docs |
| axios | 1.18 | https://axios-http.com/docs/intro |
| oxlint | 1.71 | https://oxc.rs/docs/guide/usage/linter.html |

## Infrastructure
| Component | Version | Reference |
| --- | --- | --- |
| MySQL | 8.0 | https://dev.mysql.com/doc/refman/8.0/en/ |
| PostgreSQL (CI) | 16 | https://www.postgresql.org/docs/16/ |
| Upstash Redis | Redis 8.4 protocol, TLS | https://upstash.com/docs/redis/features/ssltls |
| n8n | container `hrms-n8n-1` | https://docs.n8n.io/ |
| Docker Compose | v2 | https://docs.docker.com/compose/ |
| Google Calendar API | OAuth 2.0 | https://developers.google.com/calendar/api/guides/overview |

## Project-internal references
| Topic | File |
| --- | --- |
| Tenancy contract | `backend/core/tenant_context.py`, `DECISIONS.md` |
| Cache contract | `backend/core/cache.py`, `standards/performance.md` |
| Guardrail pipeline | `backend/assistant/services/agent.py`, `backend/assistant/services/tools.py` |
| Audit chain | `backend/audits/utils.py`, `manage.py verify_audit_chain` |
| Webhooks | `backend/integrations/emitter.py`, `automation/n8n/` |
| Video pipeline | `brag-output-2026-12-14-195428/work/`, `WORKFLOWS.md` §9 |

## Version policy
- Runtime majors are pinned by CI; local dev may be newer (documented in `MEMORY.md`).
- Security patches are merged immediately; feature upgrades ride a normal PR with the test suite green.
- Anything not listed here is not a project dependency — verify before assuming an API exists.
