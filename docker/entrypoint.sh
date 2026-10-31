#!/bin/sh
set -e

echo "Waiting for the database..."
python - <<'PY'
import os
import sys
import time

engine = os.getenv("DB_ENGINE", "sqlite").lower()
if engine != "postgres":
    print("SQLite selected, skipping database wait.")
    sys.exit(0)

import psycopg

attempts = 30
for attempt in range(1, attempts + 1):
    try:
        psycopg.connect(
            dbname=os.getenv("DB_NAME", "hrms"),
            user=os.getenv("DB_USER", "hrms"),
            password=os.getenv("DB_PASSWORD", "hrms"),
            host=os.getenv("DB_HOST", "db"),
            port=os.getenv("DB_PORT", "5432"),
        ).close()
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
