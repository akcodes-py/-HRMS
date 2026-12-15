from django.core.management.base import BaseCommand

from audits.chain import verify_chain
from tenancy.models import Organization


class Command(BaseCommand):
    help = "Verify the SHA-256 hash chain of every tenant's audit log."

    def handle(self, *args, **options):
        failures = 0
        for tenant in Organization.objects.all():
            valid, message = verify_chain(tenant)
            label = "OK" if valid else "TAMPERED"
            self.stdout.write(f"{tenant.slug}: {label} - {message}")
            if not valid:
                failures += 1
        if failures:
            self.stderr.write(self.style.ERROR(f"{failures} audit chain(s) failed verification."))
            raise SystemExit(1)
        self.stdout.write(self.style.SUCCESS("All audit chains verified."))
