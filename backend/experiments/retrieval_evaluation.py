"""Retrieval evaluation: Experiments E part 2, D part 2 and A, and the search service itself.

Two modes, both scored with `app.retrieval.evaluation` against a question set whose answers
are marked as quotes in the corpus (`evaluation/datasets/knowrix_docs_v1.json`):

memory   Reads and chunks the corpus with the real pipeline, embeds the chunks with each
         model, and ranks them by exact cosine similarity (no database, no index): the fair
         way to compare models, query prefixes and chunking settings.
service  Uploads the corpus to a running server with a throwaway account (random password,
         never shown), waits for processing, asks every question through `POST /search`,
         and measures quality and latency end to end (HNSW index, filters, HTTP). Deletes
         the documents afterwards.

Run from the backend folder, with the corpus exported from the commit the dataset names:
    git -C .. archive --format=zip -o docs.zip f0aabfe docs   (then unzip it somewhere)
    uv run python -m experiments.retrieval_evaluation memory <folder>/docs --suite models
    uv run python -m experiments.retrieval_evaluation service <folder>/docs \
        --retriever dense sparse --dataset evaluation/datasets/knowrix_docs_v1.json \
        evaluation/datasets/knowrix_keywords_v1.json
"""

import argparse
import json
import secrets
import statistics
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from app.chunking.config import ChunkingConfig, ChunkingStrategy
from app.chunking.engine import SourceBlock, TextChunk, chunk_blocks, whole_text
from app.chunking.tokens import ApproximateTokenCounter
from app.embeddings.base import ChunkingEmbedder
from app.embeddings.fastembed_model import FastEmbedModel
from app.embeddings.validation import validate_vectors
from app.retrieval.evaluation import (
    Dataset,
    Span,
    average,
    evidence_spans,
    load_dataset,
    score_question,
)
from experiments.chunking_comparison import load_corpus

DATASET = Path("evaluation/datasets/knowrix_docs_v1.json")
BGE_PREFIX = "Represent this sentence for searching relevant passages: "
KS = (1, 3, 5, 10)
TOP = 10
COUNTER = ApproximateTokenCounter()
COLUMNS = ("recall@1", "recall@3", "recall@5", "recall@10", "precision@5", "mrr", "ndcg@10")


@dataclass(frozen=True)
class Config:
    label: str
    model: str
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)
    prefix: str = ""


def suites() -> dict[str, list[Config]]:
    default = ChunkingConfig()

    def chunking(strategy: str, size: int, overlap: int, aware: bool = True) -> ChunkingConfig:
        return ChunkingConfig(ChunkingStrategy(strategy), size, overlap, aware)

    small = "BAAI/bge-small-en-v1.5"
    return {
        "models": [
            Config("bge-small", small),
            Config("bge-small + prefix", small, default, BGE_PREFIX),
            Config("arctic-embed-s", "snowflake/snowflake-arctic-embed-s"),
            Config(
                "arctic-embed-s + prefix", "snowflake/snowflake-arctic-embed-s", default, BGE_PREFIX
            ),
            Config("bge-base", "BAAI/bge-base-en-v1.5"),
            Config("bge-base + prefix", "BAAI/bge-base-en-v1.5", default, BGE_PREFIX),
            Config("all-MiniLM-L6-v2", "sentence-transformers/all-MiniLM-L6-v2"),
        ],
        "chunking": [
            Config("recursive 256/32", small, chunking("recursive", 256, 32)),
            Config("recursive 512/64 (default)", small, default),
            Config("recursive 1024/128", small, chunking("recursive", 1024, 128)),
            Config("recursive 512/64, not aware", small, chunking("recursive", 512, 64, False)),
            Config("sentence 512/64", small, chunking("sentence", 512, 64)),
            Config("fixed 512/64", small, chunking("fixed", 512, 64)),
            Config("fixed 512/64, not aware", small, chunking("fixed", 512, 64, False)),
            Config("semantic 512/64", small, chunking("semantic", 512, 64)),
        ],
    }


# --- memory mode --------------------------------------------------------------------------


@dataclass
class Prepared:
    chunks: list[tuple[str, TextChunk]]
    vectors: np.ndarray
    seconds: float


def prepare(
    corpus: dict[str, list[SourceBlock]], config: Config, model: FastEmbedModel
) -> Prepared:
    started = time.perf_counter()
    embedder = ChunkingEmbedder(model) if config.chunking.strategy == "semantic" else None
    chunks = [
        (name, chunk)
        for name, blocks in corpus.items()
        for chunk in chunk_blocks(blocks, config.chunking, COUNTER, embedder)
    ]
    texts = [chunk.content for _, chunk in chunks]
    vectors = validate_vectors(model.embed_documents(texts), len(texts), model.dimensions)
    return Prepared(chunks, np.asarray(vectors, dtype=np.float32), time.perf_counter() - started)


def run_memory(folder: Path, dataset: Dataset, configs: list[Config], cache: Path) -> None:
    corpus = load_corpus(folder)
    texts = {name: whole_text(blocks) for name, blocks in corpus.items()}
    evidence = evidence_spans(dataset, texts)
    print(f"corpus: {len(corpus)} files; questions: {len(dataset.questions)}")
    print(
        "| Configuration | Chunks | Mean tokens | Tokens in top 5 | "
        + " | ".join(COLUMNS)
        + " | Prepare s | Query ms p50 |"
    )
    print("|---" * (len(COLUMNS) + 6) + "|")
    models: dict[str, FastEmbedModel] = {}
    prepared: dict[tuple[str, ChunkingConfig], Prepared] = {}
    for config in configs:
        model = models.get(config.model)
        if model is None:
            model = models[config.model] = FastEmbedModel(config.model, cache_dir=cache)
            model.spec()
        model.query_prefix = config.prefix
        key = (config.model, config.chunking)
        if key not in prepared:
            prepared[key] = prepare(corpus, config, model)
        data = prepared[key]

        per_question, top5_tokens, query_ms = [], [], []
        for question in dataset.questions:
            started = time.perf_counter()
            query = np.asarray(model.embed_query(question.question), dtype=np.float32)
            query_ms.append((time.perf_counter() - started) * 1000)
            query /= np.linalg.norm(query)
            best = np.argsort(-(data.vectors @ query))[:TOP]
            ranked = [data.chunks[i] for i in best]
            results = [Span(name, chunk.start_char, chunk.end_char) for name, chunk in ranked]
            per_question.append(score_question(results, evidence[question.id], KS))
            top5_tokens.append(sum(chunk.token_count for _, chunk in ranked[:5]))
        scores = average(per_question)
        sizes = [chunk.token_count for _, chunk in data.chunks]
        print(
            f"| {config.label} | {len(sizes)} | {statistics.fmean(sizes):.0f} "
            f"| {statistics.fmean(top5_tokens):.0f} | "
            + " | ".join(f"{scores[name]:.3f}" for name in COLUMNS)
            + f" | {data.seconds:.1f} | {statistics.median(query_ms):.1f} |",
            flush=True,
        )


# --- service mode -------------------------------------------------------------------------


def call(base: str, method: str, path: str, token=None, body=None, upload=None):
    headers = {}
    data = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if upload is not None:
        boundary = uuid.uuid4().hex
        name, content = upload
        data = (
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n"
            ).encode()
            + content
            + f"\r\n--{boundary}--\r\n".encode()
        )
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    request = urllib.request.Request(base + path, data=data, headers=headers, method=method)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=300) as response:  # noqa: S310
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        return exc.code, json.loads(raw) if raw else None


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, round(share * len(ordered) + 0.5) - 1)]


@contextmanager
def uploaded_corpus(folder: Path, names: list[str], base: str) -> Iterator[Callable[[], str]]:
    """Upload the corpus with a throwaway account (random password, never shown), wait until
    every document is processed, and yield a function returning a fresh access token.
    Everything uploaded is deleted at the end, also when a step fails."""
    email = f"eval-{uuid.uuid4().hex[:8]}@example.com"
    password = secrets.token_urlsafe(24)
    call(base, "POST", "/auth/register", body={"email": email, "password": password})

    def token() -> str:  # access tokens last 15 minutes; log in again for each step
        return call(base, "POST", "/auth/login", body={"email": email, "password": password})[1][
            "access_token"
        ]

    access = token()
    documents: list[str] = []
    try:
        started = time.perf_counter()
        for name in names:
            status, doc = call(
                base,
                "POST",
                "/documents/upload",
                access,
                upload=(Path(name).name, (folder / name).read_bytes()),
            )
            if status != 201:
                raise RuntimeError(f"upload failed: {status} {doc}")
            documents.append(doc["id"])
        while True:
            states = [
                call(base, "GET", f"/documents/{d}/status", access)[1]["status"] for d in documents
            ]
            if all(state in ("ready", "failed") for state in states):
                break
            time.sleep(1)
        print(
            f"{len(documents)} documents processed in {time.perf_counter() - started:.1f} s; "
            f"states: {sorted(set(states))}"
        )
        yield token
    finally:
        access = token()
        deleted = sum(call(base, "DELETE", f"/documents/{d}", access)[0] == 204 for d in documents)
        print(f"deleted {deleted} of {len(documents)} documents")


def run_service(
    folder: Path, datasets: list[Dataset], retrievers: list[str], base: str, repeats: int
) -> None:
    corpus = load_corpus(folder)
    texts = {name: whole_text(blocks) for name, blocks in corpus.items()}
    by_basename = {Path(name).name: name for name in corpus}
    with uploaded_corpus(folder, list(corpus), base) as token:
        print(
            "| Retriever | Questions | " + " | ".join(COLUMNS) + " | Server p50 / p95 ms "
            "| Client p50 / p95 ms |"
        )
        print("|---" * (len(COLUMNS) + 4) + "|")
        for dataset in datasets:
            evidence = evidence_spans(dataset, texts)
            for retriever in retrievers:
                access = token()
                per_question, client_ms, server_ms = [], [], []
                for round_ in range(repeats):
                    for question in dataset.questions:
                        begun = time.perf_counter()
                        if retriever in ("hybrid", "retrieve"):
                            path, request = f"/search/{retriever}", {}
                        else:
                            path, request = "/search", {"retriever": retriever}
                        status, body = call(
                            base,
                            "POST",
                            path,
                            access,
                            body={"query": question.question, "top_k": TOP, **request},
                        )
                        elapsed = (time.perf_counter() - begun) * 1000
                        if status != 200:
                            raise RuntimeError(f"search failed: {status} {body}")
                        client_ms.append(elapsed)
                        server_ms.append(body["timings_ms"]["total"])
                        if round_ == 0:
                            results = [
                                Span(by_basename[r["filename"]], r["start_char"], r["end_char"])
                                for r in body["results"]
                            ]
                            per_question.append(score_question(results, evidence[question.id], KS))
                scores = average(per_question)
                print(
                    f"| {retriever} | {dataset.name} ({len(dataset.questions)}) | "
                    + " | ".join(f"{scores[name]:.3f}" for name in COLUMNS)
                    + f" | {percentile(server_ms, 0.5):.2f} / {percentile(server_ms, 0.95):.2f}"
                    + f" | {percentile(client_ms, 0.5):.1f} / {percentile(client_ms, 0.95):.1f} |",
                    flush=True,
                )


def main() -> None:
    parser = argparse.ArgumentParser(description="Retrieval evaluation (Experiments A, D2, E2)")
    parser.add_argument("mode", choices=("memory", "service"))
    parser.add_argument("folder", type=Path, help="the exported docs folder (the corpus)")
    parser.add_argument("--dataset", type=Path, nargs="+", default=[DATASET])
    parser.add_argument(
        "--retriever",
        nargs="+",
        default=["dense"],
        help="service mode: dense, sparse, hybrid and/or retrieve (hybrid + reranking)",
    )
    parser.add_argument("--suite", choices=("models", "chunking"), default="models")
    parser.add_argument("--only", nargs="*", help="run only configurations with these labels")
    parser.add_argument("--cache", type=Path, default=Path(".models"))
    parser.add_argument("--base-url", default="http://127.0.0.1:8001/api/v1")
    parser.add_argument("--repeats", type=int, default=3, help="service mode: latency rounds")
    args = parser.parse_args()
    datasets = [load_dataset(path) for path in args.dataset]
    if args.mode == "memory":
        configs = suites()[args.suite]
        if args.only:
            configs = [config for config in configs if config.label in args.only]
        for dataset in datasets:
            run_memory(args.folder, dataset, configs, args.cache)
    else:
        run_service(args.folder, datasets, args.retriever, args.base_url, args.repeats)


if __name__ == "__main__":
    main()
