from rest_framework.throttling import UserRateThrottle

from config.throttling import LocalCacheThrottleMixin


class NattAIThrottle(LocalCacheThrottleMixin, UserRateThrottle):
    """Per-account throttle so one user cannot drain the shared Groq quota."""

    scope = "natt_ai"
