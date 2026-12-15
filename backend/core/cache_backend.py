"""Redis cache backend that cannot break a request.

Django's Redis backend raises on a slow or unreachable server, and the default
cache is also used by DRF throttling, so a stalled Redis would turn every
throttled endpoint into a 500. Every primitive here degrades to "cache miss" and
logs once per failure instead.
"""

import logging

from django.core.cache.backends.redis import RedisCache

logger = logging.getLogger(__name__)


class FailOpenRedisCache(RedisCache):
    def _guard(self, name, operation, fallback, *args, **kwargs):
        try:
            return operation(*args, **kwargs)
        except Exception as exc:
            logger.warning("cache %s failed error=%s", name, exc)
            return fallback

    def get(self, key, default = None, version = None):
        return self._guard("get", super().get, default, key, default, version)

    def get_many(self, keys, version = None):
        return self._guard("get_many", super().get_many, {}, keys, version)

    def set(self, key, value, timeout = None, version = None):
        return self._guard("set", super().set, False, key, value, timeout, version)

    def set_many(self, data, timeout = None, version = None):
        return self._guard("set_many", super().set_many, [], data, timeout, version)

    def add(self, key, value, timeout = None, version = None):
        return self._guard("add", super().add, False, key, value, timeout, version)

    def delete(self, key, version = None):
        return self._guard("delete", super().delete, False, key, version)

    def delete_many(self, keys, version = None):
        return self._guard("delete_many", super().delete_many, False, keys, version)

    def incr(self, key, delta = 1, version = None):
        return self._guard("incr", super().incr, 0, key, delta, version)

    def decr(self, key, delta = 1, version = None):
        return self._guard("decr", super().decr, 0, key, delta, version)

    def has_key(self, key, version = None):
        return self._guard("has_key", super().has_key, False, key, version)

    def touch(self, key, timeout = None, version = None):
        return self._guard("touch", super().touch, False, key, timeout, version)
