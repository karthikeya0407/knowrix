"""Database access for users and roles."""

from sqlalchemy import select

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
