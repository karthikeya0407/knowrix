"""Experiment J: when should an answer be withheld for lack of evidence? (Phase 13, TD-084)

Each question goes through the production retrieval step answers use (POST /search/retrieve:
hybrid search, cross-encoder reranking, top 8 of 10 candidates) and the production context
selection (3,000-token budget). For each question it records the reranker's best score and
the share of the question's content words found in the context (`app.generation.evidence`).

Questions fall into three groups:
- **answerable, found:** the evidence is in the context; withholding the answer is a mistake.
- **answerable, missed:** retrieval did not bring the evidence; withholding is correct,
  because the model could only guess.
- **unanswerable:** the documents do not answer it; withholding is correct.

Then thresholds are swept: for each cut-off, the share of each group that would be withheld.

Run from `backend/` with the server running (cross-encoder reranker, the default):
    uv run python -m experiments.abstention_thresholds service <folder>/docs \
        evaluation/datasets/knowrix_docs_v1.json evaluation/datasets/knowrix_keywords_v1.json \
        evaluation/datasets/knowrix_unanswerable_v1.json --save results.json
    uv run python -m experiments.abstention_thresholds analyse results.json

Then the check of the production answer path: with the server started with the stand-in
model (`KNOWRIX_LLM_PROVIDER=fake`, no cost), every question is asked through POST /chat and
the reasons for withholding and the conflicts reported are counted, per group:
    uv run python -m experiments.abstention_thresholds chat <folder>/docs results.json \
        evaluation/datasets/knowrix_docs_v1.json evaluation/datasets/knowrix_keywords_v1.json \
        evaluation/datasets/knowrix_unanswerable_v1.json
"""

import argparse
import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.chunking.engine import whole_text
from app.chunking.tokens import ApproximateTokenCounter
from app.generation.context import select_context
from app.generation.evidence import term_coverage
from app.retrieval.base import RetrievedChunk
from app.retrieval.evaluation import Span, covered_evidence, evidence_spans, load_dataset
from experiments.chunking_comparison import load_corpus
from experiments.retrieval_evaluation import call, uploaded_corpus

TOP_K = 8
CANDIDATES = 10
CONTEXT_TOKENS = 3000
MAX_FALSE_ABSTENTION = 0.05  # at most 1 in 20 answerable-and-found questions withheld


def collect(folder: Path, dataset_paths: list[Path], base: str) -> list[dict]:
    corpus = load_corpus(folder)
    texts = {name: whole_text(blocks) for name, blocks in corpus.items()}
    by_basename = {Path(name).name: name for name in corpus}
    datasets = [load_dataset(path) for path in dataset_paths]
    rows = []
    with uploaded_corpus(folder, list(corpus), base) as token:
        for dataset in datasets:
            evidence = evidence_spans(dataset, texts)
            access = token()
            for question in dataset.questions:
                status, body = call(
                    base,
                    "POST",
                    "/search/retrieve",
                    access,
                    body={
                        "query": question.question,
                        "top_k": TOP_K,
                        "rerank": {"candidates": CANDIDATES},
                    },
                )
                if status != 200:
                    raise RuntimeError(f"search failed: {status} {body}")
                results = [
                    RetrievedChunk(
                        rank=r["rank"],
                        score=r["score"],
                        chunk_id=uuid.UUID(r["chunk_id"]),
                        document_id=uuid.UUID(r["document_id"]),
                        document_title=r["document_title"],
                        filename=r["filename"],
                        content_type=r["content_type"],
                        version_number=r["version_number"],
                        chunk_index=r["chunk_index"],
                        content=r["content"],
                        token_count=r["token_count"],
                        page_number=r["page_number"],
                        start_char=r["start_char"],
                        end_char=r["end_char"],
                        metadata=r.get("metadata") or {},
                    )
                    for r in body["results"]
                ]
                context = select_context(results, CONTEXT_TOKENS, ApproximateTokenCounter())
                spans = [
                    Span(by_basename[c.filename], c.start_char, c.end_char) for c in context.chunks
                ]
                found = any(covered_evidence(span, evidence[question.id]) for span in spans)
                coverage, missing = term_coverage(
                    question.question, [c.content for c in context.chunks]
                )
                if not dataset.answerable:
                    group = "unanswerable"
                else:
                    group = "answerable, found" if found else "answerable, missed"
                rows.append(
                    {
                        "dataset": dataset.name,
                        "id": question.id,
                        "tags": list(question.tags),
                        "group": group,
                        "scores": [r.score for r in results],
                        "top": max((r.score for r in results), default=None),
                        "coverage": coverage,
                        "missing": missing,
                        # The context, for tuning the conflict check offline.
                        "context": [
                            {
                                "number": c.number,
                                "document_id": str(c.document_id),
                                "filename": c.filename,
                                "content": c.content,
                            }
                            for c in context.chunks
                        ],
                    }
                )
                print(
                    f"{question.id:4} {group:19} top {rows[-1]['top']:7.3f} "
                    f"coverage {coverage:.2f} missing {missing}",
                    flush=True,
                )
    return rows


GROUPS = ("answerable, found", "answerable, missed", "unanswerable")


def rates(rows: list[dict], withheld) -> dict[str, float]:
    out = {}
    for group in GROUPS:
        members = [row for row in rows if row["group"] == group]
        out[group] = sum(withheld(row) for row in members) / len(members) if members else 0.0
    return out


def analyse(rows: list[dict]) -> None:
    counts = {group: sum(row["group"] == group for row in rows) for group in GROUPS}
    print("Questions per group: " + ", ".join(f"{g} {n}" for g, n in counts.items()))
    print()
    print("Best reranker score per group (min / 10th pct / median / 90th pct / max):")
    for group in GROUPS:
        tops = sorted(row["top"] for row in rows if row["group"] == group)
        if not tops:
            continue

        def at(share: float, values: list[float] = tops) -> float:
            return values[min(len(values) - 1, int(share * len(values)))]

        print(
            f"- {group}: {tops[0]:.2f} / {at(0.1):.2f} / {at(0.5):.2f} / {at(0.9):.2f} / "
            f"{tops[-1]:.2f}"
        )
    print()
    print("Term coverage per group (min / median / max; share with every word found):")
    for group in GROUPS:
        values = sorted(row["coverage"] for row in rows if row["group"] == group)
        if values:
            full = sum(v == 1.0 for v in values) / len(values)
            print(
                f"- {group}: {values[0]:.2f} / {values[len(values) // 2]:.2f} / "
                f"{values[-1]:.2f}; {full:.0%}"
            )
    print()
    print("Withhold when the best score is below the cut-off:")
    print("| Cut-off | answerable, found (mistakes) | answerable, missed | unanswerable |")
    print("|---|---|---|---|")
    cutoffs = sorted({round(row["top"], 1) for row in rows} | {x / 2 for x in range(-20, 21)})
    best = None
    for cutoff in cutoffs:
        r = rates(rows, lambda row, c=cutoff: row["top"] < c)
        if r["answerable, found"] <= MAX_FALSE_ABSTENTION:
            best = cutoff
        if -10 <= cutoff <= 10 and float(cutoff * 2).is_integer():
            print(
                f"| {cutoff:.1f} | {r['answerable, found']:.0%} | "
                f"{r['answerable, missed']:.0%} | {r['unanswerable']:.0%} |"
            )
    if best is not None:
        r = rates(rows, lambda row: row["top"] < best)
        print(
            f"\nHighest cut-off withholding at most {MAX_FALSE_ABSTENTION:.0%} of answerable-"
            f"and-found questions: {best:.1f}: withholds {r['unanswerable']:.0%} of "
            f"unanswerable, {r['answerable, missed']:.0%} of answerable-but-missed, "
            f"{r['answerable, found']:.0%} of answerable-and-found."
        )
    print()
    print("Score cut-off combined with term coverage (withhold if score < s OR coverage < c):")
    print("| s | c | answerable, found | answerable, missed | unanswerable |")
    print("|---|---|---|---|---|")
    for score_cutoff in sorted({best or 0.0, 0.0, -2.0, -4.0}):
        for coverage_cutoff in (0.5, 0.6, 0.7, 0.75, 0.8):
            r = rates(
                rows,
                lambda row, s=score_cutoff, c=coverage_cutoff: (
                    row["top"] < s or row["coverage"] < c
                ),
            )
            print(
                f"| {score_cutoff:.1f} | {coverage_cutoff:.2f} | {r['answerable, found']:.0%} | "
                f"{r['answerable, missed']:.0%} | {r['unanswerable']:.0%} |"
            )
    print()
    print("Mistakes at the chosen cut-off (answerable and found, but withheld):")
    for row in rows:
        if best is not None and row["group"] == "answerable, found" and row["top"] < best:
            print(f"- {row['id']}: top {row['top']:.2f}, coverage {row['coverage']:.2f}")
    print("Unanswerable questions answered at the chosen cut-off:")
    for row in rows:
        if best is not None and row["group"] == "unanswerable" and row["top"] >= best:
            print(
                f"- {row['id']} ({', '.join(row['tags'])}): top {row['top']:.2f}, coverage "
                f"{row['coverage']:.2f}, missing {row['missing']}"
            )


def check_chat(folder: Path, results: Path, dataset_paths: list[Path], base: str) -> None:
    groups = {
        (row["dataset"], row["id"]): row["group"]
        for row in json.loads(results.read_text(encoding="utf-8"))
    }
    corpus = load_corpus(folder)
    tally: dict[str, dict[str, int]] = {group: {} for group in GROUPS}
    conflicts = {group: 0 for group in GROUPS}
    totals = {group: 0 for group in GROUPS}
    examples = []
    with uploaded_corpus(folder, list(corpus), base) as token:
        for path in dataset_paths:
            dataset = load_dataset(path)
            access = token()

            def ask(question, access: str = access):
                return call(base, "POST", "/chat", access, body={"question": question.question})

            # Outcomes are counted, not times, so questions may run side by side.
            with ThreadPoolExecutor(4) as pool:
                replies = list(pool.map(ask, dataset.questions))
            for question, (status, body) in zip(dataset.questions, replies, strict=True):
                if status != 200:
                    raise RuntimeError(f"chat failed: {status} {body}")
                group = groups[(dataset.name, question.id)]
                reason = body["abstention"]["reason"] if body["abstention"] else "answered"
                tally[group][reason] = tally[group].get(reason, 0) + 1
                totals[group] += 1
                if body["conflicts"]:
                    conflicts[group] += 1
                    if len(examples) < 6:
                        c = body["conflicts"][0]
                        examples.append(
                            (
                                question.id,
                                c["kind"],
                                c["first"]["sentence"],
                                c["second"]["sentence"],
                            )
                        )
    print("| Group | Questions | Outcome counts | Answers with a reported conflict |")
    print("|---|---|---|---|")
    for group in GROUPS:
        outcomes = ", ".join(f"{k} {v}" for k, v in sorted(tally[group].items()))
        print(f"| {group} | {totals[group]} | {outcomes} | {conflicts[group]} |")
    print("\nConflict examples (question, kind, first sentence | second sentence):")
    for question_id, kind, first, second in examples:
        print(f"- {question_id} {kind}: {first[:120]} | {second[:120]}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Abstention thresholds (Experiment J)")
    sub = parser.add_subparsers(dest="mode", required=True)
    service = sub.add_parser("service")
    service.add_argument("folder", type=Path)
    service.add_argument("datasets", type=Path, nargs="+")
    service.add_argument("--save", type=Path, required=True)
    service.add_argument("--base-url", default="http://127.0.0.1:8001/api/v1")
    offline = sub.add_parser("analyse")
    offline.add_argument("results", type=Path)
    chat = sub.add_parser("chat")
    chat.add_argument("folder", type=Path)
    chat.add_argument("results", type=Path)
    chat.add_argument("datasets", type=Path, nargs="+")
    chat.add_argument("--base-url", default="http://127.0.0.1:8001/api/v1")
    args = parser.parse_args()
    if args.mode == "chat":
        check_chat(args.folder, args.results, args.datasets, args.base_url)
        return
    if args.mode == "service":
        rows = collect(args.folder, args.datasets, args.base_url)
        args.save.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    else:
        rows = json.loads(args.results.read_text(encoding="utf-8"))
    analyse(rows)


if __name__ == "__main__":
    main()
