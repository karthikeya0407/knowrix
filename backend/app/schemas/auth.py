"""Request and response shapes for the authentication endpoints."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field

from app.models import User

# Emails are compared and stored in lowercase (the database enforces it too).
Email = Annotated[EmailStr, Field(max_length=320), AfterValidator(str.lower)]


class RegisterRequest(BaseModel):
    email: Email
    # Length is what makes a password strong. 128 is a limit against huge inputs.
    password: str = Field(min_length=12, max_length=128)
    full_name: str | None = Field(default=None, max_length=200)
    # Needed when the server is invite-only (KNOWRIX_REGISTRATION_INVITE_CODE).
    invite_code: str | None = Field(default=None, max_length=200)


class LoginRequest(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=128)
    # "cookie" (browsers, Frontend Phase 1): the refresh token is set as an HttpOnly cookie and
    # left out of the response, so page scripts can never read it. "body": returned as JSON.
    session: Literal["body", "cookie"] = "body"


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)
    # How the new session for this device is returned, as at login.
    session: Literal["body", "cookie"] = "body"


class RefreshRequest(BaseModel):
    # Leave out (or send no body) to use the refresh cookie set at a "cookie" login.
    refresh_token: str | None = Field(default=None, min_length=1, max_length=200)


class TokenResponse(BaseModel):
    access_token: str
    # None for "cookie" sessions: the token is in the HttpOnly cookie instead.
    refresh_token: str | None
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 (a token kind, not a password)
    # Seconds until the access token expires.
    expires_in: int


class UserResponse(BaseModel):
    """What the API shows about a user. The password hash is never included."""

    id: uuid.UUID
    email: str
    full_name: str | None
    role: str
    is_active: bool
    created_at: datetime

    @classmethod
    def from_user(cls, user: User) -> "UserResponse":
        return cls(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role.name,
            is_active=user.is_active,
            created_at=user.created_at,
        )
