"""One database session per request, and the rule for transactions."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Give each request its own session, and always clean it up afterwards.

    Transaction rule: nothing is saved until code calls `await session.commit()`.
    If the request fails before that, every change is rolled back, so a failed
    request never leaves half-finished data behind.
    """
    async with request.app.state.database.session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


# Use this in an endpoint's parameters: `session: SessionDep`.
# scope="function": the session closes as soon as the endpoint has returned and its response
# is built, before the response is sent and before background tasks run. With the default
# scope FastAPI would close it only after the background tasks, so every upload would keep a
# pooled connection for its whole processing run, and a burst of uploads would exhaust the
# pool (TECHNICAL_DECISIONS TD-078).
SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]
