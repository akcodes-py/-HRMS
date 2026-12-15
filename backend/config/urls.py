from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.http import JsonResponse
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView


def health(_request):
    return JsonResponse({"status": "ok", "service": "hrms-api", "version": "1.0.0"})


def health_live(_request):
    return JsonResponse({"status": "alive"})


def health_ready(_request):
    checks = {"database": False, "migrations": False}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        checks["database"] = True
    except Exception:
        checks["database"] = False
    try:
        executor = MigrationExecutor(connection)
        plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
        checks["migrations"] = not plan
    except Exception:
        checks["migrations"] = False
    ready = all(checks.values())
    return JsonResponse(
        {"status": "ready" if ready else "unavailable", "checks": checks},
        status = 200 if ready else 503,
    )


urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/live/", health_live, name="health-live"),
    path("health/ready/", health_ready, name="health-ready"),
    path("api/health/", health, name="health"),
    path("api/health/live/", health_live, name="api-health-live"),
    path("api/health/ready/", health_ready, name="api-health-ready"),
    path("api/", include("accounts.urls")),
    path("api/", include("employees.urls")),
    path("api/", include("attendence.urls")),
    path("api/", include("payroll.urls")),
    path("api/", include("jobs.urls")),
    path("api/", include("audits.urls")),
    path("api/", include("report.urls")),
    path("api/", include("assistant.urls")),
    path("api/", include("integrations.urls")),
    path("api/", include("tenancy.urls")),
    path("api/", include("policies.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
