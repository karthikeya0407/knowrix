"""Database access for refresh tokens."""

import uuid
from datetime import datetime

from sqlalchemy import select, update

from app.models import RefreshToken
from app.repositories.base import Repository


class RefreshTokenRepository(Repository[RefreshToken]):
    model = RefreshToken

    async def get_by_hash_for_update(self, token_hash: str) -> RefreshToken | None:
        """Find a token and lock its row, so two requests cannot use it at the same time."""
        return await self.session.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
        )

    async def revoke_family(self, family_id: uuid.UUID, when: datetime) -> None:
        """Revoke every still-active token from one login session."""
        await self.session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=when)
        )

    async def revoke_all_for_user(self, user_id: uuid.UUID, when: datetime) -> None:
        """Revoke every still-active token of one user: signs them out everywhere."""
        await self.session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=when)
        )
