"""Experiments C and H: hybrid retrieval with and without cross-encoder reranking (Phase 11).

Starts from each question's production rankings (dense and sparse top 50 from the live API,
saved by `experiments.fusion_variants --rankings`), fuses them as the service does (RRF k 60,
20 candidates each), and reranks the first N fused candidates with each cross-encoder model
(local ONNX models through fastembed, downloaded once from Hugging Face). A chunk's text is
its slice of the extracted document text, exactly as stored (TD-060).

A cross-encoder scores each (question, chunk) pair on its own, so every candidate is scored
once per model and "rerank the first N" sorts the first N by those scores. Latency is timed
separately by reranking N candidates per question, as the service would.

Run from `backend/`:
    uv run python -m experiments.rerank_variants <folder>/docs <rankings.json> \
        evaluation/datasets/knowrix_docs_v1.json evaluation/datasets/knowrix_keywords_v1.json
"""

import argparse
import json
import time
from pathlib import Path

from fastembed.rerank.cross_encoder import TextCrossEncoder

from app.chunking.engine import whole_text
from app.retrieval.evaluation import Span, average, evidence_spans, load_dataset, score_question
from app.retrieval.fusion import Ranked, reciprocal_rank_fusion
from app.retrieval.rerank import register_quantized_models
from experiments.chunking_comparison import load_corpus
from experiments.retrieval_evaluation import KS

MODELS = [
    "Xenova/ms-marco-MiniLM-L-6-v2",
    "knowrix/ms-marco-MiniLM-L-6-v2-int8",
    "Xenova/ms-marco-MiniLM-L-12-v2",
    "knowrix/ms-marco-MiniLM-L-12-v2-int8",
    "jinaai/jina-reranker-v1-tiny-en",
    "jinaai/jina-reranker-v1-turbo-en",
    "BAAI/bge-reranker-base",
    "BAAI/bge-reranker-v2-m3-int8",
]
DEPTHS = (10, 20, 30, 40)  # fused candidates reranked
TIMED_DEPTHS = (10, 20)  # timed on every third question
PER_RETRIEVER = 20
TOP = 10


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, round(share * len(ordered) + 0.5) - 1)]


def main() -> None:
    parser = argparse.ArgumentParser(description="Reranking (Experiments C and H)")
    parser.add_argument("folder", type=Path)
    parser.add_argument("rankings", type=Path)
    parser.add_argument("datasets", type=Path, nargs="+")
    parser.add_argument("--cache", type=Path, default=Path(".models"))
    parser.add_argument("--models", nargs="*", default=MODELS)
    args = parser.parse_args()

    register_quantized_models()
    collected = json.loads(args.rankings.read_text(encoding="utf-8"))
    corpus = load_corpus(args.folder)
    texts = {name: whole_text(blocks) for name, blocks in corpus.items()}
    datasets = [load_dataset(path) for path in args.datasets]

    # Per question: the fused candidates (span, text), in hybrid order.
    questions = []
    for dataset in datasets:
        evidence = evidence_spans(dataset, texts)
        for question in dataset.questions:
            lists, spans = {}, {}
            for name in ("dense", "sparse"):
                items = collected[dataset.name][question.id][name][:PER_RETRIEVER]
                lists[name] = [Ranked(r["chunk_id"], r["score"]) for r in items]
                for r in items:
                    spans[r["chunk_id"]] = Span(r["file"], r["start_char"], r["end_char"])
            fused = [spans[item.key] for item in reciprocal_rank_fusion(lists, k=60)]
            candidates = [(span, texts[span.file][span.start : span.end]) for span in fused]
            questions.append((dataset.name, question, evidence[question.id], candidates))
    print(
        f"{len(questions)} questions; fused candidates per question: "
        f"min {min(len(q[3]) for q in questions)}, max {max(len(q[3]) for q in questions)}"
    )

    def report(label: str, ranked_by_question: list[list[Span]], timing: str = "") -> None:
        cells, everything = [], []
        for dataset in datasets:
            scores = [
                score_question(ranked[:TOP], q[2], KS)
                for q, ranked in zip(questions, ranked_by_question, strict=True)
                if q[0] == dataset.name
            ]
            everything += scores
            mean = average(scores)
            cells.append(
                f"{mean['recall@1']:.3f} / {mean['recall@10']:.3f} / {mean['mrr']:.3f} / "
                f"{mean['ndcg@10']:.3f}"
            )
        mean = average(everything)
        cells.append(
            f"{mean['recall@1']:.3f} / {mean['recall@10']:.3f} / {mean['mrr']:.3f} / "
            f"{mean['ndcg@10']:.3f}"
        )
        print(f"| {label} | " + " | ".join(cells) + f" | {timing} |", flush=True)

    names = [f"{d.name} ({len(d.questions)})" for d in datasets] + ["all"]
    print(
        "| Variant | "
        + " | ".join(f"{n}: recall@1 / recall@10 / MRR / NDCG@10" for n in names)
        + " | Rerank ms p50 / p95 |"
    )
    print("|---" * (len(names) + 2) + "|")
    report("hybrid, no reranking", [[span for span, _ in q[3]] for q in questions])

    for model_name in args.models:
        started = time.perf_counter()
        model = TextCrossEncoder(model_name, cache_dir=str(args.cache))
        list(model.rerank("warm up", ["warm up"]))
        loaded = time.perf_counter() - started
        # One score per (question, candidate).
        scores = [list(model.rerank(q[1].question, [text for _, text in q[3]])) for q in questions]
        timings = {}
        for depth in TIMED_DEPTHS:
            values = []
            for q in questions[::3]:
                begun = time.perf_counter()
                list(model.rerank(q[1].question, [text for _, text in q[3][:depth]]))
                values.append((time.perf_counter() - begun) * 1000)
            timings[depth] = (percentile(values, 0.5), percentile(values, 0.95))
        print(f"<!-- {model_name}: loaded (incl. download if new) in {loaded:.1f} s -->")
        for depth in DEPTHS:
            ranked = []
            for q, question_scores in zip(questions, scores, strict=True):
                top = list(zip(q[3][:depth], question_scores[:depth], strict=False))
                top.sort(key=lambda pair: -pair[1])
                ranked.append([span for (span, _), _ in top] + [s for s, _ in q[3][depth:]])
            timing = (
                f"{timings[depth][0]:.0f} / {timings[depth][1]:.0f}" if depth in timings else ""
            )
            report(f"{model_name}, rerank {depth}", ranked, timing)


if __name__ == "__main__":
    main()
