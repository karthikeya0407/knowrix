"""Password hashing and tokens: the one place that knows how secrets are made and checked."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from functools import cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.exceptions import AuthenticationError

# Argon2id with the library's recommended settings (RFC 9106): 64 MiB memory, 3 passes.
_password_hasher = PasswordHasher()

# Marks a JWT as an access token (not a password; S105 is a false alarm).
ACCESS_TOKEN_TYPE = "access"  # noqa: S105


def hash_password(password: str) -> str:
    """Turn a password into a one-way hash (it includes its own random salt)."""
    return _password_hasher.hash(password)


async def hash_password_async(password: str) -> str:
    """`hash_password` in a worker thread: hashing takes tens of milliseconds of CPU on
    purpose, and must not hold up other requests on the event loop (KI-014)."""
    return await run_in_threadpool(hash_password, password)


async def verify_password_async(password_hash: str, password: str) -> bool:
    return await run_in_threadpool(verify_password, password_hash, password)


def verify_password(password_hash: str, password: str) -> bool:
    """True if the password matches the hash. Never raises for a wrong password."""
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """True if the hash was made with older settings and should be replaced at next login."""
    return _password_hasher.check_needs_rehash(password_hash)


@cache
def _dummy_password_hash() -> str:
    return _password_hasher.hash("knowrix-dummy-password")


def burn_password_check_time(password: str) -> None:
    """Spend the same time as a real check, so response times do not reveal unknown emails."""
    verify_password(_dummy_password_hash(), password)


def _signing_key(settings: Settings) -> str:
    key = settings.jwt_secret_key.get_secret_value()
    if not key:
        raise RuntimeError("KNOWRIX_JWT_SECRET_KEY is not set")
    return key


def create_access_token(user_id: uuid.UUID, settings: Settings) -> str:
    """A signed, short-lived token that says "this request comes from user <user_id>"."""
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "type": ACCESS_TOKEN_TYPE,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(claims, _signing_key(settings), algorithm=settings.jwt_algorithm)


def decode_access_token(token: str, settings: Settings) -> uuid.UUID:
    """Check the signature, expiry and type of an access token and return its user ID."""
    return decode_access_token_claims(token, settings)[0]


def decode_access_token_claims(token: str, settings: Settings) -> tuple[uuid.UUID, int]:
    """Like `decode_access_token`, also returning when the token was issued (Unix seconds)."""
    try:
        claims = jwt.decode(
            token,
            _signing_key(settings),
            # Only the algorithm we use is accepted (blocks "alg": "none" tricks).
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "type", "iat", "exp"]},
        )
        if claims["type"] != ACCESS_TOKEN_TYPE:
            raise AuthenticationError("Invalid or expired token.")
        return uuid.UUID(claims["sub"]), int(claims["iat"])
    except (jwt.InvalidTokenError, ValueError, TypeError) as exc:
        raise AuthenticationError("Invalid or expired token.") from exc


def new_refresh_token() -> str:
    """A random, unguessable refresh token (256 bits)."""
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    """Refresh tokens are stored only as SHA-256 hashes, so a database leak reveals no tokens."""
    return hashlib.sha256(token.encode()).hexdigest()
