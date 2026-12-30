"""How many answers one user may have being written at the same time (2026-12-30, KI-107).

The daily spending limit is checked before an answer starts and its cost is known only at the
end, so many questions sent at once could all pass the check. A slot is taken before the check
and given back when the answer is saved or abandoned, which bounds how far the limit can be
passed. Counted in Redis when the cache uses it (shared by every server process), else in this
process. A slot left behind by a crashed process expires after `SLOT_SECONDS`. If Redis cannot
be reached the answer is let through, like the rate limits (KI-075).
"""

import logging
import threading
import time
from typing import Literal

import redis
import redis.asyncio

logger = logging.getLogger(__name__)

# Longer than any answer may take (the model's deadline plus saving it).
SLOT_SECONDS = 600


class AnswerSlots:
    def __init__(self, limit: int, backend: Literal["redis", "memory"], url: str = "") -> None:
        self.limit = limit
        self._redis = (
            redis.asyncio.Redis.from_url(url, socket_timeout=0.25, socket_connect_timeout=0.25)
            if backend == "redis" and limit
            else None
        )
        self._counts: dict[str, tuple[float, int]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _key(subject: str) -> str:
        return f"knowrix:answers:{subject}"

    async def acquire(self, subject: str) -> bool:
        """Take a slot. False when the user already has `limit` answers being written."""
        if not self.limit:
            return True
        if self._redis is None:
            with self._lock:
                expires, count = self._counts.get(subject, (0.0, 0))
                if expires < time.time():
                    count = 0
                if count >= self.limit:
                    return False
                self._counts[subject] = (time.time() + SLOT_SECONDS, count + 1)
                return True
        key = self._key(subject)
        try:
            async with self._redis.pipeline(transaction=True) as pipe:
                pipe.incr(key)
                pipe.expire(key, SLOT_SECONDS)
                count, _ = await pipe.execute()
            if int(count) > self.limit:
                await self._redis.decr(key)
                return False
        except redis.RedisError as exc:
            logger.warning(
                "answer slots unavailable; the answer is let through",
                extra={"error_type": type(exc).__name__},
            )
        return True

    async def release(self, subject: str) -> None:
        """Give a slot back."""
        if not self.limit:
            return
        if self._redis is None:
            with self._lock:
                expires, count = self._counts.get(subject, (0.0, 0))
                if count <= 1 or expires < time.time():
                    self._counts.pop(subject, None)
                else:
                    self._counts[subject] = (expires, count - 1)
            return
        key = self._key(subject)
        try:
            if int(await self._redis.decr(key)) <= 0:
                await self._redis.delete(key)
        except redis.RedisError as exc:
            logger.warning(
                "could not give an answer slot back", extra={"error_type": type(exc).__name__}
            )

    async def close(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()
