"""Management command: change a role, or turn an account off, for whoever runs the server
(KI-016).

The API has no way to make someone an administrator, on purpose: a role change needs access
to the server and its database settings, not just a login. Run from the backend folder:

    uv run python -m app.admin grant someone@example.com
    uv run python -m app.admin revoke someone@example.com
    uv run python -m app.admin disable someone@example.com
    uv run python -m app.admin enable someone@example.com

`revoke` gives the account the `user` role back. `disable` stops the account at once: its
next request is refused and every session it has is ended; `enable` lets it sign in again.
Every change is written to the audit log (`user.role_changed`, `user.disabled`,
`user.enabled`, with `via: command`).
"""

import argparse
import asyncio
import sys
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import Settings, get_settings
from app.db.postgres import build_database_url
from app.models import Role, User
from app.repositories.audit import AuditEventRepository
from app.repositories.tokens import RefreshTokenRepository
from app.services.documents import ADMIN_ROLE

USER_ROLE = "user"


class RoleChangeError(Exception):
    """The account or the role does not exist (the message says which)."""


async def set_role(session: AsyncSession, email: str, role_name: str) -> tuple[str, str]:
    """Give the account `role_name`. Returns (old role, new role); unchanged if equal."""
    user = await session.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        raise RoleChangeError("No account has this email address.")
    role = await session.scalar(select(Role).where(Role.name == role_name))
    if role is None:
        raise RoleChangeError(f"The role {role_name!r} does not exist.")
    old = await session.scalar(select(Role.name).where(Role.id == user.role_id))
    if user.role_id != role.id:
        user.role_id = role.id
        await AuditEventRepository(session).record(
            "user.role_changed",
            target_type="user",
            target_id=user.id,
            details={"from": old, "to": role_name, "via": "command"},
        )
        await session.commit()
    return old or "", role_name


async def set_active(session: AsyncSession, email: str, active: bool) -> tuple[str, str]:
    """Turn the account on or off. Returns (old state, new state): "enabled" or "disabled".
    Turning it off also ends every session it has."""
    user = await session.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        raise RoleChangeError("No account has this email address.")
    old = "enabled" if user.is_active else "disabled"
    new = "enabled" if active else "disabled"
    if user.is_active != active:
        user.is_active = active
        if not active:
            await RefreshTokenRepository(session).revoke_all_for_user(user.id, datetime.now(UTC))
        await AuditEventRepository(session).record(
            f"user.{new}", target_type="user", target_id=user.id, details={"via": "command"}
        )
        await session.commit()
    return old, new


async def _run(
    settings: Settings, change: Callable[[AsyncSession], Awaitable[tuple[str, str]]]
) -> tuple[str, str]:
    engine = create_async_engine(build_database_url(settings), poolclass=NullPool)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            return await change(session)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.admin", description=__doc__.split("\n")[0])
    parser.add_argument(
        "action",
        choices=("grant", "revoke", "disable", "enable"),
        help="grant: administrator; revoke: user; disable/enable: turn the account off or on",
    )
    parser.add_argument("email")
    args = parser.parse_args(argv)
    if args.action in ("grant", "revoke"):
        role = ADMIN_ROLE if args.action == "grant" else USER_ROLE
        what = "Role"

        async def change(session: AsyncSession) -> tuple[str, str]:
            return await set_role(session, args.email, role)
    else:
        what = "Account"

        async def change(session: AsyncSession) -> tuple[str, str]:
            return await set_active(session, args.email, args.action == "enable")

    try:
        old, new = asyncio.run(_run(get_settings(), change), loop_factory=asyncio.SelectorEventLoop)
    except RoleChangeError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"{what} unchanged: {new}." if old == new else f"{what} changed from {old} to {new}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
