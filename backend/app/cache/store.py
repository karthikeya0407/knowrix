"""Where cached values live. Every store has the same small interface, in async (requests)
and sync (code running in worker threads, such as the embedding model) forms.

A cache must never break a request: a Redis error counts as a miss and is logged once, and
Redis is then left alone for `BREAKER_SECONDS` so an outage does not add a timeout to every
request.
"""

import asyncio
import logging
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Protocol

import redis
import redis.asyncio

from app.core.telemetry import instruments

logger = logging.getLogger(__name__)

BREAKER_SECONDS = 30.0
# Redis answers a local request in well under a millisecond; give up quickly otherwise.
SOCKET_TIMEOUT = 0.25


@dataclass
class CacheStats:
    hits: dict[str, int] = field(default_factory=dict)
    misses: dict[str, int] = field(default_factory=dict)
    errors: int = 0

    def record(self, kind: str, hit: bool) -> None:
        counts = self.hits if hit else self.misses
        counts[kind] = counts.get(kind, 0) + 1
        instruments().cache.add(1, {"kind": kind, "result": "hit" if hit else "miss"})

    def as_dict(self) -> dict:
        kinds = sorted(self.hits.keys() | self.misses.keys())
        return {
            "kinds": {
                kind: {
                    "hits": self.hits.get(kind, 0),
                    "misses": self.misses.get(kind, 0),
                    "hit_rate": round(
                        self.hits.get(kind, 0)
                        / max(1, self.hits.get(kind, 0) + self.misses.get(kind, 0)),
                        3,
                    ),
                }
                for kind in kinds
            },
            "errors": self.errors,
        }


class Cache(Protocol):
    name: str
    stats: CacheStats

    async def get(self, key: str) -> bytes | None: ...

    async def set(self, key: str, value: bytes, ttl_seconds: float) -> None: ...

    def get_sync(self, key: str) -> bytes | None: ...

    def set_sync(self, key: str, value: bytes, ttl_seconds: float) -> None: ...


class NullCache:
    """Caching switched off."""

    name = "none"

    def __init__(self) -> None:
        self.stats = CacheStats()

    async def get(self, key: str) -> bytes | None:
        return None

    async def set(self, key: str, value: bytes, ttl_seconds: float) -> None:
        return None

    def get_sync(self, key: str) -> bytes | None:
        return None

    def set_sync(self, key: str, value: bytes, ttl_seconds: float) -> None:
        return None


class MemoryCache:
    """In this process only (tests, a single process without Redis). The oldest entries go
    first when `max_items` is reached."""

    name = "memory"

    def __init__(self, max_items: int = 10_000) -> None:
        self.stats = CacheStats()
        self.max_items = max_items
        self._items: OrderedDict[str, tuple[float, bytes]] = OrderedDict()
        self._lock = threading.Lock()

    def get_sync(self, key: str) -> bytes | None:
        with self._lock:
            found = self._items.get(key)
            if found is None:
                return None
            expires, value = found
            if expires < time.monotonic():
                del self._items[key]
                return None
            self._items.move_to_end(key)
            return value

    def set_sync(self, key: str, value: bytes, ttl_seconds: float) -> None:
        with self._lock:
            self._items[key] = (time.monotonic() + ttl_seconds, value)
            self._items.move_to_end(key)
            while len(self._items) > self.max_items:
                self._items.popitem(last=False)

    async def get(self, key: str) -> bytes | None:
        return self.get_sync(key)

    async def set(self, key: str, value: bytes, ttl_seconds: float) -> None:
        self.set_sync(key, value, ttl_seconds)


class RedisCache:
    """Redis (the same server as the job queue, its own key prefix `knowrix:cache:`)."""

    name = "redis"
    PREFIX = "knowrix:cache:"

    def __init__(self, url: str) -> None:
        self.stats = CacheStats()
        options = {"socket_timeout": SOCKET_TIMEOUT, "socket_connect_timeout": SOCKET_TIMEOUT}
        self._async = redis.asyncio.Redis.from_url(url, **options)
        self._sync = redis.Redis.from_url(url, **options)
        self._open_after = 0.0

    def _available(self) -> bool:
        return time.monotonic() >= self._open_after

    def _failed(self, exc: Exception) -> None:
        self.stats.errors += 1
        if self._available():
            logger.warning(
                "cache unavailable; continuing without it",
                extra={"error_type": type(exc).__name__, "retry_in_s": BREAKER_SECONDS},
            )
        self._open_after = time.monotonic() + BREAKER_SECONDS

    async def get(self, key: str) -> bytes | None:
        if not self._available():
            return None
        try:
            return await self._async.get(self.PREFIX + key)
        except redis.RedisError as exc:
            self._failed(exc)
            return None

    async def set(self, key: str, value: bytes, ttl_seconds: float) -> None:
        if not self._available():
            return
        try:
            await self._async.set(self.PREFIX + key, value, px=int(ttl_seconds * 1000))
        except redis.RedisError as exc:
            self._failed(exc)

    def get_sync(self, key: str) -> bytes | None:
        if not self._available():
            return None
        try:
            return self._sync.get(self.PREFIX + key)
        except redis.RedisError as exc:
            self._failed(exc)
            return None

    def set_sync(self, key: str, value: bytes, ttl_seconds: float) -> None:
        if not self._available():
            return
        try:
            self._sync.set(self.PREFIX + key, value, px=int(ttl_seconds * 1000))
        except redis.RedisError as exc:
            self._failed(exc)

    async def close(self) -> None:
        await self._async.aclose()
        self._sync.close()


_pending: set[asyncio.Task] = set()


def store_later(coroutine) -> None:
    """Write a cache entry without making the request wait for it (one round trip less on
    every miss). The task is kept referenced until it ends."""
    task = asyncio.get_running_loop().create_task(coroutine)
    _pending.add(task)
    task.add_done_callback(_pending.discard)


def create_cache(backend: str, url: str) -> Cache:
    if backend == "redis":
        return RedisCache(url)
    if backend == "memory":
        return MemoryCache()
    return NullCache()
