"""Is there enough evidence to answer? Measured before the model is asked (TD-084).

The decision does not rest on the model's own judgement. It uses two numbers that can be
measured and checked against labelled questions (EXPERIMENT_LOG EXP-J-1):

- **Relevance:** the cross-encoder's score of the best retrieved chunk (TD-082). The scale
  belongs to the reranking model, so thresholds are set per model (`evidence_thresholds`) and
  were measured on answerable and unanswerable questions. Without thresholds for the model in
  use, or without reranking, the level is `unmeasured` and nothing is withheld on this basis.
- **Term coverage:** the share of the question's content words (not stop words) that occur
  anywhere in the chosen context. Recorded with the missing words, so a reader can see that,
  for example, "Kubernetes" appears in no source.

Levels:
- `none`: nothing was retrieved.
- `insufficient`: the best chunk scores below `abstain_below`; the model is not asked.
- `weak`: below `weak_below`; the model answers and the answer is marked as weakly supported.
- `sufficient`: at or above `weak_below`.
- `unmeasured`: no thresholds apply (see above).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

EvidenceLevel = Literal["none", "insufficient", "weak", "sufficient", "unmeasured"]

# Common English words that carry no topic. Kept short: a missing topic word matters, a
# missing "the" does not.
STOP_WORDS = frozenset(
    """a about above after again against all also am an and any are as at be because been
    before being below between both but by can could did do does doing done down during each
    either else ever every few for from further get gets got had has have having he her here
    hers him his how however i if in into is it its itself just less like made make many may
    me might more most much must my need no nor not now of off often on once one only or
    other our out over own per please same she should since so some such than that the their
    them then there these they this those though through to too under until up upon us use
    used uses using very via was way we well were what when where whether which while who
    whom whose why will with within without would yes yet you your""".split()
    # Words that ask for something rather than name a topic ("tell me his education details"):
    # absent from a document, they must not make the question look unanswerable (KI-100).
    + """tell explain describe give show list detail details information info""".split()
)
TERM_PATTERN = re.compile(r"[a-z0-9][a-z0-9_\-]*[a-z0-9]|[a-z0-9]")
SUFFIXES = ("ing", "ed", "es", "s")
MIN_TERM_LENGTH = 3
MIN_STEM_LENGTH = 4


@dataclass(frozen=True)
class EvidenceThresholds:
    """Cut-offs on the reranking model's score of the best chunk."""

    abstain_below: float
    weak_below: float

    def __post_init__(self) -> None:
        if self.weak_below < self.abstain_below:
            raise ValueError("weak_below must be at least abstain_below")


@dataclass(frozen=True)
class EvidenceAssessment:
    level: EvidenceLevel
    top_score: float | None
    scorer: str | None
    thresholds: EvidenceThresholds | None
    term_coverage: float
    missing_terms: list[str] = field(default_factory=list)

    @property
    def sufficient_to_ask(self) -> bool:
        """Whether the model should be asked at all."""
        return self.level not in ("none", "insufficient")

    def as_dict(self) -> dict:
        return {
            "level": self.level,
            "top_score": self.top_score,
            "scorer": self.scorer,
            "thresholds": (
                None
                if self.thresholds is None
                else {
                    "abstain_below": self.thresholds.abstain_below,
                    "weak_below": self.thresholds.weak_below,
                }
            ),
            "term_coverage": self.term_coverage,
            "missing_terms": self.missing_terms,
        }


def question_terms(question: str) -> list[str]:
    """The question's content words, lower case, in order, without repeats."""
    seen: dict[str, None] = {}
    for term in TERM_PATTERN.findall(question.lower()):
        if len(term) >= MIN_TERM_LENGTH and term not in STOP_WORDS and not term.isdigit():
            seen.setdefault(term, None)
    return list(seen)


def stem(term: str) -> str:
    for suffix in SUFFIXES:
        if term.endswith(suffix) and len(term) - len(suffix) >= MIN_STEM_LENGTH:
            return term[: -len(suffix)]
    return term


def term_coverage(question: str, texts: Sequence[str]) -> tuple[float, list[str]]:
    """Share of the question's content words found in `texts` (a word counts if a word in the
    texts starts with its stem, so "chunks" finds "chunking"), and the words not found."""
    terms = question_terms(question)
    if not terms:
        return 1.0, []
    words = set(TERM_PATTERN.findall(" ".join(texts).lower()))
    stems = {stem(word) for word in words}
    missing = []
    for term in terms:
        root = stem(term)
        if term in words or root in stems or any(word.startswith(root) for word in words):
            continue
        missing.append(term)
    return round(1 - len(missing) / len(terms), 3), missing


def names_section(question: str, sections: Sequence[str]) -> bool:
    """Whether one of the question's content words is a word of one of the section titles
    (by stem: "projects" names "PROJECT WORK")."""
    titles = set(TERM_PATTERN.findall(" ".join(s for s in sections if s).lower()))
    if not titles:
        return False
    stems = {stem(word) for word in titles}
    return any(term in titles or stem(term) in stems for term in question_terms(question))


def assess_evidence(
    question: str,
    scores: Sequence[float],
    texts: Sequence[str],
    *,
    scorer: str | None,
    thresholds: EvidenceThresholds | None,
    top_sections: Sequence[str] = (),
) -> EvidenceAssessment:
    """`scores`: the reranking model's scores of the retrieved chunks (any order), or empty
    when nothing was retrieved. `texts`: the context the model would read. `scorer`: the
    reranking model's name, or None when results were not reranked (scores not comparable)."""
    coverage, missing = term_coverage(question, texts)
    if not scores:
        return EvidenceAssessment("none", None, scorer, thresholds, coverage, missing)
    top = round(max(scores), 4)
    if scorer is None or thresholds is None:
        level: EvidenceLevel = "unmeasured"
    elif top < thresholds.abstain_below:
        # A question that names the section of one of its best passages ("What is his
        # education?" and a piece of EDUCATION; `top_sections`) is asked, marked weak, instead of
        # refused:
        # the reranker scores such questions low against short, list-like sections such as a
        # résumé's (KNOWN_ISSUES KI-100). The model can still answer "not found".
        level = "weak" if names_section(question, top_sections) else "insufficient"
    elif top < thresholds.weak_below:
        level = "weak"
    else:
        level = "sufficient"
    return EvidenceAssessment(level, top, scorer, thresholds, coverage, missing)
