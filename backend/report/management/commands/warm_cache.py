from django.conf import settings
from django.core.management.base import BaseCommand
from django.test import RequestFactory

from accounts.models import User
from core.cache import cached_payload
from core.tenant_context import pop_tenant_context, push_tenant_context
from report.views import AnalyticsOverviewView, DashboardView
from tenancy.models import Organization


class Command(BaseCommand):
    """Pre-build the cached aggregates for every tenant.

    Run after a deploy or a seed so the first visit to the dashboard and the
    analytics screens is served from cache instead of paying the aggregation.
    Dashboard entries are per user, so every HR/ADMIN account in a tenant is
    warmed; analytics entries are tenant-wide and built once.
    """

    help = "Warm dashboard and analytics caches for every tenant."

    ROLES = ["ADMIN", "HR"]

    def add_arguments(self, parser):
        parser.add_argument("--tenant", default="", help = "Limit to one tenant slug.")
        parser.add_argument("--user", default="", help = "Limit to one user email.")

    def handle(self, *args, **options):
        slug = (options.get("tenant") or "").strip()
        email = (options.get("user") or "").strip()
        organizations = Organization.objects.all().order_by("slug")
        if slug:
            organizations = organizations.filter(slug=slug)

        factory = RequestFactory()
        dashboard_view = DashboardView()
        analytics_view = AnalyticsOverviewView()
        warmed = 0

        for organization in organizations:
            users = User.objects.filter(tenant=organization, role__in=self.ROLES).order_by("pk")
            if email:
                users = users.filter(email=email)
            if not users.exists():
                self.stdout.write(f"skip {organization.slug}: no HR user")
                continue

            for user in users:
                request = factory.get("/api/reports/dashboard/")
                request.user = user
                push_tenant_context(request, organization.pk)
                try:
                    cached_payload(
                        "report:dashboard",
                        request,
                        settings.CACHE_DASHBOARD_SECONDS,
                        lambda: dashboard_view._build(request),
                    )
                finally:
                    pop_tenant_context(request)

            request = factory.get("/api/reports/analytics/")
            request.user = users.first()
            push_tenant_context(request, organization.pk)
            try:
                cached_payload(
                    "report:analytics",
                    request,
                    settings.CACHE_ANALYTICS_SECONDS,
                    lambda: analytics_view._build(request),
                    tenant_wide = True,
                )
            finally:
                pop_tenant_context(request)

            warmed += users.count()
            self.stdout.write(f"warmed {organization.slug} ({users.count()} dashboard entr(y/ies))")

        self.stdout.write(self.style.SUCCESS(f"warmed {warmed} dashboard entr(y/ies)"))
