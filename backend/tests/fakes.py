"""Fake versions of real components, so tests run fast and without Docker."""

import asyncio


class FakeDatabase:
    """Stands in for PostgresDatabase and follows the same Database Protocol.

    Set `fail_with` to make ping() raise, or `delay` to make it slow.
    """

    def __init__(self, fail_with: Exception | None = None, delay: float = 0.0) -> None:
        self.fail_with = fail_with
        self.delay = delay
        self.closed = False
        # The health tests never open a session, so there is nothing to hand out.
        self.session_factory = None

    async def ping(self) -> None:
        await asyncio.sleep(self.delay)
        if self.fail_with is not None:
            raise self.fail_with

    async def close(self) -> None:
        self.closed = True
