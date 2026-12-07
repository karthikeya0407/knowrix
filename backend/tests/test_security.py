"""Password hashing, access tokens and refresh tokens."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.core.exceptions import AuthenticationError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)


def test_password_hash_is_argon2id_and_never_the_password() -> None:
    password_hash = hash_password("correct horse battery")

    assert password_hash.startswith("$argon2id$")
    assert "correct horse battery" not in password_hash


def test_same_password_gets_a_different_hash_each_time() -> None:
    assert hash_password("same password!") != hash_password("same password!")


def test_correct_password_is_accepted_and_wrong_one_rejected() -> None:
    password_hash = hash_password("correct horse battery")

    assert verify_password(password_hash, "correct horse battery") is True
    assert verify_password(password_hash, "Correct horse battery") is False


def test_broken_hash_is_rejected_without_crashing() -> None:
    assert verify_password("not-a-hash", "anything") is False


def test_access_token_round_trip(settings: Settings) -> None:
    user_id = uuid.uuid4()

    token = create_access_token(user_id, settings)

    assert decode_access_token(token, settings) == user_id


def test_expired_access_token_is_rejected(settings: Settings) -> None:
    past = datetime.now(UTC) - timedelta(hours=1)
    token = jwt.encode(
        {"sub": str(uuid.uuid4()), "type": "access", "iat": past, "exp": past},
        settings.jwt_secret_key.get_secret_value(),
        algorithm="HS256",
    )

    with pytest.raises(AuthenticationError):
        decode_access_token(token, settings)


def test_token_signed_with_another_key_is_rejected(settings: Settings) -> None:
    other = settings.model_copy(update={"jwt_secret_key": SecretStr("x" * 40)})
    token = create_access_token(uuid.uuid4(), other)

    with pytest.raises(AuthenticationError):
        decode_access_token(token, settings)


def test_unsigned_token_is_rejected(settings: Settings) -> None:
    now = datetime.now(UTC)
    claims = {
        "sub": str(uuid.uuid4()),
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    token = jwt.encode(claims, key=None, algorithm="none")

    with pytest.raises(AuthenticationError):
        decode_access_token(token, settings)


def test_token_of_another_type_is_rejected(settings: Settings) -> None:
    now = datetime.now(UTC)
    claims = {
        "sub": str(uuid.uuid4()),
        "type": "refresh",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    token = jwt.encode(claims, settings.jwt_secret_key.get_secret_value(), algorithm="HS256")

    with pytest.raises(AuthenticationError):
        decode_access_token(token, settings)


def test_garbage_token_is_rejected(settings: Settings) -> None:
    with pytest.raises(AuthenticationError):
        decode_access_token("not.a.token", settings)


def test_refresh_tokens_are_random_and_stored_as_hashes() -> None:
    first, second = new_refresh_token(), new_refresh_token()

    assert first != second
    assert len(hash_refresh_token(first)) == 64
    assert hash_refresh_token(first) == hash_refresh_token(first)
    assert first not in hash_refresh_token(first)


def test_short_secret_key_is_refused() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, jwt_secret_key="too-short")
