"""Spotting sources that may disagree (TD-084), without asking the model.

Two sentences from different documents in the context are compared when they are about the
same thing: at least `MIN_SHARED_TERMS` content words in common, covering at least
`MIN_SHARED_SHARE` of the shorter sentence's content words (stemmed, numbers left out). Such
a pair is a possible conflict when:

- **different values:** both give an amount of the same unit, and the amounts differ
  ("refunds within 30 days" / "refunds within 14 days"). An amount is a number followed by
  a unit word or "%", or a sum of money; numbers inside identifiers and versions (TD-070,
  SHA-256, 0.10.0) are not amounts. Comparing bare numbers flagged
  48 of 67 answers on the project's own documents, amounts 7 (EXPERIMENT_LOG EXP-J-1).
- **negation:** they are nearly the same (`MIN_NEGATION_SHARE` of all their content words in
  common), with the same amounts, but only one is negated ("is supported" / "is not
  supported").

This is a cheap, explainable signal, not proof: two sentences about different releases can
differ in a number without contradicting each other. It is reported as "may disagree", with
both sentences and which source is newer, so the reader can judge (KNOWN_ISSUES KI-063 has
the measured false-alarm rate). The prompt also asks the model to point out disagreements.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from app.generation.context import ContextChunk
from app.generation.evidence import STOP_WORDS, TERM_PATTERN, stem

ConflictKind = Literal["different_values", "negation"]

MIN_SHARED_TERMS = 3
MIN_SHARED_SHARE = 0.6
MIN_NEGATION_SHARE = 0.8
MIN_SENTENCE_TERMS = 4
MAX_CONFLICTS = 5
MAX_SENTENCE_CHARACTERS = 400

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")
# A number not glued to an identifier or a version, then "%" or a unit word.
_AMOUNT = re.compile(r"(?<![\w.\-/\\:#])(\d+(?:[.,]\d+)?)(?![.,]?\d)(?:\s*(%)|[ \-]([a-z]{2,}))")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# An amount of money: the currency sign is the unit.
_MONEY = re.compile(r"([$€£¥₹])\s?(\d+(?:[.,]\d+)*)")
# A number right after one of these words names something ("Phase 1", "page 3"), it is not an
# amount.
_LABELS = frozenset(
    """phase step section chapter part version page table figure item level stage round
    experiment appendix article clause rule option task issue no number""".split()
)
_NEGATIONS = frozenset({"not", "no", "never", "cannot", "none", "neither", "nor", "without"})


@dataclass(frozen=True)
class ConflictSide:
    context_number: int
    document_id: str
    document_title: str
    sentence: str
    updated_at: datetime | None


@dataclass(frozen=True)
class Conflict:
    kind: ConflictKind
    first: ConflictSide
    second: ConflictSide
    # The context number of the more recently uploaded source, or None if not known/equal.
    newer: int | None
    similarity: float


@dataclass(frozen=True)
class _Sentence:
    chunk: ContextChunk
    text: str
    terms: frozenset[str]
    # unit (stemmed, or "%") → the amounts given in it
    amounts: dict[str, frozenset[str]]
    negated: bool


def _sentences(chunk: ContextChunk) -> list[_Sentence]:
    found = []
    for raw in _SENTENCE_END.split(chunk.content):
        text = " ".join(raw.split())
        if not text:
            continue
        lowered = text.lower()
        amounts: dict[str, set[str]] = {}
        for sign, number in _MONEY.findall(text):
            amounts.setdefault(sign, set()).add(number.replace(",", ""))
        for match in _AMOUNT.finditer(lowered):
            number, percent, word = match.groups()
            before = lowered[: match.start()].split()
            if before and before[-1] in _LABELS:
                continue
            if percent or word not in STOP_WORDS:
                amounts.setdefault(percent or stem(word), set()).add(number.replace(",", ""))
        words = TERM_PATTERN.findall(_NUMBER.sub(" ", lowered))
        negated = any(w in _NEGATIONS for w in words) or "n't" in lowered or "n’t" in lowered
        terms = frozenset(
            stem(w) for w in words if len(w) >= 3 and w not in STOP_WORDS and not w.isdigit()
        )
        if len(terms) >= MIN_SENTENCE_TERMS:
            found.append(
                _Sentence(
                    chunk,
                    text[:MAX_SENTENCE_CHARACTERS],
                    terms,
                    {unit: frozenset(values) for unit, values in amounts.items()},
                    negated,
                )
            )
    return found


def _kind(a: _Sentence, b: _Sentence) -> tuple[ConflictKind, float] | None:
    shared = len(a.terms & b.terms)
    if shared < MIN_SHARED_TERMS:
        return None
    share = shared / min(len(a.terms), len(b.terms))
    if share < MIN_SHARED_SHARE:
        return None
    units = a.amounts.keys() & b.amounts.keys()
    if any(not (a.amounts[unit] & b.amounts[unit]) for unit in units):
        return "different_values", share
    overall = shared / len(a.terms | b.terms)
    if a.negated != b.negated and a.amounts == b.amounts and overall >= MIN_NEGATION_SHARE:
        return "negation", overall
    return None


def _side(sentence: _Sentence) -> ConflictSide:
    chunk = sentence.chunk
    return ConflictSide(
        context_number=chunk.number,
        document_id=str(chunk.document_id),
        document_title=chunk.document_title or chunk.filename,
        sentence=sentence.text,
        updated_at=chunk.updated_at,
    )


def _newer(a: ContextChunk, b: ContextChunk) -> int | None:
    if a.updated_at is None or b.updated_at is None or a.updated_at == b.updated_at:
        return None
    return a.number if a.updated_at > b.updated_at else b.number


def find_conflicts(context: Sequence[ContextChunk]) -> list[Conflict]:
    """Possible disagreements between context chunks of different documents: at most one per
    pair of chunks (the most similar pair of sentences), at most `MAX_CONFLICTS`, in context
    order."""
    sentences = [(chunk, _sentences(chunk)) for chunk in context]
    conflicts: list[Conflict] = []
    for i, (chunk_a, sentences_a) in enumerate(sentences):
        for chunk_b, sentences_b in sentences[i + 1 :]:
            if chunk_a.document_id == chunk_b.document_id:
                continue
            best: tuple[float, ConflictKind, _Sentence, _Sentence] | None = None
            for a in sentences_a:
                for b in sentences_b:
                    found = _kind(a, b)
                    if found and (best is None or found[1] > best[0]):
                        best = (found[1], found[0], a, b)
            if best is not None:
                similarity, kind, a, b = best
                conflicts.append(
                    Conflict(
                        kind=kind,
                        first=_side(a),
                        second=_side(b),
                        newer=_newer(chunk_a, chunk_b),
                        similarity=round(similarity, 3),
                    )
                )
                if len(conflicts) >= MAX_CONFLICTS:
                    return conflicts
    return conflicts
