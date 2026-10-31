from rest_framework.throttling import UserRateThrottle


class NattAIThrottle(UserRateThrottle):
    """Per-account throttle so one user cannot drain the shared Groq quota."""

    scope = "natt_ai"
