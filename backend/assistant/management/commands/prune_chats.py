from django.core.management.base import BaseCommand

from assistant.services.retention import cutoff, prune_expired


class Command(BaseCommand):
    help = "Delete Natt AI conversations whose last activity is past the retention window."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report how many threads would be deleted without deleting them.",
        )

    def handle(self, *args, **options):
        if options["dry_run"]:
            from assistant.models import Conversation

            count = Conversation.objects.filter(last_activity__lt=cutoff()).count()
            self.stdout.write(
                f"{count} conversation(s) older than {cutoff():%d %b %Y %H:%M} would be removed."
            )
            return
        deleted, _ = prune_expired()
        self.stdout.write(self.style.SUCCESS(f"Removed {deleted} expired Natt AI record(s)."))
