"""Asynchronous Redis connection pool and client lifecycle."""

import logging

from fastapi import Request
from redis.asyncio import ConnectionPool, Redis
from redis.exceptions import RedisError

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError

logger = logging.getLogger(__name__)


def create_redis_pool(settings: Settings) -> ConnectionPool:
    """Create an async Redis connection pool from application settings."""
    return ConnectionPool.from_url(
        settings.effective_redis_url,
        max_connections=settings.REDIS_MAX_CONNECTIONS,
        socket_timeout=settings.REDIS_SOCKET_TIMEOUT,
        socket_connect_timeout=settings.REDIS_SOCKET_CONNECT_TIMEOUT,
        decode_responses=True,
    )


def create_redis_client(pool: ConnectionPool) -> Redis:
    """Create an async Redis client backed by the given connection pool."""
    return Redis(connection_pool=pool)


async def check_redis_health(client: Redis) -> bool:
    """Verify Redis connectivity via PING without exposing credentials."""
    try:
        result = await client.ping()
        return bool(result)
    except (RedisError, OSError) as exc:
        logger.warning("Redis health check failed: %s", type(exc).__name__)
        return False


async def close_redis_client(client: Redis, pool: ConnectionPool) -> None:
    """Close the async Redis client and disconnect its connection pool."""
    await client.aclose()
    await pool.disconnect()


async def get_redis_client(request: Request) -> Redis:
    """FastAPI dependency returning the application's async Redis client."""
    client: Redis | None = getattr(request.app.state, "redis_client", None)
    if client is None:
        raise ServiceUnavailableError("Redis client is not initialized.")
    return client
