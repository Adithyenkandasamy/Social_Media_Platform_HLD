"""Tests for asynchronous Redis client and RedisCache abstraction."""

import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from redis.asyncio import ConnectionPool, Redis
from redis.exceptions import RedisError

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError
from app.infrastructure.cache import RedisCache
from app.infrastructure.redis import (
    check_redis_health,
    close_redis_client,
    create_redis_client,
    create_redis_pool,
    get_redis_client,
)


class _InMemoryFakeRedis:
    """Minimal in-memory async Redis stand-in for isolated cache unit tests."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[str, float | None]] = {}

    def _purge_if_expired(self, key: str) -> None:
        entry = self._store.get(key)
        if entry is not None and entry[1] is not None and time.monotonic() >= entry[1]:
            del self._store[key]

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        expires_at = (time.monotonic() + ex) if ex is not None else None
        self._store[key] = (value, expires_at)
        return True

    async def get(self, key: str) -> str | None:
        self._purge_if_expired(key)
        entry = self._store.get(key)
        return entry[0] if entry is not None else None

    async def delete(self, key: str) -> int:
        self._purge_if_expired(key)
        return 1 if self._store.pop(key, None) is not None else 0

    async def exists(self, key: str) -> int:
        self._purge_if_expired(key)
        return 1 if key in self._store else 0

    async def expire(self, key: str, seconds: int) -> bool:
        self._purge_if_expired(key)
        entry = self._store.get(key)
        if entry is None:
            return False
        self._store[key] = (entry[0], time.monotonic() + seconds)
        return True

    async def ttl(self, key: str) -> int:
        self._purge_if_expired(key)
        entry = self._store.get(key)
        if entry is None:
            return -2
        if entry[1] is None:
            return -1
        return max(0, int(entry[1] - time.monotonic()))


async def test_redis_pool_client_init_and_cleanup(test_settings: Settings) -> None:
    """Verify Redis pool and client initialization and clean shutdown."""
    pool = create_redis_pool(test_settings)
    client = create_redis_client(pool)
    assert isinstance(pool, ConnectionPool)
    assert isinstance(client, Redis)
    await close_redis_client(client, pool)


async def test_check_redis_health_success_and_failure() -> None:
    """Verify check_redis_health returns True on PING and False on RedisError."""
    healthy_client = MagicMock(spec=Redis)
    healthy_client.ping = AsyncMock(return_value=True)
    assert await check_redis_health(healthy_client) is True

    failing_client = MagicMock(spec=Redis)
    failing_client.ping = AsyncMock(side_effect=RedisError("connection refused"))
    assert await check_redis_health(failing_client) is False


async def test_get_redis_client_raises_when_uninitialized() -> None:
    """Verify get_redis_client raises ServiceUnavailableError if missing."""
    fake_request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(redis_client=None))
    )
    with pytest.raises(ServiceUnavailableError):
        await get_redis_client(fake_request)  # type: ignore[arg-type]


async def test_redis_cache_set_get_delete_exists_and_ttl() -> None:
    """Verify RedisCache CRUD, JSON serialization, and TTL operations."""
    fake_redis = _InMemoryFakeRedis()
    cache = RedisCache(fake_redis)  # type: ignore[arg-type]

    # Missing key returns default
    assert await cache.get("cache:missing") is None
    assert await cache.get("cache:missing", default="fallback") == "fallback"
    assert await cache.exists("cache:item") is False
    assert await cache.ttl("cache:item") == -2

    # SET / GET with JSON object and TTL
    assert await cache.set("cache:item", {"user": "ada", "count": 3}, ttl_seconds=60) is True
    assert await cache.exists("cache:item") is True
    assert await cache.get("cache:item") == {"user": "ada", "count": 3}
    assert 0 <= await cache.ttl("cache:item") <= 60

    # EXPIRE updates TTL
    assert await cache.expire("cache:item", 120) is True
    assert await cache.ttl("cache:item") > 60

    # DELETE removes key
    assert await cache.delete("cache:item") == 1
    assert await cache.exists("cache:item") is False


async def test_redis_cache_ttl_expiration() -> None:
    """Verify expired keys are no longer returned by RedisCache."""
    fake_redis = _InMemoryFakeRedis()
    cache = RedisCache(fake_redis)  # type: ignore[arg-type]

    await cache.set("cache:ephemeral", "value", ttl_seconds=0)
    assert await cache.get("cache:ephemeral") is None
    assert await cache.exists("cache:ephemeral") is False


async def test_redis_cache_wraps_redis_errors() -> None:
    """Verify RedisCache converts RedisError into ServiceUnavailableError."""
    broken_client = MagicMock(spec=Redis)
    broken_client.get = AsyncMock(side_effect=RedisError("timeout"))
    broken_client.set = AsyncMock(side_effect=RedisError("timeout"))

    cache = RedisCache(broken_client)
    with pytest.raises(ServiceUnavailableError):
        await cache.get("cache:key")
    with pytest.raises(ServiceUnavailableError):
        await cache.set("cache:key", "val")
