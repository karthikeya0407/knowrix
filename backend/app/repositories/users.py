"""Database access for users and roles."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.models import Role, User
from app.repositories.base import Repository


class RoleRepository(Repository[Role]):
    model = Role

    async def get_by_name(self, name: str) -> Role | None:
        return await self.session.scalar(select(Role).where(Role.name == name))


class UserRepository(Repository[User]):
    model = User

    async def get_by_email(self, email: str) -> User | None:
        """Emails are stored in lowercase, so the search is lowercased too."""
        return await self.session.scalar(select(User).where(User.email == email.lower()))

    async def get_with_role(self, user_id: uuid.UUID) -> User | None:
        """Find a user and load their role in the same step (relationships are never lazy)."""
        return await self.session.scalar(
            select(User).where(User.id == user_id).options(selectinload(User.role))
        )

    async def count(self) -> int:
        """How many accounts exist (active or not)."""
        return int(await self.session.scalar(select(func.count()).select_from(User)) or 0)
