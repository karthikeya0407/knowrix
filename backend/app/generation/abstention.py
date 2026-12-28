"""When Knowrix says "I could not find an answer" instead of answering (TD-084).

Before the model is asked (no cost, nothing for the model to make up):
- `no_results`: nothing was retrieved.
- `low_relevance`: the best chunk's reranker score is below the measured cut-off
  (`app.generation.evidence`, EXPERIMENT_LOG EXP-J-1).
- `unknown_terms`: the evidence is weak and a content word of the question appears in none
  of the documents the user can search (a question about "GraphQL" when no document
  mentions it).

After the model answered:
- `model_not_found`: the model said the documents do not answer the question.
- `no_valid_citations`: the model wrote an answer, but not one of its citations could be
  matched to the context (TD-083 checks every citation). The draft is not shown; it is kept
  in the message's metadata for review (`KNOWRIX_CHAT_WITHHOLD_UNCITED`).
- `refused`: the model declined for safety reasons.

Answers whose claims are only partly cited are shown, with the uncited parts listed in
`uncertainty` (status `partially_supported`).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.generation.evidence import EvidenceAssessment
from app.generation.prompts import NOT_FOUND_SENTENCE

AbstentionReason = Literal[
    "no_results",
    "low_relevance",
    "unknown_terms",
    "model_not_found",
    "no_valid_citations",
    "refused",
]
MAX_LISTED_TERMS = 5


@dataclass(frozen=True)
class Abstention:
    reason: AbstentionReason
    detail: str

    @property
    def text(self) -> str:
        """What the user is shown instead of an answer."""
        return f"{NOT_FOUND_SENTENCE} {self.detail}"


def before_generation(
    assessment: EvidenceAssessment, unknown_terms: Sequence[str] = ()
) -> Abstention | None:
    """Whether to answer without asking the model. `unknown_terms`: question words found in
    none of the user's documents (looked up only when the evidence is weak)."""
    if assessment.level == "none":
        return Abstention("no_results", "No document matched the question.")
    if assessment.level == "insufficient":
        return Abstention(
            "low_relevance", "The closest passages in your documents are about something else."
        )
    if assessment.level == "weak" and unknown_terms:
        listed = ", ".join(f'"{term}"' for term in unknown_terms[:MAX_LISTED_TERMS])
        return Abstention("unknown_terms", f"Your documents never mention {listed}.")
    return None


WITHHELD_DETAIL = (
    "A draft answer could not be matched to passages in your documents, so it is not shown."
)


def after_generation(status: str, withhold_uncited: bool) -> Abstention | None:
    """Whether a checked answer (TD-083 status) is replaced by an abstention."""
    if status == "refused":
        return Abstention("refused", "The question could not be answered.")
    if status == "not_found":
        return Abstention("model_not_found", "")
    if status == "unverified" and withhold_uncited:
        return Abstention("no_valid_citations", WITHHELD_DETAIL)
    return None
