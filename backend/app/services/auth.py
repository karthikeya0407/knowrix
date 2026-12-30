"""Registration, login, token refresh and logout."""

import hmac
import uuid
from datetime import UTC, datetime, timedelta
from typing import NoReturn

from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    AuthenticationError,
    ConflictError,
    InvalidRequestError,
    PermissionDeniedError,
    WrongPasswordError,
)
from app.core.security import (
    burn_password_check_time,
    create_access_token,
    hash_password_async,
    hash_refresh_token,
    new_refresh_token,
    password_needs_rehash,
    verify_password_async,
)
from app.models import RefreshToken, User
from app.repositories.audit import AuditEventRepository
from app.repositories.tokens import RefreshTokenRepository
from app.repositories.users import RoleRepository, UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse

# Every new account gets this role. Roles are created by the database migrations.
DEFAULT_ROLE = "user"

# One message for every login failure, so attackers cannot learn which emails exist.
LOGIN_FAILED = "Incorrect email or password."
SESSION_INVALID = "Your session is no longer valid. Please log in again."
INVITE_NEEDED = (
    "Creating an account here needs an invite code. Ask the owner of this Knowrix for one."
)
SERVER_FULL = "This Knowrix is not taking new accounts. Ask its owner for a place."
WRONG_CURRENT_PASSWORD = "The current password is not right."  # noqa: S105 (a message)
SAME_PASSWORD = "Choose a new password that differs from the current one."  # noqa: S105


class AuthService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.users = UserRepository(session)
        self.roles = RoleRepository(session)
        self.tokens = RefreshTokenRepository(session)
        self.audit = AuditEventRepository(session)

    async def register(self, data: RegisterRequest) -> User:
        # Invite-only servers check the code first, so an uninvited visitor learns nothing,
        # not even whether an email already has an account.
        code = self.settings.registration_invite_code.get_secret_value()
        if code and not hmac.compare_digest((data.invite_code or "").encode(), code.encode()):
            raise PermissionDeniedError(INVITE_NEEDED)
        limit = self.settings.registration_max_users
        if limit and await self.users.count() >= limit:
            raise PermissionDeniedError(SERVER_FULL)
        if await self.users.get_by_email(data.email) is not None:
            raise ConflictError("An account with this email already exists.")
        role = await self.roles.get_by_name(DEFAULT_ROLE)
        if role is None:
            raise RuntimeError(f"Role {DEFAULT_ROLE!r} is missing: run the database migrations")

        user = await self.users.add(
            User(
                email=data.email,
                password_hash=await hash_password_async(data.password),
                full_name=data.full_name,
                role=role,
            )
        )
        await self.audit.record("auth.registered", actor_id=user.id)
        await self.session.commit()
        return user

    async def login(self, data: LoginRequest) -> TokenResponse:
        user = await self.users.get_by_email(data.email)
        if user is None:
            await run_in_threadpool(burn_password_check_time, data.password)
            await self._fail("auth.login_failed", None, "unknown_email")
        if not await verify_password_async(user.password_hash, data.password):
            await self._fail("auth.login_failed", user.id, "wrong_password")
        # Checked after the password, so a disabled account looks like any other failure.
        if not user.is_active:
            await self._fail("auth.login_failed", user.id, "inactive_account")

        if password_needs_rehash(user.password_hash):
            user.password_hash = await hash_password_async(data.password)
        user.last_login_at = datetime.now(UTC)
        tokens = await self._issue_tokens(user.id, family_id=uuid.uuid4())
        await self.audit.record("auth.login_succeeded", actor_id=user.id)
        await self.session.commit()
        return tokens

    async def refresh(self, refresh_token: str) -> TokenResponse:
        """Swap a valid refresh token for a new pair (rotation). Each token works only once."""
        now = datetime.now(UTC)
        stored = await self.tokens.get_by_hash_for_update(hash_refresh_token(refresh_token))
        if stored is None:
            raise AuthenticationError(SESSION_INVALID)
        if stored.revoked_at is not None:
            # A token that was already used or logged out is being used again: assume it
            # was stolen and end the whole session for everyone holding it.
            await self.tokens.revoke_family(stored.family_id, now)
            await self._fail(
                "auth.refresh_token_reused", stored.user_id, "token_reused", SESSION_INVALID
            )
        user = await self.users.get(stored.user_id)
        if stored.expires_at <= now or user is None or not user.is_active:
            raise AuthenticationError(SESSION_INVALID)

        stored.revoked_at = now
        tokens = await self._issue_tokens(user.id, family_id=stored.family_id)
        await self.session.commit()
        return tokens

    async def change_password(self, user: User, current: str, new: str) -> TokenResponse:
        """Set a new password and end every session of the account (KI-108). Returns a new
        session for the device that made the change."""
        if not await verify_password_async(user.password_hash, current):
            await self.audit.record(
                "auth.password_change_failed", actor_id=user.id, details={"reason": "wrong"}
            )
            await self.session.commit()
            raise WrongPasswordError(WRONG_CURRENT_PASSWORD)
        if current == new:
            raise InvalidRequestError(SAME_PASSWORD)
        user.password_hash = await hash_password_async(new)
        await self._end_sessions(user, "auth.password_changed")
        tokens = await self._issue_tokens(user.id, family_id=uuid.uuid4())
        await self.session.commit()
        return tokens

    async def logout_everywhere(self, user: User) -> None:
        """End every session of the account, on every device, this one included (KI-108)."""
        await self._end_sessions(user, "auth.logged_out_everywhere")
        await self.session.commit()

    async def _end_sessions(self, user: User, action: str) -> None:
        now = datetime.now(UTC)
        user.sessions_valid_after = now  # access tokens issued before now are refused
        await self.tokens.revoke_all_for_user(user.id, now)
        await self.audit.record(action, actor_id=user.id)

    async def logout(self, refresh_token: str) -> None:
        """End the session the refresh token belongs to. Unknown tokens are ignored."""
        stored = await self.tokens.get_by_hash_for_update(hash_refresh_token(refresh_token))
        if stored is None or stored.revoked_at is not None:
            return
        await self.tokens.revoke_family(stored.family_id, datetime.now(UTC))
        await self.audit.record("auth.logout", actor_id=stored.user_id)
        await self.session.commit()

    async def _issue_tokens(self, user_id: uuid.UUID, family_id: uuid.UUID) -> TokenResponse:
        refresh_token = new_refresh_token()
        await self.tokens.add(
            RefreshToken(
                user_id=user_id,
                token_hash=hash_refresh_token(refresh_token),
                family_id=family_id,
                expires_at=datetime.now(UTC)
                + timedelta(days=self.settings.refresh_token_expire_days),
            )
        )
        return TokenResponse(
            access_token=create_access_token(user_id, self.settings),
            refresh_token=refresh_token,
            expires_in=self.settings.access_token_expire_minutes * 60,
        )

    async def _fail(
        self, action: str, actor_id: uuid.UUID | None, reason: str, message: str = LOGIN_FAILED
    ) -> NoReturn:
        """Record a failed attempt (saved even though the request fails), then refuse it."""
        await self.audit.record(action, actor_id=actor_id, details={"reason": reason})
        await self.session.commit()
        raise AuthenticationError(message)
