"""Minimal reusable asynchronous Redis cache abstraction."""

import json
import logging
from typing import Any

from fastapi import Depends
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.exceptions import ServiceUnavailableError
from app.infrastructure.redis import get_redis_client

logger = logging.getLogger(__name__)


class RedisCache:
    """Thin async wrapper around Redis for JSON-serialized cache operations."""

    def __init__(self, client: Redis) -> None:
        self._client = client

    async def set(
        self,
        key: str,
        value: Any,
        *,
        ttl_seconds: int | None = None,
    ) -> bool:
        """Store a JSON-serialized value with an optional expiration in seconds."""
        try:
            payload = json.dumps(value)
            if ttl_seconds is not None:
                result = await self._client.set(key, payload, ex=ttl_seconds)
            else:
                result = await self._client.set(key, payload)
            return bool(result)
        except (RedisError, TypeError, ValueError) as exc:
            logger.warning("Redis SET failed for key=%s: %s", key, type(exc).__name__)
            raise ServiceUnavailableError("Cache write operation failed.") from exc

    async def get(self, key: str, default: Any = None) -> Any:
        """Retrieve and deserialize a cached value, returning default if missing."""
        try:
            raw = await self._client.get(key)
        except RedisError as exc:
            logger.warning("Redis GET failed for key=%s: %s", key, type(exc).__name__)
            raise ServiceUnavailableError("Cache read operation failed.") from exc

        if raw is None:
            return default

        try:
            return json.loads(raw)
        except ValueError:
            return raw

    async def delete(self, key: str) -> int:
        """Delete a key from Redis and return the number of keys removed."""
        try:
            return int(await self._client.delete(key))
        except RedisError as exc:
            logger.warning("Redis DELETE failed for key=%s: %s", key, type(exc).__name__)
            raise ServiceUnavailableError("Cache delete operation failed.") from exc

    async def exists(self, key: str) -> bool:
        """Return True if the key exists in Redis."""
        try:
            return bool(await self._client.exists(key))
        except RedisError as exc:
            logger.warning("Redis EXISTS failed for key=%s: %s", key, type(exc).__name__)
            raise ServiceUnavailableError("Cache exists operation failed.") from exc

    async def expire(self, key: str, ttl_seconds: int) -> bool:
        """Set a TTL in seconds on an existing key."""
        try:
            return bool(await self._client.expire(key, ttl_seconds))
        except RedisError as exc:
            logger.warning("Redis EXPIRE failed for key=%s: %s", key, type(exc).__name__)
            raise ServiceUnavailableError("Cache expire operation failed.") from exc

    async def ttl(self, key: str) -> int:
        """Return remaining TTL in seconds (-1 if no expiry, -2 if missing)."""
        try:
            return int(await self._client.ttl(key))
        except RedisError as exc:
            logger.warning("Redis TTL failed for key=%s: %s", key, type(exc).__name__)
            raise ServiceUnavailableError("Cache ttl operation failed.") from exc


async def get_cache(client: Redis = Depends(get_redis_client)) -> RedisCache:
    """FastAPI dependency providing a RedisCache instance."""
    return RedisCache(client)
