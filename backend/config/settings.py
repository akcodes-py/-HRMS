"""
Django settings for the HRMS project.

Environment driven through a `.env` file (see `.env.example`).
"""

import os
import sys
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------
SECRET_KEY = os.getenv(
    "SECRET_KEY",
    "django-insecure-hz)+3remj39fcv5yphpfdf-+6scl)1t7uf*!9o1_-3po^rvm&j",
)
DEBUG = env_bool("DEBUG", True)
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1,testserver")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # third party
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "corsheaders",
    "django_filters",
    # local apps
    "accounts.apps.AccountsConfig",
    "employees.apps.EmployeesConfig",
    "attendence.apps.AttendanceConfig",
    "payroll.apps.PayrollConfig",
    "jobs.apps.JobsConfig",
    "audits.apps.AuditsConfig",
    "report.apps.ReportConfig",
    "assistant.apps.AssistantConfig",
    "tenancy.apps.TenancyConfig",
    "policies.apps.PoliciesConfig",
    "integrations.apps.IntegrationsConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "core.middleware.RequestIDMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.middleware.TenantContextMiddleware",
    "core.middleware.CacheInvalidationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "audits.middleware.AuditMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
DB_ENGINE = os.getenv("DB_ENGINE", "sqlite").lower()
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

if DATABASE_URL:
    # PaaS-style connection string: mysql://user:pass@host:port/db or postgres://...
    from urllib.parse import unquote, urlparse

    _u = urlparse(DATABASE_URL)
    _is_mysql = _u.scheme.startswith("mysql") or _u.scheme.startswith("mariadb")
    DATABASES = {
        "default": {
            "ENGINE": (
                "django.db.backends.mysql"
                if _is_mysql
                else "django.db.backends.postgresql"
            ),
            "NAME": _u.path.lstrip("/"),
            "USER": unquote(_u.username or ""),
            "PASSWORD": unquote(_u.password or ""),
            "HOST": _u.hostname or "localhost",
            "PORT": str(_u.port or (3306 if _is_mysql else 5432)),
            **(
                {"OPTIONS": {"charset": "utf8mb4"}}
                if _is_mysql
                else {}
            ),
        }
    }
elif DB_ENGINE in {"mysql", "mariadb"}:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.getenv("DB_NAME", "hrms"),
            "USER": os.getenv("DB_USER", "hrms"),
            "PASSWORD": os.getenv("DB_PASSWORD", ""),
            "HOST": os.getenv("DB_HOST", "127.0.0.1"),
            "PORT": os.getenv("DB_PORT", "3306"),
            "OPTIONS": {
                "charset": "utf8mb4",
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }
    }
elif DB_ENGINE == "postgres":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("DB_NAME", "hrms"),
            "USER": os.getenv("DB_USER", "hrms"),
            "PASSWORD": os.getenv("DB_PASSWORD", "hrms"),
            "HOST": os.getenv("DB_HOST", "localhost"),
            "PORT": os.getenv("DB_PORT", "5432"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / os.getenv("SQLITE_NAME", "db.sqlite3"),
        }
    }

# Reuse the MySQL/Postgres connection between requests instead of paying a TCP
# handshake plus auth round trip on every API call. SQLite opens a local file, so
# persistent connections buy nothing there.
CONN_MAX_AGE = int(os.getenv("DB_CONN_MAX_AGE", "60"))
for _alias in DATABASES:
    _engine = DATABASES[_alias]["ENGINE"]
    DATABASES[_alias]["CONN_MAX_AGE"] = 0 if _engine.endswith("sqlite3") else CONN_MAX_AGE
    DATABASES[_alias].setdefault("CONN_HEALTH_CHECKS", True)

# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------
# Remote Redis (Upstash and friends) costs roughly 50 ms per command, so only
# genuinely expensive aggregates are cached; cheap per-user reads are left to the
# database and a reused connection. Without REDIS_CACHE_URL the cache is local to
# each gunicorn worker and invalidation is best-effort.
REDIS_CACHE_URL = os.getenv("REDIS_CACHE_URL", "").strip()

# Tests never talk to the remote cache: they need determinism, and a shared key
# could leak state between test runs.
TESTING = "pytest" in sys.modules or "test" in sys.argv

if REDIS_CACHE_URL and not TESTING:
    CACHES = {
        "default": {
            "BACKEND": "core.cache_backend.FailOpenRedisCache",
            "LOCATION": REDIS_CACHE_URL,
            "TIMEOUT": 60,
            "KEY_PREFIX": "peopleos",
            "OPTIONS": {
                "socket_connect_timeout": float(os.getenv("REDIS_CONNECT_TIMEOUT", "0.5")),
                "socket_timeout": float(os.getenv("REDIS_SOCKET_TIMEOUT", "0.75")),
                "socket_keepalive": True,
                "health_check_interval": 30,
                "retry_on_timeout": False,
            },
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "peopleos-local",
            "TIMEOUT": 60,
        }
    }

CACHES["throttle"] = {
    "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    "LOCATION": "peopleos-throttle",
    "TIMEOUT": 3600,
}

CACHE_DASHBOARD_SECONDS = int(os.getenv("CACHE_DASHBOARD_SECONDS", "300"))
CACHE_ANALYTICS_SECONDS = int(os.getenv("CACHE_ANALYTICS_SECONDS", "300"))
# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ---------------------------------------------------------------------------
# i18n / static
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = os.getenv("TIME_ZONE", "Asia/Kolkata")
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "core.tenant_context.TenantContextPermission",
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ),
    "DEFAULT_PAGINATION_CLASS": "config.pagination.StandardResultsSetPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_RENDERER_CLASSES": ("rest_framework.renderers.JSONRenderer",),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_CLASSES": (
        "config.throttling.LocalAnonRateThrottle",
        "config.throttling.LocalUserRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "anon": "120/min",
        "user": "4000/hour",
        "natt_ai": os.getenv("NATT_AI_RATE", "120/hour"),
        "forgot_password": os.getenv("FORGOT_PASSWORD_RATE", "10/hour"),
    },
}

EMAIL_HOST = os.getenv("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "25"))
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "").strip()
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "").strip()
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "PeopleOS <no-reply@peopleos.local>")
if EMAIL_HOST_USER and EMAIL_HOST_PASSWORD:
    EMAIL_BACKEND = os.getenv(
        "EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend"
    )
else:
    EMAIL_BACKEND = os.getenv(
        "EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"
    )

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=int(os.getenv("ACCESS_TOKEN_MINUTES", "120"))),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=int(os.getenv("REFRESH_TOKEN_DAYS", "7"))),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# ---------------------------------------------------------------------------
# CORS / CSRF
# ---------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = env_list(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173",
)
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS

X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_HTTPONLY = True

# ---------------------------------------------------------------------------
# HRMS specific
# ---------------------------------------------------------------------------
HRMS = {
    "COMPANY_NAME": os.getenv("COMPANY_NAME", "Acme Corp"),
    "WORK_START_HOUR": int(os.getenv("WORK_START_HOUR", "9")),
    "WORK_END_HOUR": int(os.getenv("WORK_END_HOUR", "18")),
    "LATE_GRACE_MINUTES": int(os.getenv("LATE_GRACE_MINUTES", "15")),
    "STANDARD_WORK_HOURS": float(os.getenv("STANDARD_WORK_HOURS", "8")),
    "OVERTIME_MULTIPLIER": float(os.getenv("OVERTIME_MULTIPLIER", "1.5")),
    "ANNUAL_LEAVE_QUOTA": int(os.getenv("ANNUAL_LEAVE_QUOTA", "24")),
}

# ---------------------------------------------------------------------------
# Natt AI (OpenRouter preferred, Groq fallback)
# ---------------------------------------------------------------------------
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()

# OpenRouter wins when its key is set; Muse Ember 1.1 is the default model.
_NATT_AI_MODEL = os.getenv("OPENROUTER_MODEL", "").strip() or (
    "meta/muse-ember-1.1:free"
    if OPENROUTER_API_KEY
    else GROQ_MODEL
)

NATT_AI = {
    "MODEL": _NATT_AI_MODEL,
    "GROQ_MODEL": GROQ_MODEL,
    "MAX_TOKENS": int(os.getenv("NATT_AI_MAX_TOKENS", "2500")),
    "TEMPERATURE": float(os.getenv("NATT_AI_TEMPERATURE", "0.3")),
    "TIMEOUT_SECONDS": float(os.getenv("NATT_AI_TIMEOUT", "15")),
    "RETENTION_DAYS": int(os.getenv("NATT_AI_RETENTION_DAYS", "30")),
    "CONTEXT_TOKEN_BUDGET": int(os.getenv("NATT_AI_CONTEXT_BUDGET", "6000")),
    "KEEP_RECENT_MESSAGES": int(os.getenv("NATT_AI_KEEP_RECENT", "8")),
    "MAX_HISTORY_MESSAGES": int(os.getenv("NATT_AI_MAX_HISTORY", "24")),
    "MAX_SUMMARY_CHARS": int(os.getenv("NATT_AI_MAX_SUMMARY_CHARS", "4000")),
    "MAX_TOOL_ROUNDS": int(os.getenv("NATT_AI_MAX_TOOL_ROUNDS", "6")),
    "CURRENCY": os.getenv("NATT_AI_CURRENCY", "INR"),
}

# ---------------------------------------------------------------------------
# n8n automation (outbound events + inbound webhook)
# ---------------------------------------------------------------------------
# Outbound: when N8N_WEBHOOK_URL is set, domain events (leave decided,
# payroll published, ...) are POSTed there, HMAC-signed when a secret is set.
# Inbound: n8n calls POST /api/integrations/n8n/ with the shared secret.
# Both are no-ops/disabled when unset, so local runs need no n8n instance.
N8N_WEBHOOK_URL = os.getenv("N8N_WEBHOOK_URL", "").strip()
N8N_WEBHOOK_SECRET = os.getenv("N8N_WEBHOOK_SECRET", "").strip()
N8N_TIMEOUT_SECONDS = float(os.getenv("N8N_TIMEOUT", "5"))

FRONTEND_BASE_URL = os.getenv("FRONTEND_BASE_URL", "http://127.0.0.1:8090").strip()

GOOGLE_OAUTH = {
    "CLIENT_ID": os.getenv("GOOGLE_CLIENT_ID", "").strip(),
    "CLIENT_SECRET": os.getenv("GOOGLE_CLIENT_SECRET", "").strip(),
    "REDIRECT_URI": os.getenv("GOOGLE_REDIRECT_URI", "").strip(),
}

# ---------------------------------------------------------------------------
# OpenAPI (drf-spectacular) — served at /api/schema/ and /api/docs/
# ---------------------------------------------------------------------------
SPECTACULAR_SETTINGS = {
    "TITLE": "HRMS API",
    "DESCRIPTION": "Human Resource Management System API (see README.md).",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# Tests create many users; the default PBKDF2 hasher dominates suite time
# (~148s for 77 tests). Use the fast MD5 hasher for test runs only.
if "test" in sys.argv or "pytest" in sys.argv[0]:
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id": {"()": "core.middleware.RequestIDLogFilter"},
    },
    "formatters": {
        "verbose": {
            "format": "[{asctime}] {levelname} req={request_id} {name}: {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
            "filters": ["request_id"],
        },
    },
    "root": {"handlers": ["console"], "level": os.getenv("LOG_LEVEL", "INFO")},
}
