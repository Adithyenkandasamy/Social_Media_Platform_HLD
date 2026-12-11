"""In-memory test fakes for isolated authentication testing."""

import time
from typing import Any


class FakeAuthRedis:
    """In-memory async Redis stand-in supporting getdel and rate-limit Lua eval."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[Any, float | None]] = {}

    def _purge_if_expired(self, key: str) -> None:
        entry = self._store.get(key)
        if entry is not None and entry[1] is not None and time.monotonic() >= entry[1]:
            del self._store[key]

    async def set(self, key: str, value: Any, ex: int | None = None) -> bool:
        expires_at = (time.monotonic() + ex) if ex is not None else None
        self._store[key] = (value, expires_at)
        return True

    async def get(self, key: str) -> Any | None:
        self._purge_if_expired(key)
        entry = self._store.get(key)
        return entry[0] if entry is not None else None

    async def getdel(self, key: str) -> Any | None:
        self._purge_if_expired(key)
        entry = self._store.pop(key, None)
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

    async def eval(self, _script: str, _numkeys: int, key: str, window: int) -> list[int]:
        """Simulate the atomic INCR + EXPIRE + TTL rate-limit Lua script."""
        self._purge_if_expired(key)
        entry = self._store.get(key)
        if entry is None:
            count = 1
            expires_at = time.monotonic() + int(window)
            self._store[key] = (count, expires_at)
        else:
            count = int(entry[0]) + 1
            expires_at = entry[1]
            self._store[key] = (count, expires_at)
        ttl = max(1, int((expires_at or time.monotonic()) - time.monotonic()))
        return [count, ttl]
