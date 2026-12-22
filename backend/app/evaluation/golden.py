"""Golden datasets as stored in the database: frozen, versioned question sets.

One item is `{"id", "question", "answerable", "evidence": [{"file", "quote"}], "tags"}`, the
format of `evaluation/datasets/*.json`. A content hash identifies a version, so importing the
same questions twice gives the same version, and any change gives a new one.
"""

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import PurePosixPath
from typing import Any

from app.retrieval.evaluation import Dataset, DatasetError, Evidence, Question


def to_items(dataset: Dataset) -> list[dict[str, Any]]:
    return [
        {
            "id": question.id,
            "question": question.question,
            "answerable": question.answerable,
            "evidence": [{"file": e.file, "quote": e.quote} for e in question.evidence],
            "tags": list(question.tags),
        }
        for question in dataset.questions
    ]


def from_items(name: str, version: int, items: Sequence[Mapping[str, Any]]) -> Dataset:
    """The stored questions, with each evidence file reduced to its file name: documents are
    uploaded without their folders."""
    paths: dict[str, str] = {}
    questions = []
    for item in items:
        evidence = []
        for entry in item["evidence"]:
            filename = PurePosixPath(entry["file"].replace("\\", "/")).name
            if paths.setdefault(filename, entry["file"]) != entry["file"]:
                raise DatasetError(
                    f"{paths[filename]!r} and {entry['file']!r} have the same file name"
                )
            evidence.append(Evidence(filename, entry["quote"]))
        questions.append(
            Question(
                id=item["id"],
                question=item["question"],
                evidence=tuple(evidence),
                tags=tuple(item.get("tags", ())),
                answerable=item["answerable"],
            )
        )
    return Dataset(name, str(version), {}, tuple(questions))


def content_hash(items: Sequence[Mapping[str, Any]]) -> str:
    """SHA-256 of the questions (order included), as 64 hexadecimal characters."""
    text = json.dumps(list(items), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def merge(datasets: Sequence[Dataset]) -> list[dict[str, Any]]:
    """The questions of several datasets as one list, each tagged with the set it came from.
    Question ids must be unique across the sets."""
    items = []
    seen: set[str] = set()
    for dataset in datasets:
        for item in to_items(dataset):
            if item["id"] in seen:
                raise DatasetError(f"question id {item['id']!r} is used by two datasets")
            seen.add(item["id"])
            items.append({**item, "tags": [*item["tags"], f"set:{dataset.name}"]})
    return items
