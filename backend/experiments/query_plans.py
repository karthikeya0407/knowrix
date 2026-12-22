"""Query plans for the hot database queries (Phase 16, database optimization).

Uploads the corpus with a throwaway account through a running server (deleted afterwards),
then runs `EXPLAIN (ANALYZE, BUFFERS)` on the queries every search and answer uses, for a few
questions, and prints each plan's scan types, row counts and times. Run from `backend/`:
    uv run python -m experiments.query_plans <folder>/docs
"""

import argparse
import asyncio
import re
import sys
import uuid
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.expression import ClauseElement, Executable

from app.core.config import Settings
from app.db.postgres import PostgresDatabase
from app.embeddings.factory import create_embedding_model
from app.models import Document
from app.repositories.documents import _visible_to
from app.repositories.embeddings import nearest_query
from app.repositories.text_search import TextSearchRepository, bm25_query
from app.retrieval.text_search import split_phrases
from experiments.chunking_comparison import load_corpus
from experiments.retrieval_evaluation import call, uploaded_corpus

QUESTIONS = (
    "What is the biggest file someone can upload?",
    "Why does the local API server listen on 8001 instead of the usual port?",
    "IVFFlat probes recall",
)


SCAN = (
    r"(Index Only Scan|Index Scan|Bitmap Index Scan|Bitmap Heap Scan|Seq Scan)"
    r"( using \w+)? on \w+"
)
FULL = False


class Explain(Executable, ClauseElement):
    inherit_cache = False

    def __init__(self, statement) -> None:
        self.statement = statement


@compiles(Explain, "postgresql")
def _explain(element, compiler, **kw) -> str:
    return "EXPLAIN (ANALYZE, BUFFERS) " + compiler.process(element.statement, **kw)


async def plans(owner_id: uuid.UUID, settings: Settings) -> None:
    database = PostgresDatabase(settings)
    model = create_embedding_model(settings)
    spec = model.spec()
    try:
        async with database.session_factory() as session:
            for question in QUESTIONS:
                vector = model.embed_query(question)
                analysed = await TextSearchRepository(session).analyse(
                    question, split_phrases(question)
                )
                cases = {
                    "dense (nearest 20)": nearest_query(spec, vector, 20, owner_id),
                    "sparse (BM25 20)": bm25_query(analysed, 20, owner_id),
                }
                for name, statement in cases.items():
                    await report(session, f"{name} | {question[:50]}", statement)
            await report(
                session,
                "corpus fingerprint (cache key)",
                select(func.count(Document.id), func.max(Document.updated_at)).where(
                    Document.owner_id == owner_id
                ),
            )
            await report(
                session,
                "document list (page of 50)",
                _visible_to(select(Document), owner_id)
                .order_by(Document.created_at.desc(), Document.id.desc())
                .limit(50),
            )
    finally:
        await database.close()


async def report(session, name: str, statement) -> None:
    rows = [row[0] for row in await session.execute(Explain(statement))]
    scans = sorted(
        {
            m.group(0)
            for line in rows
            for m in re.finditer(
                SCAN,
                line,
            )
        }
    )
    timing = [line.strip() for line in rows if "Execution Time" in line or "Planning Time" in line]
    print(f"\n## {name}\n  " + "\n  ".join(scans) + "\n  " + " | ".join(timing), flush=True)
    if FULL:
        print("\n".join(rows), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Query plans (Phase 16)")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--base-url", default="http://127.0.0.1:8001/api/v1")
    parser.add_argument("--full", action="store_true", help="print whole plans")
    args = parser.parse_args()
    global FULL
    FULL = args.full
    corpus = load_corpus(args.folder)
    with uploaded_corpus(args.folder, list(corpus), args.base_url) as token:
        me = call(args.base_url, "GET", "/auth/me", token())[1]
        asyncio.run(plans(uuid.UUID(me["id"]), Settings()), loop_factory=asyncio.SelectorEventLoop)
    sys.stdout.flush()


if __name__ == "__main__":
    main()
