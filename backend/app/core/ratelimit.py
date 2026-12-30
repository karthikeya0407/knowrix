"""Rate limits (Phase 16, TD-088): how many requests one client may make to an expensive or
sensitive endpoint group in a time window. Over the limit: 429 `rate_limited` with a
`Retry-After` header.

- by **IP address** for logging in, registering and refreshing tokens (guessing passwords);
- by **account** for wrong passwords (`login_failures`): behind a shared proxy (Vercel) many
  visitors share one address, and guesses spread over many addresses must still be stopped.
  Only failures count; once an account reaches the limit, every login to it waits for the
  window to end, the right password included;
- by **user** for uploads, searches, answers (they cost money), chunk previews (CPU) and
  evaluation runs.

Counting uses fixed windows (`INCR` and `EXPIRE` in Redis, shared by every server process) or,
without Redis, memory (one process). If Redis cannot be reached the request is let through and
a warning logged: an outage of the counter must not take the API down (KNOWN_ISSUES).
The client's address is the connection's own (no `X-Forwarded-For`: behind a proxy, configure
the proxy to pass the real address, Phase 20).
"""

import hashlib
import logging
import re
import threading
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

import redis
import redis.asyncio
from fastapi import Depends, Request

from app.core.exceptions import AppError
from app.core.telemetry import instruments

logger = logging.getLogger(__name__)

_RULE = re.compile(r"^\s*(\d+)\s*/\s*(second|minute|hour|day)\s*$")
_SECONDS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}
BREAKER_SECONDS = 30.0


class RateLimitedError(AppError):
    status_code = 429
    code = "rate_limited"

    def __init__(self, retry_after: int) -> None:
        super().__init__("Too many requests. Try again later.")
        self.headers = {"Retry-After": str(retry_after)}


@dataclass(frozen=True)
class Rule:
    limit: int
    window: int  # seconds


def parse_rule(text: str) -> Rule:
    """ "20/minute" → 20 requests per 60 seconds."""
    match = _RULE.match(text)
    if match is None or int(match.group(1)) < 1:
        raise ValueError(
            f"rate limit {text!r} must look like '20/minute' (second, minute, hour, day)"
        )
    return Rule(int(match.group(1)), _SECONDS[match.group(2)])


class RateLimiter:
    def __init__(self, rules: dict[str, str], backend: Literal["redis", "memory"], url: str = ""):
        self.rules = {name: parse_rule(text) for name, text in rules.items()}
        self.backend = backend
        self.rejected: dict[str, int] = {}
        self.errors = 0
        self._redis = (
            redis.asyncio.Redis.from_url(url, socket_timeout=0.25, socket_connect_timeout=0.25)
            if backend == "redis"
            else None
        )
        self._counts: dict[str, tuple[float, int]] = {}
        self._lock = threading.Lock()
        self._open_after = 0.0

    def _window(self, rule: Rule, group: str, subject: str) -> tuple[str, int]:
        """The counter's key for the current window, and the seconds until it ends."""
        now = time.time()
        window = int(now // rule.window)
        retry_after = max(1, int((window + 1) * rule.window - now) + 1)
        return f"knowrix:rl:{group}:{subject}:{window}", retry_after

    def _reject(self, group: str, retry_after: int) -> None:
        self.rejected[group] = self.rejected.get(group, 0) + 1
        instruments().rate_limited.add(1, {"group": group})
        raise RateLimitedError(retry_after)

    async def hit(self, group: str, subject: str) -> None:
        """Count one request; raise RateLimitedError when over the group's limit."""
        rule = self.rules.get(group)
        if rule is None:
            return
        key, retry_after = self._window(rule, group, subject)
        count = await self._count(key, rule.window)
        if count is not None and count > rule.limit:
            self._reject(group, retry_after)

    async def record(self, group: str, subject: str) -> None:
        """Count one event (a wrong password, say) without refusing anything."""
        rule = self.rules.get(group)
        if rule is not None:
            key, _ = self._window(rule, group, subject)
            await self._count(key, rule.window)

    async def ensure_open(self, group: str, subject: str) -> None:
        """Raise RateLimitedError if `subject` already reached the group's limit in this
        window; counts nothing."""
        rule = self.rules.get(group)
        if rule is None:
            return
        key, retry_after = self._window(rule, group, subject)
        count = await self._read(key)
        if count is not None and count >= rule.limit:
            self._reject(group, retry_after)

    async def _read(self, key: str) -> int | None:
        if self._redis is None:
            with self._lock:
                expires, count = self._counts.get(key, (0.0, 0))
                return count if expires >= time.time() else 0
        if time.monotonic() < self._open_after:
            return None
        try:
            value = await self._redis.get(key)
        except redis.RedisError as exc:
            self.errors += 1
            logger.warning(
                "rate limits unavailable; requests are let through",
                extra={"error_type": type(exc).__name__},
            )
            self._open_after = time.monotonic() + BREAKER_SECONDS
            return None
        return int(value) if value is not None else 0

    async def _count(self, key: str, window: int) -> int | None:
        if self._redis is None:
            with self._lock:
                expires, count = self._counts.get(key, (0.0, 0))
                if expires < time.time():
                    count = 0
                    # Forget finished windows now and then, so memory stays small.
                    if len(self._counts) > 10_000:
                        self._counts = {
                            k: v for k, v in self._counts.items() if v[0] >= time.time()
                        }
                self._counts[key] = (time.time() + window, count + 1)
                return count + 1
        if time.monotonic() < self._open_after:
            return None
        try:
            async with self._redis.pipeline(transaction=True) as pipe:
                pipe.incr(key)
                pipe.expire(key, window + 1)
                count, _ = await pipe.execute()
            return int(count)
        except redis.RedisError as exc:
            self.errors += 1
            if time.monotonic() >= self._open_after:
                logger.warning(
                    "rate limits unavailable; requests are let through",
                    extra={"error_type": type(exc).__name__},
                )
            self._open_after = time.monotonic() + BREAKER_SECONDS
            return None

    async def close(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()


def client_address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def account_subject(email: str) -> str:
    """A counter name for one account: a hash, so no email address is stored in Redis."""
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()[:32]


def by_ip(group: str) -> Callable[[Request], Awaitable[None]]:
    """A dependency limiting `group` per client address."""

    async def check(request: Request) -> None:
        limiter: RateLimiter | None = request.app.state.rate_limiter
        if limiter is not None:
            await limiter.hit(group, client_address(request))

    return check


def by_user(group: str) -> Callable[..., Awaitable[None]]:
    """A dependency limiting `group` per logged-in user (it also requires a login)."""
    from app.api.dependencies import CurrentUser

    async def check(request: Request, user: CurrentUser) -> None:
        limiter: RateLimiter | None = request.app.state.rate_limiter
        if limiter is not None:
            await limiter.hit(group, str(user.id))

    return check


def limited(group: str, per: Literal["ip", "user"] = "user") -> Depends:
    return Depends(by_ip(group) if per == "ip" else by_user(group))
