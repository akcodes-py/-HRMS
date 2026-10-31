"""Per-user chat retention.

Each conversation expires independently: once a thread has had no activity for
``NATT_AI["RETENTION_DAYS"]`` days it is deleted with all of its messages.
"""

from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from assistant.models import Conversation


def cutoff():
    return timezone.now() - timedelta(days=settings.NATT_AI["RETENTION_DAYS"])


def prune_expired(user=None):
    """Delete expired threads for one user (or the whole system)."""
    queryset = Conversation.objects.filter(last_activity__lt=cutoff())
    if user is not None:
        queryset = queryset.filter(user=user)
    deleted, _ = queryset.delete()
    return deleted
