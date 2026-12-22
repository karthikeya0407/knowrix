"""Authentication endpoints: register, login, refresh, logout, and who am I."""

from fastapi import APIRouter, status

from app.api.dependencies import CurrentUser, SettingsDep
from app.core.ratelimit import limited
from app.db.session import SessionDep
from app.schemas.auth import (
    LoginRequest,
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


@router.post("/login", response_model=TokenResponse, dependencies=[limited("auth", per="ip")])
async def login(data: LoginRequest, session: SessionDep, settings: SettingsDep) -> TokenResponse:
    """Exchange email and password for an access token and a refresh token."""
    return await AuthService(session, settings).login(data)


@router.post("/refresh", response_model=TokenResponse, dependencies=[limited("auth", per="ip")])
async def refresh(
    data: RefreshRequest, session: SessionDep, settings: SettingsDep
) -> TokenResponse:
    """Exchange a refresh token for a new pair. The old refresh token stops working."""
    return await AuthService(session, settings).refresh(data.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: RefreshRequest, session: SessionDep, settings: SettingsDep) -> None:
    """End the session this refresh token belongs to."""
    await AuthService(session, settings).logout(data.refresh_token)


@router.get("/me", response_model=UserResponse)
async def me(user: CurrentUser) -> UserResponse:
    """The logged-in user's own account."""
    return UserResponse.from_user(user)
