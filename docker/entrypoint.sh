#!/bin/sh
set -e

echo "Waiting for the database..."
python - <<'PY'
import os
import sys
import time
from urllib.parse import unquote, urlparse

engine = os.getenv("DB_ENGINE", "sqlite").lower()
database_url = os.getenv("DATABASE_URL", "").strip()

if database_url:
    _u = urlparse(database_url)
    engine = "mysql" if _u.scheme.startswith(("mysql", "mariadb")) else "postgres"
    params = {
        "host": _u.hostname or "localhost",
        "port": int(_u.port or (3306 if engine == "mysql" else 5432)),
        "user": unquote(_u.username or ""),
        "password": unquote(_u.password or ""),
        "database": _u.path.lstrip("/"),
    }
elif engine in {"mysql", "mariadb"}:
    params = {
        "host": os.getenv("DB_HOST", "db"),
        "port": int(os.getenv("DB_PORT", "3306")),
        "user": os.getenv("DB_USER", "hrms"),
        "password": os.getenv("DB_PASSWORD", "hrms"),
        "database": os.getenv("DB_NAME", "hrms"),
    }
elif engine == "postgres":
    params = {
        "host": os.getenv("DB_HOST", "db"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "user": os.getenv("DB_USER", "hrms"),
        "password": os.getenv("DB_PASSWORD", "hrms"),
        "database": os.getenv("DB_NAME", "hrms"),
    }
else:
    print("SQLite selected, skipping database wait.")
    sys.exit(0)

if engine in {"mysql", "mariadb"}:
    import pymysql

    def connect():
        pymysql.connect(charset="utf8mb4", **params).close()

else:
    import psycopg

    def connect():
        psycopg.connect(
            dbname=params["database"],
            user=params["user"],
            password=params["password"],
            host=params["host"],
            port=str(params["port"]),
        ).close()


attempts = 30
for attempt in range(1, attempts + 1):
    try:
        connect()
        print("Database is ready.")
        break
    except Exception as exc:  # pragma: no cover - container bootstrap
        print(f"  attempt {attempt}/{attempts}: {exc}")
        time.sleep(2)
else:
    print("Database did not become ready in time.")
    sys.exit(1)
PY

python manage.py migrate --noinput
python manage.py collectstatic --noinput

if [ "${SEED_DEMO:-false}" = "true" ]; then
    echo "Seeding demo data..."
    if [ "${SEED_DEMO_FLUSH:-false}" = "true" ]; then
        python manage.py seed_demo --flush
    else
        python manage.py seed_demo
    fi
fi

exec "$@"
