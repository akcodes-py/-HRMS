from unittest.mock import patch

from django.core.cache import cache
from django.core.cache.backends.redis import RedisCache
from django.test import SimpleTestCase

from core.cache import (
    bump_tenant_generation,
    cached_payload,
    safe_get,
    safe_set,
    tenant_generation,
)
from core.cache_backend import FailOpenRedisCache


class _FakeUser:
    pk = 42
    role = "HR"


class _FakeRequest:
    user = _FakeUser()


class CacheHelperTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_safe_set_and_get_round_trip(self):
        self.assertTrue(safe_set("peopleos-test-key", {"a": 1}, 30))
        self.assertEqual(safe_get("peopleos-test-key"), {"a": 1})

    def test_bump_invalidates_tenant_generation(self):
        before = tenant_generation(9)
        bump_tenant_generation(9)
        after = tenant_generation(9)
        self.assertNotEqual(before, after)

    def test_cached_payload_serves_second_call_from_cache(self):
        calls = []

        def builder():
            calls.append(1)
            return {"value": len(calls)}

        first = cached_payload("test:payload", _FakeRequest(), 30, builder)
        second = cached_payload("test:payload", _FakeRequest(), 30, builder)

        self.assertEqual(first, {"value": 1})
        self.assertEqual(second, {"value": 1})
        self.assertEqual(len(calls), 1)

    def test_invalidation_forces_a_rebuild(self):
        calls = []

        def builder():
            calls.append(1)
            return {"value": len(calls)}

        cached_payload("test:payload", _FakeRequest(), 30, builder)
        bump_tenant_generation(None)
        rebuilt = cached_payload("test:payload", _FakeRequest(), 30, builder)

        self.assertEqual(rebuilt, {"value": 2})


class FailOpenBackendTests(SimpleTestCase):
    def setUp(self):
        self.backend = FailOpenRedisCache("redis://127.0.0.1:6399/0", {})

    def test_get_returns_default_when_backend_raises(self):
        with patch.object(RedisCache, "get", side_effect = TimeoutError("redis down")):
            self.assertIsNone(self.backend.get("missing"))

    def test_set_reports_failure_instead_of_raising(self):
        with patch.object(RedisCache, "set", side_effect = TimeoutError("redis down")):
            self.assertFalse(self.backend.set("key", {"a": 1}, 30))

    def test_throttle_style_incr_does_not_raise(self):
        with patch.object(RedisCache, "incr", side_effect = TimeoutError("redis down")):
            self.assertEqual(self.backend.incr("counter"), 0)
