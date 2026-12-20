"""Experiments B and G: dense only, sparse only, and hybrid fusion variants (Phase 10).

Uploads the corpus to a running server (throwaway account, deleted afterwards), asks every
question of the given question sets through `POST /search` once with `dense` and once with
`sparse` (top 50 each), then fuses those exact production rankings offline with
`app.retrieval.fusion` in many configurations: RRF with different `k`, candidate counts and
weights, and weighted min-max normalised scores. Every variant is scored on the top 10 with
`app.retrieval.evaluation`, per question set and over all questions.

Run from `backend/` with the server on port 8001:
    uv run python -m experiments.fusion_variants <folder>/docs \
        evaluation/datasets/knowrix_docs_v1.json evaluation/datasets/knowrix_keywords_v1.json
"""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from app.chunking.engine import whole_text
from app.retrieval.evaluation import Span, average, evidence_spans, load_dataset, score_question
from app.retrieval.fusion import Ranked, fuse
from experiments.chunking_comparison import load_corpus
from experiments.retrieval_evaluation import KS, call, uploaded_corpus

CANDIDATES = 50  # the API's largest top_k
TOP = 10
COLUMNS = ("recall@1", "recall@3", "recall@5", "recall@10", "precision@5", "mrr", "ndcg@10")


@dataclass(frozen=True)
class Variant:
    label: str
    method: str  # "dense", "sparse", "rrf" or "weighted"
    candidates: int = CANDIDATES
    k: int = 60
    dense_weight: float = 1.0
    sparse_weight: float = 1.0


def variants() -> list[Variant]:
    found = [Variant("dense only", "dense"), Variant("sparse only", "sparse")]
    for k in (10, 30, 60, 100):
        for candidates in (10, 20, 50):
            found.append(Variant(f"RRF k {k}, {candidates} each", "rrf", candidates, k))
    for dense, sparse in ((2.0, 1.0), (1.0, 2.0), (1.5, 1.0)):
        found.append(
            Variant(
                f"RRF k 60, 50 each, weights {dense:g}:{sparse:g}", "rrf", 50, 60, dense, sparse
            )
        )
    for candidates in (20, 50):
        for dense, sparse in ((0.5, 0.5), (0.7, 0.3), (0.3, 0.7)):
            found.append(
                Variant(
                    f"min-max weighted {dense:g}:{sparse:g}, {candidates} each",
                    "weighted",
                    candidates,
                    60,
                    dense,
                    sparse,
                )
            )
    return found


def ranked(results: list[dict], spans: dict[str, Span]) -> list[Ranked]:
    for r in results:
        spans[r["chunk_id"]] = Span(r["file"], r["start_char"], r["end_char"])
    return [Ranked(r["chunk_id"], r["score"]) for r in results]


def top_spans(variant: Variant, dense: list[dict], sparse: list[dict]) -> list[Span]:
    spans: dict[str, Span] = {}
    lists = {
        "dense": ranked(dense[: variant.candidates], spans),
        "sparse": ranked(sparse[: variant.candidates], spans),
    }
    if variant.method in ("dense", "sparse"):
        keys = [item.key for item in lists[variant.method][:TOP]]
    else:
        fused = fuse(
            lists,
            method=variant.method,  # type: ignore[arg-type]
            k=variant.k,
            weights={"dense": variant.dense_weight, "sparse": variant.sparse_weight},
        )
        keys = [item.key for item in fused[:TOP]]
    return [spans[key] for key in keys]


def collect(folder: Path, datasets, base: str) -> dict:
    """Each question's dense and sparse top 50 from the live API."""
    corpus = load_corpus(folder)
    by_basename = {Path(name).name: name for name in corpus}
    collected: dict = {}
    with uploaded_corpus(folder, list(corpus), base) as token:
        for dataset in datasets:
            access = token()
            for question in dataset.questions:
                for retriever in ("dense", "sparse"):
                    body = {"query": question.question, "top_k": CANDIDATES, "retriever": retriever}
                    status, answer = call(base, "POST", "/search", access, body=body)
                    if status != 200:
                        raise RuntimeError(f"search failed: {status} {answer}")
                    collected.setdefault(dataset.name, {}).setdefault(question.id, {})[
                        retriever
                    ] = [
                        {
                            "chunk_id": r["chunk_id"],
                            "score": r["score"],
                            "file": by_basename[r["filename"]],
                            "start_char": r["start_char"],
                            "end_char": r["end_char"],
                        }
                        for r in answer["results"]
                    ]
    return collected


def main() -> None:
    parser = argparse.ArgumentParser(description="Fusion variants (Experiments B and G)")
    parser.add_argument("folder", type=Path, help="the exported docs folder (the corpus)")
    parser.add_argument("datasets", type=Path, nargs="+")
    parser.add_argument("--base-url", default="http://127.0.0.1:8001/api/v1")
    parser.add_argument("--rankings", type=Path, help="save (or, if it exists, reuse) rankings")
    args = parser.parse_args()

    datasets = [load_dataset(path) for path in args.datasets]
    if args.rankings and args.rankings.exists():
        collected = json.loads(args.rankings.read_text(encoding="utf-8"))
    else:
        collected = collect(args.folder, datasets, args.base_url)
        if args.rankings:
            args.rankings.write_text(json.dumps(collected), encoding="utf-8")

    texts = {name: whole_text(blocks) for name, blocks in load_corpus(args.folder).items()}
    evidence = {dataset.name: evidence_spans(dataset, texts) for dataset in datasets}
    names = [f"{d.name} ({len(d.questions)})" for d in datasets] + ["all questions"]
    print(
        "| Variant | " + " | ".join(f"{name}: recall@10 / MRR / NDCG@10" for name in names) + " |"
    )
    print("|---" * (len(names) + 1) + "|")
    detail = []
    for variant in variants():
        cells, everything = [], []
        for dataset in datasets:
            scores = [
                score_question(
                    top_spans(
                        variant, *(collected[dataset.name][q.id][r] for r in ("dense", "sparse"))
                    ),
                    evidence[dataset.name][q.id],
                    KS,
                )
                for q in dataset.questions
            ]
            everything += scores
            mean = average(scores)
            cells.append(f"{mean['recall@10']:.3f} / {mean['mrr']:.3f} / {mean['ndcg@10']:.3f}")
            detail.append((variant.label, dataset.name, mean))
        mean = average(everything)
        cells.append(f"{mean['recall@10']:.3f} / {mean['mrr']:.3f} / {mean['ndcg@10']:.3f}")
        detail.append((variant.label, "all", mean))
        print(f"| {variant.label} | " + " | ".join(cells) + " |", flush=True)

    print("\nFull metrics for the main variants:")
    print("| Variant | Questions | " + " | ".join(COLUMNS) + " |")
    print("|---" * (len(COLUMNS) + 2) + "|")
    main_labels = {
        "dense only",
        "sparse only",
        "RRF k 60, 50 each",
        "min-max weighted 0.5:0.5, 50 each",
    }
    for label, name, mean in detail:
        if label in main_labels:
            print(f"| {label} | {name} | " + " | ".join(f"{mean[c]:.3f}" for c in COLUMNS) + " |")


if __name__ == "__main__":
    main()
