# WORKFLOWS.md

Runbooks for developing, testing, debugging and deploying PeopleOS. Every command is meant to
be copy-pasteable on this machine (Windows, PowerShell). If a workflow changes, change this file
in the same commit.

## 1. First-time setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
Copy-Item .env.example .env        # then fill SECRET_KEY and provider keys

cd ..\frontend
npm ci
```

## 2. Daily development loop
```powershell
# Backend on :8000 with the local SQLite file
cd backend
$env:DB_ENGINE='sqlite'; $env:DATABASE_URL=''
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000

# Frontend on :5174 proxying to the backend
cd frontend
$env:VITE_PROXY_TARGET='http://127.0.0.1:8000'
npm run dev -- --port 5174 --host 127.0.0.1
```

## 3. Testing
```powershell
cd backend
$env:DB_ENGINE='sqlite'; $env:DATABASE_URL=''
.\.venv\Scripts\python.exe -m pytest -q                  # full suite
.\.venv\Scripts\python.exe -m pytest report -q           # one app
.\.venv\Scripts\python.exe -m pytest -q -k cache         # one topic
.\.venv\Scripts\python.exe -m pytest -q -x --tb=short    # stop at first failure
```
Rules:
- New behaviour ships with a test in the app's `tests.py` (or `test_*.py`).
- Security and tenancy changes require a negative test (wrong tenant, wrong role, missing context).
- Cached aggregates require a test proving the cache is *bypassed after a write*.
- `pytest` migrates its own database; never point it at the demo database.
- The concurrency test is skipped on SQLite by design — CI runs it on PostgreSQL.

## 4. Static checks
```powershell
cd backend
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m bandit -r . -ll -x ./.venv
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py check --deploy

cd ..\frontend
npm run lint
npm run build
```

## 5. Debugging
Order of attack — cheapest signal first:
1. **Reproduce with the request id.** Every response carries `X-Request-ID`; grep the backend logs
   for it and you get the whole request line.
   ```powershell
   docker compose logs backend --tail 200 | Select-String "req=<id>"
   ```
2. **Is it slow or broken?** Check `/api/health/live/` and `/api/health/ready/` first. A slow page
   with a fast health probe is an endpoint problem, not a platform problem.
3. **Measure in the browser**, not by guessing: DevTools → Network → sort by time. Backend time is
   visible per call; anything above 500 ms is a regression against the budget.
4. **Inside Django**, time the view without HTTP noise:
   ```powershell
   docker compose exec -T backend python manage.py shell -c "import time; from rest_framework.test import APIClient; from accounts.models import User; c = APIClient(); c.force_authenticate(User.objects.filter(role='HR').first()); t = time.time(); r = c.get('/api/reports/dashboard/', HTTP_HOST='127.0.0.1'); print(r.status_code, round((time.time()-t)*1000), 'ms')"
   ```
   If Django is fast but the browser is slow, the time is in connection setup, TLS, concurrency or
   the cache — not in the query.
   **Measure the same call twice.** The first call a freshly started gunicorn thread serves pays the
   MySQL connect and Redis TLS handshake and can be 1–3 s; the second is 6–400 ms. If the second call
   is fast and the endpoint is cheap by design, it is a cold-request artifact, not a slow endpoint.
5. **Tenancy errors** (`TenantContextMissingError`) mean a query ran without an active tenant:
   check the middleware order in `MIDDLEWARE` and whether the view uses `.unscoped` accidentally.
6. **Stale aggregates** after a write mean the cache generation did not bump: confirm the write
   returned < 400 and that the path is not in `CacheInvalidationMiddleware.SKIP_PREFIXES`.
7. **Cache down?** `core/cache.py` fails open and logs `cache read failed`. A page that works but
   is slow is the correct behaviour; a page that 500s is a bug in the call site.

## 6. Database operations
```powershell
# Migrate inside the running stack
docker compose exec backend python manage.py migrate

# Seed / reset demo data
docker compose exec backend python manage.py seed_demo_data
# destructive reset (local only)
$env:SEED_DEMO='true'; $env:SEED_DEMO_FLUSH='true'; docker compose up -d backend

# Verify the audit chain
docker compose exec backend python manage.py verify_audit_chain

# Pre-build the cached aggregates so the first page view is fast
docker compose exec backend python manage.py warm_cache
```
Rules: migrations are forward-only and backward compatible. To rename/remove a column, deploy the
adding migration first, backfill, then remove in a later release.

## 7. Deployment (local Docker stack)
```powershell
$env:WEB_PORT='8090'
$env:SECRET_KEY='hrms-local-deploy-key-2026'
$env:SEED_DEMO='false'
$env:SEED_DEMO_FLUSH='false'
docker compose up --build -d
docker compose ps
```
Post-deploy verification:
```powershell
docker compose exec backend python manage.py warm_cache
(Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8090/api/health/live/).StatusCode   # 200
(Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8090/api/health/ready/).StatusCode  # 200
```
Then open `/dashboard`, `/natt-ai`, `/meetings`, `/analytics`, `/audit-logs` at 1920×1080 and
confirm no spinner remains after the page settles.

Environment notes:
- `backend/.env` is mounted into the backend container via `env_file`; changing it needs a container
  recreate, not a rebuild.
- Redis credentials live only in `backend/.env` (`REDIS_CACHE_URL=rediss://...`). Blank it to fall
  back to the per-worker memory cache.
- `ALLOWED_HOSTS` must include the host you browse with, otherwise you get `DisallowedHost`.

## 8. Rollback
```powershell
docker compose down
git checkout <last-known-good>
docker compose up --build -d
```
Data rollback: restore the MySQL volume snapshot; never hand-edit audit rows — a tampered chain
fails `verify_audit_chain` and is reported as an integrity flag.

## 9. Demo video pipeline
Only run this after the app is healthy and the screens are fully loaded.
```powershell
# 1. Capture 1920x1080 dark screenshots of each page into the temp frames folder.
#    Use viewport emulation at 1920x1080 with deviceScaleFactor 1 and a "css"-scaled
#    screenshot: that gives a native 1920 CSS layout at DPR 1 (no 25% magnification).
#    Wait for the readiness gate: no spinner/skeleton, API resource count stable,
#    dark theme applied and scrollbars hidden.
# 2. Copy the shots into the work folder and regenerate scene HTML
Copy-Item "$env:TEMP\opencode\frames\shot-*.png" "brag-output-2026-12-14-195428\work" -Force
.\backend\.venv\Scripts\python.exe "brag-output-2026-12-14-195428\work\make_scenes.py"

# 3. Screenshot the scene HTML at 1920x1080, copy back as s1..s9.png
# 4. Assemble with the GLOBAL python (imageio_ffmpeg lives there)
Push-Location "brag-output-2026-12-14-195428\work"
& "C:\Python314\python.exe" assemble_v4.py
& "C:\Python314\python.exe" bake_poster.py
Pop-Location

# 5. Publish
Copy-Item "brag-output-2026-12-14-195428\brag.mp4" "brag-output\brag.mp4" -Force
Copy-Item "brag-output-2026-12-14-195428\brag.jpg" "brag-output\brag.jpg" -Force
```
Verify before publishing: `ffmpeg -ss 9 -i brag.mp4 -frames:v 1 frame.png` and confirm the frame is
a loaded page (no spinner/skeleton), full frame, sidebar ≈ 310/1920 px.

## 10. Release checklist
- [ ] `AGENTS.md` §9 checks pass locally
- [ ] CI green (backend + frontend jobs)
- [ ] `MEMORY.md` / `DECISIONS.md` / `WORKFLOWS.md` updated for this change
- [ ] No secret, token or Redis URL added to a tracked file
- [ ] Health probes 200 after deploy, pages loaded at 1920×1080
- [ ] Migrations applied and `verify_audit_chain` clean
- [ ] Performance budget respected on the pages touched (Network panel, p95 < 500 ms)
