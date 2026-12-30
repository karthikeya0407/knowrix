"""Unit checks for the loophole fixes (2026-12-30): per-account login pauses, pricing an
answer from a model without a price, and the server-wide limits' settings."""

from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.core.ratelimit import RateLimitedError, RateLimiter, account_subject
from app.generation.providers import FakeLLMProvider, LLMResult, Usage
from app.services.answering import AnswerEngine


@pytest.mark.anyio
async def test_failures_are_counted_and_pause_only_that_account() -> None:
    limiter = RateLimiter({"login_failures": "3/hour"}, "memory")
    alice, bob = account_subject("alice@example.com"), account_subject("bob@example.com")
    for _ in range(3):
        await limiter.ensure_open("login_failures", alice)  # checking counts nothing
        await limiter.record("login_failures", alice)  # recording refuses nothing
    with pytest.raises(RateLimitedError) as paused:
        await limiter.ensure_open("login_failures", alice)
    assert 1 <= int(paused.value.headers["Retry-After"]) <= 3601
    await limiter.ensure_open("login_failures", bob)
    await limiter.ensure_open("no_such_group", alice)  # a group without a rule is open
    assert limiter.rejected == {"login_failures": 1}


@pytest.mark.anyio
async def test_a_counter_that_cannot_be_reached_leaves_logins_open() -> None:
    limiter = RateLimiter({"login_failures": "1/hour"}, "redis", "redis://127.0.0.1:1/0")
    await limiter.record("login_failures", "x")
    await limiter.record("login_failures", "x")
    await limiter.ensure_open("login_failures", "x")
    assert limiter.errors >= 1
    await limiter.close()


def test_account_counters_are_named_by_a_hash_of_the_email() -> None:
    subject = account_subject("  Alice@Example.com ")
    assert subject == account_subject("alice@example.com")
    assert "alice" not in subject and len(subject) == 32


def _result(model: str, stop_reason: str = "end_turn") -> LLMResult:
    return LLMResult(
        parts=[], stop_reason=stop_reason, model=model, usage=Usage(1_000_000, 1_000_000)
    )


def test_a_model_without_a_price_is_priced_as_the_configured_model() -> None:
    """A refusal fallback (or a renamed model) must not make answers free for the limit."""
    settings = Settings(
        _env_file=None,
        llm_model="priced",
        llm_prices={"priced": {"input": 1.0, "output": 2.0}},
    )
    engine = SimpleNamespace(settings=settings)
    assert AnswerEngine.cost(engine, _result("priced")) == Decimal("3.000000")
    assert AnswerEngine.cost(engine, _result("unlisted-fallback")) == Decimal("3.000000")
    assert AnswerEngine.cost(engine, _result("unlisted"), cached=True) == Decimal("0")
    unpriced = SimpleNamespace(settings=Settings(_env_file=None, llm_model="x", llm_prices={}))
    assert AnswerEngine.cost(unpriced, _result("unlisted")) is None
    # The free stand-in is not billed: it is never priced as the configured model.
    stand_in = SimpleNamespace(settings=settings, provider=FakeLLMProvider())
    assert AnswerEngine.cost(stand_in, _result("fake-llm-v1")) is None


def test_the_server_wide_limits_are_off_unless_set() -> None:
    settings = Settings(_env_file=None)
    assert settings.registration_max_users == 0
    assert settings.chat_total_daily_spend_limit_usd == 0
    assert settings.storage_total_quota_bytes == 0
    assert settings.rate_limits["login_failures"] == "10/hour"
    assert settings.rate_limits["auth"] == "30/minute"


@pytest.mark.anyio
async def test_answer_slots_allow_only_so_many_answers_at_once() -> None:
    from app.core.slots import AnswerSlots

    slots = AnswerSlots(2, "memory")
    assert await slots.acquire("alice") and await slots.acquire("alice")
    assert not await slots.acquire("alice")  # a third answer at the same time
    assert await slots.acquire("bob")  # counted per user
    await slots.release("alice")
    assert await slots.acquire("alice")  # a slot given back can be taken again
    for _ in range(5):
        await slots.release("carol")  # giving back more than taken does no harm
    assert await slots.acquire("carol")
    unlimited = AnswerSlots(0, "memory")
    assert all([await unlimited.acquire("x") for _ in range(10)])


@pytest.mark.anyio
async def test_answer_slots_let_answers_through_when_redis_cannot_be_reached() -> None:
    from app.core.slots import AnswerSlots

    slots = AnswerSlots(1, "redis", "redis://127.0.0.1:1/0")
    assert await slots.acquire("x") and await slots.acquire("x")
    await slots.release("x")
    await slots.close()


def test_access_tokens_say_when_they_were_issued() -> None:
    import time
    import uuid

    from app.core.security import create_access_token, decode_access_token_claims

    settings = Settings(_env_file=None, jwt_secret_key="k" * 40)
    user_id = uuid.uuid4()
    decoded, issued_at = decode_access_token_claims(
        create_access_token(user_id, settings), settings
    )
    assert decoded == user_id and abs(issued_at - time.time()) < 5
