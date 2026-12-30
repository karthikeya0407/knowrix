"""Authentication endpoints: register, login, refresh, logout, and who am I."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Request, Response, status

from app.api.dependencies import CurrentUser, SettingsDep
from app.core.config import Settings
from app.core.exceptions import AuthenticationError, WrongPasswordError
from app.core.ratelimit import RateLimiter, account_subject, limited
from app.db.session import SessionDep
from app.schemas.auth import (
    LoginRequest,
    PasswordChangeRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=UserResponse,
    dependencies=[limited("auth", per="ip")],
)
async def register(
    data: RegisterRequest, session: SessionDep, settings: SettingsDep
) -> UserResponse:
    """Create an account with the "user" role."""
    user = await AuthService(session, settings).register(data)
    return UserResponse.from_user(user)


# The refresh cookie of "cookie" sessions (Frontend Phase 1): unreadable by page scripts
# (HttpOnly), never sent from other sites (SameSite=Strict), only to the auth endpoints (Path),
# and only over HTTPS in production (Secure).
REFRESH_COOKIE = "knowrix_refresh"


def _set_refresh_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=settings.refresh_token_expire_days * 24 * 3600,
        path=f"{settings.api_v1_prefix}/auth",
        httponly=True,
        samesite="strict",
        secure=settings.environment == "production",
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        REFRESH_COOKIE,
        path=f"{settings.api_v1_prefix}/auth",
        httponly=True,
        samesite="strict",
        secure=settings.environment == "production",
    )


def _refresh_token(data: RefreshRequest | None, cookie: str | None) -> tuple[str, bool]:
    """The token from the body, else from the cookie (and whether the cookie was used)."""
    if data is not None and data.refresh_token:
        return data.refresh_token, False
    if cookie:
        return cookie, True
    raise AuthenticationError("Missing refresh token.")


@router.post("/login", response_model=TokenResponse, dependencies=[limited("auth", per="ip")])
async def login(
    data: LoginRequest,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> TokenResponse:
    """Exchange email and password for an access token and a refresh token (in the response,
    or with `"session": "cookie"` in an HttpOnly cookie). Too many wrong passwords for one
    account (from any address) pause its logins: 429 with `Retry-After`."""
    limiter: RateLimiter | None = request.app.state.rate_limiter
    account = account_subject(data.email)
    if limiter is not None:
        await limiter.ensure_open("login_failures", account)
    try:
        tokens = await AuthService(session, settings).login(data)
    except AuthenticationError:
        if limiter is not None:
            await limiter.record("login_failures", account)
        raise
    if data.session == "cookie":
        _set_refresh_cookie(response, settings, tokens.refresh_token or "")
        tokens.refresh_token = None
    return tokens


@router.post("/refresh", response_model=TokenResponse, dependencies=[limited("session", per="ip")])
async def refresh(
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    data: RefreshRequest | None = None,
    cookie: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
) -> TokenResponse:
    """Exchange a refresh token (from the body, or the cookie of a "cookie" session) for a new
    pair. The old refresh token stops working."""
    token, from_cookie = _refresh_token(data, cookie)
    tokens = await AuthService(session, settings).refresh(token)
    if from_cookie:
        _set_refresh_cookie(response, settings, tokens.refresh_token or "")
        tokens.refresh_token = None
    return tokens


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    data: RefreshRequest | None = None,
    cookie: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
) -> None:
    """End the session this refresh token (body or cookie) belongs to, and clear the cookie."""
    token, _ = _refresh_token(data, cookie)
    await AuthService(session, settings).logout(token)
    _clear_refresh_cookie(response, settings)


@router.post("/password", response_model=TokenResponse, dependencies=[limited("auth", per="ip")])
async def change_password(
    data: PasswordChangeRequest,
    user: CurrentUser,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> TokenResponse:
    """Change your password. Every session of the account ends, on every device; this
    device gets a new one (as at login). A wrong current password gives 422 `wrong_password`
    and counts as a wrong password for the account."""
    limiter: RateLimiter | None = request.app.state.rate_limiter
    account = account_subject(user.email)
    if limiter is not None:
        await limiter.ensure_open("login_failures", account)
    try:
        tokens = await AuthService(session, settings).change_password(
            user, data.current_password, data.new_password
        )
    except WrongPasswordError:
        if limiter is not None:
            await limiter.record("login_failures", account)
        raise
    if data.session == "cookie":
        _set_refresh_cookie(response, settings, tokens.refresh_token or "")
        tokens.refresh_token = None
    return tokens


@router.post("/logout-everywhere", status_code=status.HTTP_204_NO_CONTENT)
async def logout_everywhere(
    user: CurrentUser, response: Response, session: SessionDep, settings: SettingsDep
) -> None:
    """End every session of your account, on every device, this one included."""
    await AuthService(session, settings).logout_everywhere(user)
    _clear_refresh_cookie(response, settings)


@router.get("/me", response_model=UserResponse)
async def me(user: CurrentUser) -> UserResponse:
    """The logged-in user's own account."""
    return UserResponse.from_user(user)
