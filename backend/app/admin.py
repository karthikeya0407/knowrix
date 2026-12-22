"""Management command: give or take away a role, for whoever runs the server (KI-016).

The API has no way to make someone an administrator, on purpose: a role change needs access
to the server and its database settings, not just a login. Run from the backend folder:

    uv run python -m app.admin grant someone@example.com
    uv run python -m app.admin revoke someone@example.com

`revoke` gives the account the `user` role back. Every change is written to the audit log
(`user.role_changed`, with the old and new role and `via: command`).
"""

import argparse
import asyncio
import sys

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import Settings, get_settings
from app.db.postgres import build_database_url
from app.models import Role, User
from app.repositories.audit import AuditEventRepository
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


async def _run(settings: Settings, email: str, role_name: str) -> tuple[str, str]:
    engine = create_async_engine(build_database_url(settings), poolclass=NullPool)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            return await set_role(session, email, role_name)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.admin", description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=("grant", "revoke"), help="grant: administrator")
    parser.add_argument("email")
    args = parser.parse_args(argv)
    role = ADMIN_ROLE if args.action == "grant" else USER_ROLE
    try:
        old, new = asyncio.run(
            _run(get_settings(), args.email, role), loop_factory=asyncio.SelectorEventLoop
        )
    except RoleChangeError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Role unchanged: {new}." if old == new else f"Role changed from {old} to {new}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
