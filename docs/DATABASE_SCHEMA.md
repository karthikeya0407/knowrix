# Database Schema

_Status: **planned**. No database exists yet. The schema is designed, migrated and tested in
Backend Phase 2. Every change after that goes through an Alembic migration (master
instruction, rule 4)._

## Phase 1: database interface only

Phase 1 defines how any database plugs into the app, not the database itself.

```python
class Database(Protocol):
    async def ping(self) -> None: ...   # raise if unreachable
    async def close(self) -> None: ...  # release connections at shutdown

def attach_database(app, database) -> None:
    # stores app.state.database and registers the "database" readiness check
```

Source: `backend/app/db/interface.py`. Effects already tested:

- `/health/ready` reports `database: ok`, or 503 when `ping()` fails or exceeds 2 seconds.
- Shutdown calls `close()`.

## Planned engine

PostgreSQL with the pgvector extension, running in Docker (TD-009, TD-010). Relational data,
vectors and full-text search live in one database, so permission filters run inside the same
SQL query as retrieval.

## Planned entities (Phase 2)

Columns, keys, indexes and constraints are designed in Phase 2. This table records the scope
from the master instruction.

| Entity | Purpose | Key relationships | Built for phase |
|---|---|---|---|
| `users` | Accounts | has roles; owns documents and conversations | 3 |
| `roles` | `user`, `administrator` | many users | 3 |
| `documents` | One row per uploaded document | owner → users | 4 |
| `document_versions` | Versions identified by content hash | → documents | 4–5 |
| `processing_jobs` | Ingestion and embedding job status | → document_versions | 5, 15 |
| `chunks` | Chunk text, position, page, metadata, full-text vector | → document_versions | 6, 9 |
| `embeddings` | Vector + embedding model name and version | → chunks | 7 |
| `conversations` | A chat session | owner → users | 12 |
| `messages` | Questions and answers in a conversation | → conversations | 12 |
| `citations` | Links an answer to supporting chunks | → messages, chunks | 13 |
| `evaluation_datasets` | Versioned golden datasets | | 14 |
| `evaluation_runs` | Metrics for one pipeline configuration | → evaluation_datasets | 14 |
| `audit_events` | Security-relevant actions (login, delete, role change) | → users | 3, 18 |

## Rules the schema must follow

- Primary key on every table; type (UUID vs integer) decided in Phase 2.
- `created_at` / `updated_at` timestamps, stored in UTC.
- Foreign keys with explicit `ON DELETE` behaviour.
- Ownership columns on user data, checked in every query (never only in the frontend).
- Unique constraints where duplicates would be bugs (e.g. user email, content hash per document).
- Indexes for every foreign key and frequent filter; vector and full-text indexes in Phases 7
  and 9.
- Embeddings tagged with model name and version, because changing the model invalidates
  stored vectors.
