# Performance standard

## Budgets (demo machine: 8 GB Windows, Docker Desktop, local MySQL)
| Metric | Budget |
| --- | --- |
| API p95 on cached aggregates | ≤ 150 ms |
| API p95 on database-backed reads | ≤ 500 ms |
| Blocking API calls before first meaningful paint | ≤ 2 |
| Page time-to-content | ≤ 1 s |
| Static asset TTFB | ≤ 50 ms |

Anything above budget is a defect with a ticket, not a "nice to have".

## Where time actually goes (measured)
- Page shell and static assets: 10–40 ms. Not the problem, do not optimise it first.
- API calls: 100 ms – 1.2 s before the fix; 2–320 ms inside Django.
- So the cost was connection setup (one MySQL handshake per request) and request queuing (3 sync
  workers), not query complexity.

## Rules
1. `CONN_MAX_AGE` is set for any network database; SQLite stays at 0.
2. Server concurrency must exceed the number of calls a page fires (currently 5 workers × 4 threads).
3. Before adding a cache, measure the endpoint. Cache only what costs more than the cache round trip
   (~50 ms for the remote Redis).
4. Every cache entry has: a tenant-scoped key, a TTL, and generation-based invalidation on write.
5. Never cache: `auth/me`, `assistant/status`, attendance "today", meeting lists, audit rows.
6. A page must render without waiting for a non-critical call; secondary panels load after first paint.
7. Add `select_related` / `prefetch_related` for list endpoints; aggregate in SQL, not in Python.
8. N+1 queries in a list view are a review blocker even if the page feels fast locally.

## Measuring (do this before and after)
```powershell
# Per-endpoint timing inside Django
docker compose exec -T backend python manage.py shell -c "import time; from rest_framework.test import APIClient; from accounts.models import User; c = APIClient(); c.force_authenticate(User.objects.filter(role='HR').first()); t = time.time(); c.get('/api/reports/dashboard/', HTTP_HOST='127.0.0.1'); print(round((time.time()-t)*1000), 'ms')"
```
```js
// In the browser console: per-page API cost
performance.getEntriesByType('resource')
  .filter((e) => e.name.includes('/api/'))
  .map((e) => [e.name.replace(location.origin, ''), Math.round(e.duration)])
  .sort((a, b) => b[1] - a[1])
```
Record the numbers in `MEMORY.md` when they change materially; a budget without a baseline is a wish.

## Regression policy
A change that pushes a budgeted page over budget must either be fixed in the same PR or explicitly
accepted in `DECISIONS.md` with the measured before/after.
