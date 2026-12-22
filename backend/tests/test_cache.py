"""Caching and rate limits without a database (Phase 16, TD-087, TD-088)."""

import asyncio
import time
import uuid

import pytest
from pydantic import ValidationError

from app.cache.answers import AnswerCache, answer_key
from app.cache.embeddings import CachingEmbedder
from app.cache.retrieval import _decode, _encode
from app.cache.store import MemoryCache, NullCache, RedisCache, create_cache
from app.core.config import Settings
from app.core.ratelimit import RateLimitedError, RateLimiter, parse_rule
from app.core.security import hash_password_async, verify_password_async
from app.embeddings.hashing import HashingEmbeddingModel
from app.generation.providers import LLMRequest, LLMResult, RawCitation, TextPart, Usage
from app.retrieval.base import RetrievalResult, RetrievedChunk

CLOSED_PORT = "redis://127.0.0.1:9/0"  # nothing listens there


def test_the_memory_cache_expires_and_evicts_the_oldest() -> None:
    cache = MemoryCache(max_items=2)
    cache.set_sync("a", b"1", 60)
    cache.set_sync("b", b"2", 60)
    assert cache.get_sync("a") == b"1"  # now the most recent
    cache.set_sync("c", b"3", 60)
    assert cache.get_sync("b") is None and cache.get_sync("a") == b"1"
    cache.set_sync("short", b"x", 0.01)
    time.sleep(0.02)
    assert cache.get_sync("short") is None
    assert NullCache().get_sync("a") is None
    assert create_cache("none", "").name == "none"


@pytest.mark.anyio
async def test_an_unreachable_redis_is_a_miss_and_then_left_alone() -> None:
    cache = RedisCache(CLOSED_PORT)
    assert await cache.get("k") is None
    assert cache.stats.errors == 1
    started = time.perf_counter()
    assert await cache.get("k") is None and cache.get_sync("k") is None
    await cache.set("k", b"v", 60)
    assert cache.stats.errors == 1  # the breaker skipped Redis
    assert time.perf_counter() - started < 0.05
    await cache.close()


def test_question_vectors_are_cached_by_model_version() -> None:
    cache = MemoryCache()
    model = HashingEmbeddingModel()
    embedder = CachingEmbedder(model, cache, ttl_seconds=60)
    first = embedder.embed_query("How many holiday days?")
    second = embedder.embed_query("How many holiday days?")
    assert second == pytest.approx(first, abs=1e-6)
    assert cache.stats.as_dict()["kinds"]["query_embedding"] == {
        "hits": 1,
        "misses": 1,
        "hit_rate": 0.5,
    }
    other = CachingEmbedder(HashingEmbeddingModel(version="2"), cache, 60)
    other.embed_query("How many holiday days?")
    assert cache.stats.misses["query_embedding"] == 2  # another model version: not shared
    assert embedder.embed_documents(["x"]) == model.embed_documents(["x"])
    assert (embedder.name, embedder.dimensions) == (model.name, model.dimensions)


def test_retrieval_results_survive_the_round_trip() -> None:
    chunk = RetrievedChunk(
        rank=1,
        score=-0.5,
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="Guide",
        filename="guide.md",
        content_type="text/markdown",
        version_number=2,
        chunk_index=0,
        content="Everyone gets 25 days.",
        token_count=6,
        page_number=None,
        start_char=0,
        end_char=22,
        metadata={"section": "Holidays"},
        sources={"dense": {"rank": 1, "score": 0.8}},
    )
    result = RetrievalResult([chunk], {"model": "m"}, {"total": 5.0}, reranking={"model": "r"})
    assert _decode(_encode(result)) == result


def _request(question: str) -> LLMRequest:
    return LLMRequest("system", [{"role": "user", "content": question}], 1000, "medium")


@pytest.mark.anyio
async def test_only_complete_answers_are_cached_and_replayed_free() -> None:
    cache = AnswerCache(MemoryCache(), ttl_seconds=60)
    owner = uuid.uuid4()
    key = answer_key("anthropic", "claude-opus-5-5", owner, _request("q"))
    citation = RawCitation(0, 0, 5, "Every")
    result = LLMResult(
        [TextPart("Every", [citation])], "end_turn", "claude-opus-5-5", Usage(900, 40), "req_1"
    )
    await cache.set(key, result)
    await asyncio.sleep(0)  # the entry is written in the background
    replay = await cache.get(key)
    assert replay is not None
    assert replay.parts == result.parts and replay.model == result.model
    assert replay.usage == Usage() and replay.request_id is None

    refused = LLMResult([], "refusal", "claude-opus-5-5", Usage(10, 0))
    cut = LLMResult([TextPart("x")], "max_tokens", "claude-opus-5-5", Usage(10, 10))
    for i, other in enumerate((refused, cut)):
        other_key = answer_key("anthropic", "m", owner, _request(f"other {i}"))
        await cache.set(other_key, other)
        await asyncio.sleep(0)
        assert await cache.get(other_key) is None
    # Any difference in the request, the model or the user is another key.
    assert key != answer_key("anthropic", "claude-opus-5-5", owner, _request("q2"))
    assert key != answer_key("anthropic", "claude-opus-5-5", uuid.uuid4(), _request("q"))
    assert key != answer_key("anthropic", "claude-sonnet-5-5", owner, _request("q"))


def test_rate_limit_rules_are_parsed_and_checked() -> None:
    assert parse_rule("20/minute").limit == 20 and parse_rule("5 / hour").window == 3600
    for bad in ("20", "0/minute", "20/week", "x/minute"):
        with pytest.raises(ValueError):
            parse_rule(bad)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, rate_limits={"chat": "lots"})


@pytest.mark.anyio
async def test_the_limit_refuses_the_request_after_the_allowed_number() -> None:
    limiter = RateLimiter({"chat": "3/minute"}, "memory")
    for _ in range(3):
        await limiter.hit("chat", "alice")
    with pytest.raises(RateLimitedError) as refused:
        await limiter.hit("chat", "alice")
    assert refused.value.status_code == 429 and refused.value.code == "rate_limited"
    assert 1 <= int(refused.value.headers["Retry-After"]) <= 61
    await limiter.hit("chat", "bob")  # counted per subject
    await limiter.hit("search", "alice")  # a group without a rule is not limited
    assert limiter.rejected == {"chat": 1}


@pytest.mark.anyio
async def test_requests_are_let_through_when_the_counter_cannot_be_reached() -> None:
    limiter = RateLimiter({"chat": "1/minute"}, "redis", CLOSED_PORT)
    for _ in range(3):
        await limiter.hit("chat", "alice")
    assert limiter.errors == 1  # then left alone for a while
    await limiter.close()


@pytest.mark.anyio
async def test_passwords_are_hashed_off_the_event_loop() -> None:
    hashed = await hash_password_async("correct horse battery staple")
    assert await verify_password_async(hashed, "correct horse battery staple")
    assert not await verify_password_async(hashed, "wrong")
