"""Rate throttles backed by a per-worker memory cache.

DRF throttling uses the default cache, which in this deployment is a remote Redis.
Two round trips per request for a counter that is allowed to be approximate is a
bad trade: it adds latency to every call and couples availability of the API to
availability of the cache service. Counters are therefore kept in-process.
"""

from django.core.cache import caches

from rest_framework.throttling import AnonRateThrottle, ScopedRateThrottle, UserRateThrottle


class LocalCacheThrottleMixin:
    def __init__(self):
        super().__init__()
        self.cache = caches["throttle"]


class LocalAnonRateThrottle(LocalCacheThrottleMixin, AnonRateThrottle):
    pass


class LocalUserRateThrottle(LocalCacheThrottleMixin, UserRateThrottle):
    pass


class LocalScopedRateThrottle(LocalCacheThrottleMixin, ScopedRateThrottle):
    pass
