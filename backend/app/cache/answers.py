"""Answers (TD-087): the model's reply to exactly the same request (model, effort, length
limit, system prompt, conversation history, the very same context passages and question) for
the same user. A repeated question about unchanged documents is answered without a paid call.

The key is a hash of the whole request, so any change to the documents (different passages),
the prompt version or the settings misses. Only complete answers are kept (stop reason
`end_turn`): no refusals, cut-off answers or abstentions. A cached answer is checked against
its sources again like any other, and costs nothing (its usage is reported as zero tokens).
"""

import hashlib
import json
import uuid
from dataclasses import asdict, replace

from app.cache.store import Cache, store_later
from app.generation.providers import LLMRequest, LLMResult, RawCitation, TextPart, Usage

KIND = "answer"


def answer_key(provider: str, model: str, owner: uuid.UUID | None, request: LLMRequest) -> str:
    payload = json.dumps(
        {"provider": provider, "model": model, "request": asdict(request)},
        sort_keys=True,
        default=str,
    )
    scope = str(owner) if owner is not None else "all"
    return f"ans:{scope}:{hashlib.sha256(payload.encode()).hexdigest()}"


def _encode(result: LLMResult) -> bytes:
    return json.dumps(asdict(result), separators=(",", ":")).encode()


def _decode(raw: bytes) -> LLMResult:
    data = json.loads(raw)
    parts = [
        TextPart(part["text"], [RawCitation(**c) for c in part["citations"]])
        for part in data["parts"]
    ]
    return LLMResult(
        parts=parts,
        stop_reason=data["stop_reason"],
        model=data["model"],
        usage=Usage(),
        request_id=None,
        refusal_category=data.get("refusal_category"),
        fallback_used=data.get("fallback_used", False),
    )


class AnswerCache:
    def __init__(self, cache: Cache, ttl_seconds: float) -> None:
        self.cache = cache
        self.ttl_seconds = ttl_seconds

    async def get(self, key: str) -> LLMResult | None:
        raw = await self.cache.get(key)
        if raw is not None:
            try:
                result = _decode(raw)
            except (KeyError, TypeError, ValueError):
                result = None
            if result is not None:
                self.cache.stats.record(KIND, True)
                return result
        self.cache.stats.record(KIND, False)
        return None

    async def set(self, key: str, result: LLMResult) -> None:
        if result.stop_reason != "end_turn" or not result.parts:
            return
        store_later(
            self.cache.set(key, _encode(replace(result, request_id=None)), self.ttl_seconds)
        )
