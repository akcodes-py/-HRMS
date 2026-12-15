import pytest
from django.conf import settings
from django.core.cache import cache


def _is_local_cache():
    backend = settings.CACHES.get("default", {}).get("BACKEND", "")
    return backend.endswith("LocMemCache")


@pytest.fixture(autouse = True)
def clear_local_cache_between_tests():
    if not _is_local_cache():
        yield
        return
    cache.clear()
    yield
    cache.clear()
