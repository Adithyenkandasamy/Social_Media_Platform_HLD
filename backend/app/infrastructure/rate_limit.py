"""Atomic Redis-backed rate limiting for security-sensitive endpoints."""

from collections.abc import Awaitable, Callable
import logging

from fastapi import Depends, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError, TooManyRequestsError
from app.infrastructure.redis import get_redis_client

logger = logging.getLogger(__name__)

# Atomic Lua script: increment counter, set expiry on first hit, return [count, ttl]
_RATE_LIMIT_LUA = """
local current = redis.call("INCR", KEYS[1])
if current == 1 then
    redis.call("EXPIRE", KEYS[1], ARGV[1])
end
local ttl = redis.call("TTL", KEYS[1])
return {current, ttl}
"""


def get_client_ip(request: Request, settings: Settings) -> str:
    """Resolve client IP without trusting arbitrary X-Forwarded-For headers."""
    if settings.TRUST_PROXY_HEADERS:
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            first_ip = forwarded_for.split(",")[0].strip()
            if first_ip:
                return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class RedisRateLimiter:
    """Fixed-window atomic rate limiter backed by Redis."""

    def __init__(self, client: Redis) -> None:
        self._client = client

    async def enforce(
        self,
        *,
        scope: str,
        identifier: str,
        limit: int,
        window_seconds: int,
    ) -> None:
        """Increment request counter and raise 429 if limit is exceeded.

        Fails securely with 503 ServiceUnavailableError if Redis is unreachable.
        """
        key = f"rl:{scope}:{identifier}"
        try:
            result = await self._client.eval(_RATE_LIMIT_LUA, 1, key, window_seconds)
            count = int(result[0])
            ttl = max(1, int(result[1]))
        except (RedisError, OSError, TypeError, ValueError) as exc:
            logger.error("Rate limiter Redis failure on scope=%s: %s", scope, type(exc).__name__)
            raise ServiceUnavailableError(
                "Rate limiting service is temporarily unavailable."
            ) from exc

        if count > limit:
            raise TooManyRequestsError(
                "Too many requests. Please try again later.",
                retry_after=ttl,
            )


def rate_limit(
    scope: str,
    *,
    limit_attr: str,
    window_attr: str,
) -> Callable[[Request, Redis], Awaitable[None]]:
    """Create a FastAPI dependency enforcing configurable Redis rate limits."""

    async def _dependency(
        request: Request,
        redis_client: Redis = Depends(get_redis_client),
    ) -> None:
        settings: Settings = request.app.state.settings
        limit = int(getattr(settings, limit_attr))
        window = int(getattr(settings, window_attr))
        client_ip = get_client_ip(request, settings)
        limiter = RedisRateLimiter(redis_client)
        await limiter.enforce(
            scope=scope,
            identifier=client_ip,
            limit=limit,
            window_seconds=window,
        )

    return _dependency
