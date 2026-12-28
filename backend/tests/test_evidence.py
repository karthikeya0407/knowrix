"""Evidence checks, abstention rules and conflict spotting (Phase 13, TD-084), without a
database."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.generation.abstention import WITHHELD_DETAIL, after_generation, before_generation
from app.generation.answer import passage_around
from app.generation.conflicts import MAX_CONFLICTS, find_conflicts
from app.generation.context import ContextChunk
from app.generation.evidence import (
    EvidenceThresholds,
    assess_evidence,
    names_section,
    question_terms,
    term_coverage,
)
from app.generation.prompts import NOT_FOUND_SENTENCE, document_block

THRESHOLDS = EvidenceThresholds(abstain_below=-4.0, weak_below=-1.0)


def chunk(number: int, content: str, document: uuid.UUID | None = None, **extra) -> ContextChunk:
    return ContextChunk(
        number=number,
        chunk_id=uuid.uuid4(),
        document_id=document or uuid.uuid4(),
        document_title=f"Document {number}",
        filename=f"doc{number}.md",
        version_number=1,
        content=content,
        token_count=len(content.split()),
        start_char=0,
        end_char=len(content),
        page_number=None,
        section=None,
        retrieval_rank=number,
        retrieval_score=1.0,
        **extra,
    )


def test_question_terms_keep_the_topic_words_once() -> None:
    assert question_terms("How many days of paid holiday do I get? Holiday days!") == [
        "days",
        "paid",
        "holiday",
    ]
    assert question_terms("What is it?") == []


def test_term_coverage_matches_word_forms_and_lists_what_is_missing() -> None:
    texts = ["Chunking splits documents.", "Embedding models run on the CPU."]
    coverage, missing = term_coverage("Which chunks and embeddings run on Kubernetes?", texts)
    assert missing == ["kubernetes"]
    assert coverage == 0.75
    assert term_coverage("and the", texts) == (1.0, [])


@pytest.mark.parametrize(
    ("scores", "scorer", "thresholds", "level"),
    [
        ([], "model", THRESHOLDS, "none"),
        ([2.0], None, THRESHOLDS, "unmeasured"),
        ([2.0], "model", None, "unmeasured"),
        ([-6.0, -4.5], "model", THRESHOLDS, "insufficient"),
        ([-6.0, -4.0], "model", THRESHOLDS, "weak"),
        ([-1.5], "model", THRESHOLDS, "weak"),
        ([-9.0, -1.0], "model", THRESHOLDS, "sufficient"),
    ],
)
def test_evidence_levels_follow_the_best_score(scores, scorer, thresholds, level) -> None:
    assessment = assess_evidence(
        "paid holiday", scores, ["paid holiday"], scorer=scorer, thresholds=thresholds
    )
    assert assessment.level == level
    assert assessment.sufficient_to_ask == (level not in ("none", "insufficient"))
    assert assessment.top_score == (max(scores) if scores else None)


def test_thresholds_must_be_ordered() -> None:
    with pytest.raises(ValueError, match="weak_below"):
        EvidenceThresholds(abstain_below=0.0, weak_below=-1.0)
    with pytest.raises(ValidationError):
        Settings(evidence_thresholds={"m": {"abstain_below": 1.0, "weak_below": 0.0}})
    with pytest.raises(ValidationError):
        Settings(evidence_thresholds={"m": {"abstain_below": 1.0}})


def test_abstention_before_the_model_is_asked() -> None:
    def assessed(scores):
        return assess_evidence("q", scores, [], scorer="m", thresholds=THRESHOLDS)

    assert before_generation(assessed([])).reason == "no_results"
    assert before_generation(assessed([-5.0])).reason == "low_relevance"
    weak = assessed([-2.0])
    assert before_generation(weak) is None
    unknown = before_generation(weak, ["graphql", "webhook"])
    assert unknown.reason == "unknown_terms"
    assert (
        unknown.text == f'{NOT_FOUND_SENTENCE} Your documents never mention "graphql", "webhook".'
    )
    assert before_generation(assessed([0.5]), ["graphql"]) is None  # strong evidence: ask


def test_abstention_after_the_answer_is_checked() -> None:
    assert after_generation("answered", True) is None
    assert after_generation("partially_supported", True) is None
    assert after_generation("not_found", True).reason == "model_not_found"
    assert after_generation("refused", True).reason == "refused"
    withheld = after_generation("unverified", True)
    assert withheld.reason == "no_valid_citations" and withheld.detail == WITHHELD_DETAIL
    assert after_generation("unverified", False) is None


def test_different_values_in_two_documents_are_reported_with_the_newer_source() -> None:
    old, new = datetime(2025, 1, 1, tzinfo=UTC), datetime(2026, 6, 1, tzinfo=UTC)
    context = [
        chunk(1, "Everyone gets 25 days of paid holiday each year. Lunch is free.", updated_at=old),
        chunk(2, "The office opens at nine.", updated_at=new),
        chunk(3, "From 2026, everyone gets 30 days of paid holiday each year.", updated_at=new),
    ]
    [conflict] = find_conflicts(context)
    assert conflict.kind == "different_values"
    assert (conflict.first.context_number, conflict.second.context_number) == (1, 3)
    assert conflict.first.sentence == "Everyone gets 25 days of paid holiday each year."
    assert conflict.newer == 3


def test_negation_is_reported_and_unrelated_or_same_document_sentences_are_not() -> None:
    shared = uuid.uuid4()
    context = [
        chunk(1, "Remote work is allowed for every employee of the company.", shared),
        chunk(2, "Remote work is not allowed for every employee of the company.", shared),
        chunk(3, "Remote work is not allowed for every employee of the company."),
        chunk(4, "The cafeteria serves vegetarian meals every working day."),
    ]
    conflicts = find_conflicts(context)
    # 1 and 2 are the same document: skipped. 2 and 3 say the same: no conflict.
    assert [(c.first.context_number, c.second.context_number) for c in conflicts] == [(1, 3)]
    assert conflicts[0].kind == "negation"
    assert conflicts[0].newer is None  # upload dates unknown


@pytest.mark.parametrize(
    ("first", "second", "conflict"),
    [
        (
            "Staff receive $500 for home office equipment.",
            "Staff receive $750 for home office equipment.",
            True,
        ),
        (
            "Interest on late invoices is 5% per month.",
            "Interest on late invoices is 8% per month.",
            True,
        ),
        # Numbers in identifiers, versions and after labels are names, not amounts.
        (
            "Decision TD-070 keeps embedding models on the processor.",
            "Decision TD-082 keeps embedding models on the processor.",
            False,
        ),
        (
            "Phase 1 completion report about backend architecture.",
            "Phase 2 completion report about backend architecture.",
            False,
        ),
        (
            "The library fastembed 0.10.0 runs embedding models.",
            "The library fastembed 0.11.2 runs embedding models.",
            False,
        ),
        # The same amount.
        (
            "Refunds are paid within 30 days of the request.",
            "Refunds are paid within 30 days of the request date.",
            False,
        ),
    ],
)
def test_only_amounts_of_the_same_unit_conflict(first, second, conflict) -> None:
    assert bool(find_conflicts([chunk(1, first), chunk(2, second)])) is conflict


def test_the_number_of_reported_conflicts_is_limited() -> None:
    context = [
        chunk(i, f"The yearly holiday allowance for every employee is {20 + i} days.")
        for i in range(1, 6)
    ]
    assert len(find_conflicts(context)) == MAX_CONFLICTS


def test_a_citation_passage_is_the_whole_sentence_around_the_quote() -> None:
    text = "Intro line.\nHolidays must be requested two weeks in advance. Approval follows."
    start = text.index("two weeks")
    sentence = "Holidays must be requested two weeks in advance."
    assert passage_around(text, start, start + len("two weeks")) == sentence
    # A quote that already ends its sentence does not pull in the next one.
    start = text.index("Holidays")
    assert passage_around(text, start, start + len(sentence)) == sentence


def test_documents_tell_the_model_when_they_were_uploaded() -> None:
    uploaded = datetime.now(UTC) - timedelta(days=3)
    block = document_block(chunk(1, "text", updated_at=uploaded))
    assert f'"uploaded": "{uploaded.date().isoformat()}"' in block["context"]
    assert "uploaded" not in document_block(chunk(1, "text"))["context"]


@pytest.mark.parametrize(
    ("question", "sections", "named"),
    [
        ("What is his education?", ["EDUCATION"], True),
        ("what about his education details", ["EDUCATION"], True),
        ("What projects has he built?", ["EXPERIENCE", "PROJECTS"], True),
        ("Which project uses reranking?", ["PROJECT WORK"], True),
        ("What is his salary?", ["EDUCATION", "PROJECTS"], False),
        ("What is his education?", [], False),
        ("Tell me about it", ["ABOUT"], False),  # stop words never name a section
    ],
)
def test_a_question_names_a_section_by_its_title_words(question, sections, named) -> None:
    assert names_section(question, sections) is named


def test_a_question_naming_the_best_passages_section_is_asked_not_refused() -> None:
    """KI-100: a low reranker score on a short résumé section is weak evidence, not none."""
    low = [-6.8, -9.0]
    named = assess_evidence(
        "What is his education?",
        low,
        ["EDUCATION ..."],
        scorer="model",
        thresholds=THRESHOLDS,
        top_sections=["EDUCATION"],
    )
    other = assess_evidence(
        "What is his salary?",
        low,
        ["EDUCATION ..."],
        scorer="model",
        thresholds=THRESHOLDS,
        top_sections=["EDUCATION"],
    )
    assert named.level == "weak" and named.sufficient_to_ask
    assert other.level == "insufficient" and not other.sufficient_to_ask


def test_request_words_are_not_topic_words() -> None:
    assert question_terms("Tell me his education details, please") == ["education"]


def test_the_sections_of_the_three_best_passages_count() -> None:
    """KI-101: a summary mentioning "projects" outranked the PROJECTS section itself."""
    from types import SimpleNamespace

    from app.services.answering import sections_of_best

    def passage(score, *sections):
        return SimpleNamespace(score=score, metadata={"sections": list(sections)})

    results = [
        passage(-9.5, "BLOOD BANK SYSTEM"),
        passage(-6.9, "SUMMARY"),
        passage(-7.4, "PROJECTS"),
        passage(-11.0, "TECHNICAL SKILLS"),
        passage(-7.4, "PROJECTS"),
    ]
    assert sections_of_best(results) == ["SUMMARY", "PROJECTS"]
    assert names_section("about his projects", sections_of_best(results))
    assert not names_section("his skills", sections_of_best(results))
    assert sections_of_best([]) == []
    # Older chunks record only their first section.
    assert sections_of_best([SimpleNamespace(score=1.0, metadata={"section": "EDUCATION"})]) == [
        "EDUCATION"
    ]
