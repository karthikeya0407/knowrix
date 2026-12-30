# API Documentation

_Version 0.1.0, end of Backend Phase 4. Phase 3 added the five authentication endpoints under
`/api/v1/auth`; Phase 4 added the six document endpoints under `/api/v1/documents`._

- **Base path:** `/api/v1`
- **Interactive docs (non-production only):** `http://127.0.0.1:8001/docs` on this machine
  (Uvicorn's default port is 8000, which another local project uses; KNOWN_ISSUES KI-012)
- **OpenAPI schema (non-production only):** `http://127.0.0.1:8001/api/v1/openapi.json`
- **Format:** JSON (UTF-8)
- **Authentication:** Bearer access token (see [Authentication](#authentication)). Health
  endpoints and `register`, `login`, `refresh`, `logout` need no token; `GET /auth/me` and
  every `/documents` endpoint do.

## Common response headers

| Header | Meaning |
|---|---|
| Security headers | (Phase 18) `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cross-Origin-Opener-Policy: same-origin`, `Permissions-Policy`, and `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` on every response except `/docs`. |
| `X-Trace-ID` | (Phase 17) The OpenTelemetry trace ID of this request: search for it in Jaeger to see every step. |
| `X-Request-ID` | ID of this request. Quote it when reporting a problem. A client may send its own (1–64 characters from `A-Z a-z 0-9 . _ -`); anything else is replaced by a generated 32-character hex ID. Present on 500 responses too since Phase 18. |
| `WWW-Authenticate` | `Bearer` on every 401 response: the client must send an access token. |

## Authentication

1. **Register** once: `POST /api/v1/auth/register`.
2. **Log in**: `POST /api/v1/auth/login` returns an `access_token` and a `refresh_token`.
3. **Call protected endpoints** with the header `Authorization: Bearer <access_token>`.
4. The access token expires after **15 minutes** (`expires_in` = 900 seconds). Before or after
   that, call `POST /api/v1/auth/refresh` with the refresh token to get a **new pair**. Each
   refresh token works **once**; always keep the newest one.
5. **Log out**: `POST /api/v1/auth/logout` with the refresh token.

| Token | Format | Lifetime | Where it is stored on the server |
|---|---|---|---|
| Access token | JWT, HS256; claims `sub` (user ID), `type`, `iat`, `exp` | 15 min (`KNOWRIX_ACCESS_TOKEN_EXPIRE_MINUTES`) | Not stored; checked by signature |
| Refresh token | Random 43-character string | 7 days (`KNOWRIX_REFRESH_TOKEN_EXPIRE_DAYS`) | Only its SHA-256 hash, in `refresh_tokens` |

**Security behaviour clients should expect:**

- If an **old** refresh token is used again (for example, it was copied by someone else), the
  whole session ends: that token **and** the newer ones from the same login stop working, and
  the user must log in again.
- Logout ends the session's refresh tokens. An access token already issued keeps working until
  it expires (at most 15 minutes; KNOWN_ISSUES KI-017).
- A disabled account or a changed role takes effect on the very next request.
- In `/docs`, click **Authorize** and paste the access token to try protected endpoints.

## Auth endpoints

### `POST /api/v1/auth/register`: create an account

Request:

```json
{
  "email": "ada@example.com",
  "password": "at least twelve characters",
  "full_name": "Ada Lovelace"
}
```

| Field | Rules |
|---|---|
| `email` | Valid email address, at most 320 characters; stored in lowercase |
| `password` | 12–128 characters |
| `full_name` | Optional, at most 200 characters |

**201 Created**: the new user (never the password or its hash). New accounts get the role
`user`.

```json
{
  "id": "019b0f3e-7c1a-7d2e-9a4b-5c6d7e8f9a0b",
  "email": "ada@example.com",
  "full_name": "Ada Lovelace",
  "role": "user",
  "is_active": true,
  "created_at": "2026-12-07T11:30:00.123456Z"
}
```

| Status | `code` | When |
|---|---|---|
| 409 | `conflict` | "An account with this email already exists." |
| 422 | `validation_error` | Invalid email, password too short or too long, name too long |

### `POST /api/v1/auth/login`: get tokens

Request: `{"email": "ada@example.com", "password": "…"}`. The email is not case-sensitive.

Optional `"session": "cookie"` (Frontend Phase 1, for browsers): the refresh token is set as an
`HttpOnly`, `SameSite=Strict` cookie named `knowrix_refresh`, scoped to `/api/v1/auth`
(`Secure` in production), and `refresh_token` in the response is `null`, so page scripts never
see it. Default `"body"`: the token is returned as below.

**200 OK**

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9…",
  "refresh_token": "kq3V…43 characters…",
  "token_type": "bearer",
  "expires_in": 900
}
```

| Status | `code` | When |
|---|---|---|
| 401 | `authentication_failed` | "Incorrect email or password." The same answer for an unknown email, a wrong password and a disabled account (TECHNICAL_DECISIONS TD-040) |
| 422 | `validation_error` | Missing or malformed fields |

### `POST /api/v1/auth/refresh`: exchange a refresh token for a new pair

Request: `{"refresh_token": "…"}`, or no body to use the `knowrix_refresh` cookie of a
cookie session (then the new refresh token is set as the cookie and `refresh_token` is `null`).

**200 OK**: the same shape as login. The refresh token sent in is no longer valid.

| Status | `code` | When |
|---|---|---|
| 401 | `authentication_failed` | "Your session is no longer valid. Please log in again." Unknown, expired, already used or logged-out token, or the account is disabled; "Missing refresh token." when there is neither a body token nor a cookie |

### `POST /api/v1/auth/logout`: end the session

Request: `{"refresh_token": "…"}`, or no body to end the cookie session (the cookie is cleared).

**204 No Content**, also for an unknown or already revoked token, so logout never fails for
the client.

### `POST /api/v1/auth/password`: change the password

Header: `Authorization: Bearer <access_token>`. Request:
`{"current_password": "…", "new_password": "…", "session": "cookie"}` (`session` as at login;
the new password needs 12 to 128 characters).

**200 OK**: a new token pair for this device, as at login. Every other session of the account
ends at once: its refresh tokens are revoked and access tokens issued before the change are
refused (KI-108).

| Status | `code` | When |
|---|---|---|
| 422 | `wrong_password` | "The current password is not right." It counts as a wrong password for the account (`login_failures`) |
| 422 | `invalid_request` | The new password is the current one, or too short or long |
| 429 | `rate_limited` | Too many wrong passwords for this account this hour |

### `POST /api/v1/auth/logout-everywhere`: end every session

Header: `Authorization: Bearer <access_token>`. **204 No Content**: every session of the
account ends, on every device, this one included (the cookie is cleared).

### `GET /api/v1/auth/me`: the logged-in user

Header: `Authorization: Bearer <access_token>`.

**200 OK**: the same user shape as register.

| Status | `code` | When |
|---|---|---|
| 401 | `authentication_failed` | "Not authenticated." (no token) or "Invalid or expired token." (bad, expired or wrong-type token; user missing or disabled) |

## Document endpoints

All eleven need `Authorization: Bearer <access_token>`; without it they answer 401.

**Processing (since Phase 5):** every upload and new version is read in the background right
after the response is sent: its text is extracted, cleaned and stored as blocks. The status
goes `uploaded` → `processing` → `ready` or `failed`. Follow it with
`GET /{document_id}/status`, then read the text with `GET /{document_id}/content`
(TECHNICAL_DECISIONS TD-050 to TD-059).

**Chunking (since Phase 6):** in the same background run, the text is split into chunks, the
pieces that search will use. A document becomes `ready` only once its chunks are saved. Read
them with `GET /{document_id}/chunks`, or try other settings with
`POST /{document_id}/chunks/preview` (TECHNICAL_DECISIONS TD-060 to TD-068).

**Embeddings (since Phase 7):** still in the same run, every chunk is turned into a vector by
the embedding model (default `BAAI/bge-small-en-v1.5`, 384 dimensions) and stored. A document
becomes `ready` only once every chunk has its vector. See which model made them with
`GET /{document_id}/embeddings` (TECHNICAL_DECISIONS TD-070 to TD-074).

**Who sees what:** a user sees only their own documents. Another user's document answers
**404**, exactly like a document that does not exist (TECHNICAL_DECISIONS TD-045). Users with
the `administrator` role see and may delete every document.

**Accepted files:**

| Type | Extensions | Content must… | Stored `content_type` |
|---|---|---|---|
| PDF | `.pdf` | start with `%PDF-` | `application/pdf` |
| Word | `.docx` | be a ZIP archive containing `word/document.xml` | `application/vnd.openxmlformats-officedocument.wordprocessingml.document` |
| Text | `.txt` | be UTF-8 without NUL bytes | `text/plain` |
| Markdown | `.md`, `.markdown` | be UTF-8 without NUL bytes | `text/markdown` |
| HTML | `.html`, `.htm` | be UTF-8 without NUL bytes | `text/html` |

Extensions are not case-sensitive. The `Content-Type` the client sends with the file is
ignored. Files may be at most `KNOWRIX_MAX_UPLOAD_BYTES` (default 26,214,400 bytes = 25 MB).
The file name is cleaned (folder parts and control characters removed, at most 255
characters); the file is stored under a generated name.

### `POST /api/v1/documents/upload`: upload a new document

Request: `multipart/form-data` with

| Field | Rules |
|---|---|
| `file` | Required. One file of an accepted type |
| `title` | Optional, 1–255 characters. Default: the file name without its extension |

**201 Created**: the new document with version 1.

```json
{
  "id": "019b0f6a-2c4d-7e8f-9a0b-1c2d3e4f5a6b",
  "owner_id": "019b0f3e-7c1a-7d2e-9a4b-5c6d7e8f9a0b",
  "title": "Annual Report",
  "original_filename": "Annual Report.pdf",
  "content_type": "application/pdf",
  "status": "uploaded",
  "created_at": "2026-12-07T16:43:00.123456Z",
  "updated_at": "2026-12-07T16:43:00.123456Z",
  "versions": [
    {
      "id": "019b0f6a-2c4e-7a1b-8c2d-3e4f5a6b7c8d",
      "version_number": 1,
      "content_hash": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
      "file_size_bytes": 482113,
      "page_count": null,
      "created_at": "2026-12-07T16:43:00.123456Z"
    }
  ]
}
```

`content_hash` is the file's SHA-256, so a client can confirm the upload arrived unchanged.
Where the file is stored is never returned. `status` is `uploaded` in this response because
processing starts after it is sent; `page_count` is filled in once a PDF has been read (it
stays `null` for other formats).

| Status | `code` | When |
|---|---|---|
| 413 | `payload_too_large` | "The file is larger than the limit of … bytes.", or "The request is too large." when the whole request is over the limit + 64 KiB (stopped while it arrives) |
| 415 | `unsupported_file_type` | "Only PDF, DOCX, TXT, Markdown and HTML files can be uploaded." or "The file's content does not match its file type." |
| 422 | `invalid_file` | "The file is empty." |
| 422 | `validation_error` | No `file` field, or `title` too long or empty |

### `POST /api/v1/documents/{document_id}/versions`: add a newer file

Request: `multipart/form-data` with `file`. **201 Created**: the document with all its
versions, oldest first. The new version gets the next number; `original_filename` becomes the
new file's name and `status` returns to `uploaded`. The new version is processed in the
background like an upload; the document's status and content always follow the **newest**
version.

| Status | `code` | When |
|---|---|---|
| 404 | `not_found` | "Document not found." (missing, or someone else's) |
| 409 | `conflict` | "This file is already stored for this document." (same SHA-256) |
| 422 | `invalid_file` | "A new version must be the same type of file as the document." |
| 413, 415, 422 | | Same file checks as upload |

### `GET /api/v1/documents`: list your documents

Query: `limit` 1–100 (default 20), `offset` ≥ 0 (default 0). Newest first. **200 OK**:

```json
{
  "items": [ { "id": "…", "owner_id": "…", "title": "…", "original_filename": "…",
               "content_type": "…", "status": "uploaded",
               "created_at": "…", "updated_at": "…" } ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

`items` have no `versions`; `total` counts all visible documents, for paging. Administrators
get every user's documents.

### `GET /api/v1/documents/{document_id}`: one document

**200 OK**: the same shape as the upload response, with all versions oldest first.
**404** `not_found` if missing or someone else's.

### `GET /api/v1/documents/{document_id}/status`: processing status

**200 OK**:

```json
{
  "id": "…",
  "status": "failed",
  "updated_at": "…",
  "processing_error": "The PDF is password-protected. Upload a copy without a password.",
  "jobs": [
    {
      "id": "…", "job_type": "ingestion", "status": "failed", "attempts": 1,
      "error_code": "encrypted_file", "error_message": "The PDF is password-protected. …",
      "created_at": "…", "started_at": "…", "finished_at": "…", "next_attempt_at": null
    }
  ]
}
```

| `status` | Meaning |
|---|---|
| `uploaded` | Waiting to be processed (or uploaded before Phase 5 and never processed) |
| `processing` | The newest version is being read or embedded |
| `ready` | The text is available at `/content` |
| `failed` | `processing_error` says why, in words the owner can act on |

Since Phase 15 each version is processed by two background jobs, listed in `jobs` (oldest
first): `ingestion` reads and chunks the text, then `embedding` makes the vectors. A job that
failed for a temporary reason is `queued` again with `next_attempt_at` (the document stays
`processing`); it is tried three times in all, waiting 30 s, then 2 minutes. A file that
cannot be read fails at once. Starting processing again makes a new job; earlier ones stay
listed.

`processing_error` is `null` unless the status is `failed`. Possible reasons:

| Reason (job code) | Message |
|---|---|
| `corrupt_file` | "The file is damaged or is not a valid PDF." (or "… Word document."), or "The file is not valid UTF-8 text." |
| `encrypted_file` | "The PDF is password-protected. Upload a copy without a password." |
| `too_large` | "The PDF has N pages; the limit is M.", or the Word document has too many parts or expands to too much data |
| `no_text` | "The document contains no text." |
| `needs_ocr` | "No text was found: the PDF seems to be scanned (pictures of pages). Reading scanned PDFs (OCR) is not available yet." |
| `missing_file` | "The stored file is missing. Upload the document again." |
| `embedding_failed` | "The document's text was read, but it could not be prepared for search. Try again later." (the model could not be loaded, e.g. no network for its first download, or gave unusable vectors) |
| `interrupted` | "Processing stopped because the server restarted. Start it again." (inline backend; with workers: a job whose worker stopped on its last try) |
| `unexpected` | "The document could not be processed because of an unexpected error. Try again later." |

**404** as above.

### `POST /api/v1/documents/{document_id}/process`: process again

No body. Queues the newest version to be read again, for example after a failure, after a
server restart, or for a document uploaded before Phase 5.

**202 Accepted**: the status at that moment (normally `uploaded`; it becomes `ready` or
`failed` moments later). Audited as `document.processing_requested`.

| Status | `code` | When |
|---|---|---|
| 404 | `not_found` | "Document not found." (missing, or someone else's) |
| 409 | `conflict` | "The document is already being processed." |

### `GET /api/v1/documents/{document_id}/content`: the extracted text

Query: `limit` 1–200 (default 50), `offset` ≥ 0 (default 0). The newest version's text as
blocks, in reading order. **200 OK**:

```json
{
  "document_id": "…",
  "version_number": 1,
  "page_count": 3,
  "metadata": {
    "title": "ACME",
    "block_count": 4,
    "char_count": 63,
    "word_count": 15,
    "removed_header_footer_lines": 6
  },
  "blocks": [
    {
      "block_index": 0,
      "kind": "heading",
      "text": "Summary",
      "page_number": 1,
      "section": "Summary",
      "start_char": 0,
      "end_char": 7
    }
  ],
  "total": 4,
  "limit": 50,
  "offset": 0
}
```

- `kind` is `heading`, `paragraph` or `table`. A table's rows are separated by line breaks
  and its cells by ` | `.
- `page_number` is set for PDFs only; `section` is the nearest heading above the block.
- `start_char` / `end_char` point into the version's whole text: all blocks joined with a
  blank line (`"\n\n"`).
- `metadata` can also contain `author`, `created`, `pages_without_text` with
  `needs_ocr: true` (pages that seem to be scanned), and `duplicate_of` (the ID of another of
  your documents with exactly the same text).

| Status | `code` | When |
|---|---|---|
| 404 | `not_found` | Missing, or someone else's |
| 409 | `conflict` | "The document's text is not available: its status is failed." (or `uploaded` / `processing`) |
| 422 | `validation_error` | `limit` or `offset` out of range |

### `GET /api/v1/documents/{document_id}/chunks`: the chunks search will use

Query: `limit` 1–200 (default 50), `offset` ≥ 0 (default 0). The newest version's chunks, in
order. They are made while the document is processed, with the server's chunking settings
(TECHNICAL_DECISIONS TD-066, TD-067). **200 OK**:

```json
{
  "document_id": "…",
  "version_number": 1,
  "chunking": {
    "strategy": "recursive",
    "chunk_size_tokens": 512,
    "chunk_overlap_tokens": 64,
    "metadata_aware": true,
    "token_counter": "approximate-v1"
  },
  "chunks": [
    {
      "chunk_index": 0,
      "content": "Holidays\n\nEveryone gets 25 days of paid holiday each year. …",
      "token_count": 43,
      "page_number": null,
      "start_char": 0,
      "end_char": 176,
      "metadata": {
        "section": "Holidays",
        "pages": [],
        "block_kinds": ["heading", "paragraph"]
      }
    }
  ],
  "total": 2,
  "limit": 50,
  "offset": 0
}
```

- `content` is exactly the version's whole text from `start_char` to `end_char` (the same
  positions as the blocks in `/content`), so a chunk can always be found in the document.
- `token_count` uses the counter named in `chunking.token_counter`. `approximate-v1` was
  measured against the embedding model's tokenizer in Phase 7: the real count is 4.4% lower on
  average, so it errs on the safe side (KNOWN_ISSUES KI-034).
- `page_number` is the page the chunk starts on and `metadata.pages` every page it covers
  (PDFs only). `metadata.section` is the section's heading; `block_kinds` says whether the
  chunk holds headings, paragraphs or tables.
- `chunking` is `null` and `total` is `0` for a version processed before Phase 6: process it
  again with `POST /process` (KNOWN_ISSUES KI-037).
- With the default metadata-aware setting, a chunk never mixes two sections, and a table that
  fits in one chunk is never split.

| Status | `code` | When |
|---|---|---|
| 404 | `not_found` | Missing, or someone else's |
| 409 | `conflict` | "The document's text is not available: its status is processing." (or `uploaded` / `failed`) |
| 422 | `validation_error` | `limit` or `offset` out of range |

### `POST /api/v1/documents/{document_id}/chunks/preview`: try other chunking settings

Query: `limit` 1–100 (default 20), `offset` ≥ 0 (default 0). Chunks the newest version's text
again with the settings in the body and measures the result. **Nothing is saved**: the stored
chunks stay as they are (TD-068). Body (every field optional; a missing one uses the default):

```json
{
  "strategy": "fixed",
  "chunk_size_tokens": 32,
  "chunk_overlap_tokens": 0,
  "metadata_aware": false
}
```

| Field | Values | Default |
|---|---|---|
| `strategy` | `fixed` (exact token windows, cut anywhere), `recursive` (whole paragraphs, else sentences, lines, words), `sentence` (whole sentences), `semantic` (whole sentences, plus a new chunk where the topic seems to change) | `recursive` |
| `chunk_size_tokens` | 32–8192 | 512 |
| `chunk_overlap_tokens` | 0 or more, smaller than `chunk_size_tokens` | 64 |
| `metadata_aware` | `true` / `false` | `true` |

**200 OK**: the same shape as `GET /chunks` (with `chunking` describing the settings you
sent and `total` the number of preview chunks), plus `metrics`. For the small two-section
handbook in the `GET /chunks` example (stored as 2 chunks), the body above gives 3 chunks;
the second one runs from the first section into the second, and the table stays whole
(measured with the Phase 6 code):

```json
{
  "metrics": {
    "chunk_count": 3,
    "tokens_min": 9,
    "tokens_mean": 24.3,
    "tokens_median": 32,
    "tokens_p95": 32,
    "tokens_max": 32,
    "over_limit": 0,
    "small_share": 0.0,
    "sentence_end_share": 0.6667,
    "tables_split": 0,
    "section_crossings": 1,
    "overlap_ratio": 0.0,
    "coverage": 1.0
  }
}
```

| Metric | Meaning |
|---|---|
| `tokens_*` | Chunk sizes; `tokens_p95` is the size 95% of chunks do not exceed |
| `over_limit` | Chunks bigger than `chunk_size_tokens` (always 0) |
| `small_share` | Share of chunks under a quarter of the size |
| `sentence_end_share` | Share of chunks that end where a sentence, table row or block ends |
| `tables_split` | Tables small enough for one chunk that were still cut |
| `section_crossings` | Chunks with text from more than one section |
| `overlap_ratio` | Extra tokens caused by overlap: 0.1 = 10% more than the document |
| `coverage` | Share of the document's visible characters in some chunk (always 1.0) |

These describe the chunks, not search quality (that is measured from Phase 8). The preview
runs on the server's CPU (KNOWN_ISSUES KI-036).

| Status | `code` | When |
|---|---|---|
| 404 | `not_found` | Missing, or someone else's |
| 409 | `conflict` | The document is not `ready` |
| 422 | `validation_error` | Unknown strategy, size out of range, overlap not smaller than the size, or `limit` / `offset` out of range |

### `GET /api/v1/documents/{document_id}/embeddings`: which model embedded the chunks

No query parameters. The newest version must be `ready`. **200 OK**:

```json
{
  "document_id": "…",
  "version_number": 1,
  "current_model": {
    "model": "BAAI/bge-small-en-v1.5",
    "version": "aa8f8b060edb00e03bfdd08813a2949946c8ba55",
    "dimensions": 384
  },
  "chunk_count": 7,
  "embedded_count": 7,
  "complete": true,
  "embedding": {
    "model": "BAAI/bge-small-en-v1.5",
    "version": "aa8f8b060edb00e03bfdd08813a2949946c8ba55",
    "dimensions": 384,
    "chunks": 7,
    "truncated": 0
  },
  "models": [
    {
      "name": "BAAI/bge-small-en-v1.5",
      "version": "aa8f8b060edb00e03bfdd08813a2949946c8ba55",
      "dimensions": 384,
      "count": 7
    }
  ]
}
```

(Values from the Phase 7 live check: `docs/ARCHITECTURE.md` uploaded as Markdown.)

- `current_model` is the model the server embeds with now. `version` is the exact revision
  of the downloaded model files, so an updated model counts as a new version (TD-074).
- `embedded_count` counts chunks with a vector from the current model; search uses only
  those. `complete` is `false` after the model was changed, until the document is processed
  again or the backfill has run (`uv run python -m app.embeddings.backfill`).
- `embedding` is what the last processing run (or backfill) recorded: `truncated` counts
  chunks longer than the model's input limit (512 tokens for the default), of which the
  model only saw the beginning; `backfilled: true` appears when the backfill made them.
  `null` for versions processed before Phase 7.
- `models` lists every model version with vectors for this version (several only between a
  model change and pruning).
- Asking for it the first time after a server start may take a few seconds: the model is
  loaded (and, the very first time, downloaded) on first use.

| Status | `code` | When |
|---|---|---|
| 404 | `not_found` | Missing, or someone else's |
| 409 | `conflict` | "The document's text is not available: its status is processing." (or `uploaded` / `failed`) |

### `DELETE /api/v1/documents/{document_id}`: delete a document

**204 No Content**. Deletes the document, all its versions, their files, extracted text
blocks, chunks, embeddings and processing jobs. **404** as
above. It cannot be undone. A delete while the document is being processed is safe: the
background run finds the document gone and saves nothing.

An invalid ID (not a UUID) in any of these URLs answers 422 `validation_error`.

## Search endpoints

### `POST /api/v1/search`: semantic or keyword search over your documents

Needs `Authorization: Bearer <access_token>`. Two retrievers, chosen with `retriever`:

- **`dense`** (default, Phase 8, TD-075): the chunks closest in **meaning**. The question is
  embedded with the same model as the chunks, and the nearest chunk vectors are found through
  the model's HNSW index. Best for questions written in your own words.
- **`sparse`** (Phase 9, TD-079): the chunks containing the question's **words**, ranked by
  BM25 (rarer words count more). Words are stemmed ("embeddings" finds "embedding"), very
  common words are ignored, and names and codes also match whole (`TD-075`,
  `KNOWRIX_MAX_UPLOAD_BYTES`). Words in double quotes must appear as that exact phrase:
  `"business class" approval`. Best for exact names, codes, IDs and rare terms.

Which one wins depends on the question (EXPERIMENT_LOG EXP-A-2); hybrid search, combining
both, follows in Phase 10. Either way only the newest version of **ready** documents is
searched, and only your own documents (every user's for administrators, the same rule as
the document endpoints).

**Request** (a full request; only `query` is required):

```json
{
  "query": "Who has to approve a business class ticket?",
  "top_k": 2,
  "min_score": 0.3,
  "filters": {
    "document_ids": ["01a2940f-a415-7a11-b833-f3f5e8628319"],
    "content_types": ["text/markdown", "application/pdf"]
  }
}
```

| Field | Rules | Default |
|---|---|---|
| `query` | 1–1000 characters after trimming spaces; not only spaces | required |
| `retriever` | `dense` or `sparse` | `dense` |
| `top_k` | 1–50 | `KNOWRIX_SEARCH_DEFAULT_TOP_K` (10) |
| `min_score` | **dense only** (422 with `sparse`, TD-080); 0–1; results scoring lower are left out, so fewer than `top_k` may come back | none |
| `filters.document_ids` | 1–100 document IDs; documents you may not see are simply never found | all your documents |
| `filters.content_types` | 1–5 of the five accepted types (see "Accepted files") | all types |

Unknown fields are refused (422), so a misspelt filter never silently searches everything.

**200 OK** (a real response from the live check on 2026-12-20: a two-section
`travel-policy.md`, the real model, `top_k` 2):

```json
{
  "retriever": "dense",
  "model": {
    "model": "BAAI/bge-small-en-v1.5",
    "version": "aa8f8b060edb00e03bfdd08813a2949946c8ba55",
    "dimensions": 384
  },
  "top_k": 2,
  "results": [
    {
      "rank": 1,
      "score": 0.713948,
      "chunk_id": "01a2940f-a493-7700-8f8f-6119218df114",
      "document_id": "01a2940f-a415-7a11-b833-f3f5e8628319",
      "document_title": "travel-policy",
      "filename": "travel-policy.md",
      "content_type": "text/markdown",
      "version_number": 1,
      "chunk_index": 0,
      "content": "Travel policy\n\nEmployees book flights through the travel desk at least ten days before the trip.\nEconomy class is the rule; business class needs approval from a director.",
      "token_count": 38,
      "page_number": null,
      "start_char": 0,
      "end_char": 170,
      "metadata": {"pages": [], "section": "Travel policy", "block_kinds": ["heading", "paragraph"]}
    },
    {
      "rank": 2,
      "score": 0.467489,
      "chunk_id": "01a2940f-a495-7cba-89fb-4710a3cbab5b",
      "document_id": "01a2940f-a415-7a11-b833-f3f5e8628319",
      "document_title": "travel-policy",
      "filename": "travel-policy.md",
      "content_type": "text/markdown",
      "version_number": 1,
      "chunk_index": 1,
      "content": "Expenses\n\nReceipts are uploaded within thirty days of returning. Meals are paid up to forty euros per day.",
      "token_count": 24,
      "page_number": null,
      "start_char": 172,
      "end_char": 278,
      "metadata": {"pages": [], "section": "Expenses", "block_kinds": ["heading", "paragraph"]}
    }
  ],
  "timings_ms": {"embedding": 18.03, "search": 10.77, "total": 28.8}
}
```

- `score` (dense) is the cosine similarity between the question and the chunk, from 0 to 1
  (higher is closer; negative similarity, which does not occur in practice, becomes 0). It
  ranks results for one question; it is **not** a probability, and the same number does not
  mean the same quality for different questions or models.
- `start_char` / `end_char` locate the chunk in the version's text (`GET /content`), and
  `page_number` / `metadata.pages` give PDF pages, so answers can cite their source.
- `timings_ms`: embedding the question, the database search, and both together.
- An empty `results` list means nothing was found (no ready documents, or every result was
  below `min_score`, or the filters matched nothing).
- The question text is never logged; the server logs only counts and timings.

**200 OK with `"retriever": "sparse"`** (a real response from the Phase 9 live check:
`{"query": "TRV-204", "retriever": "sparse", "top_k": 2}` against a travel policy that
mentions form TRV-204; one chunk contains the code):

```json
{
  "retriever": "sparse",
  "model": null,
  "ranking": {"method": "bm25", "k1": 1.2, "b": 0.75},
  "top_k": 2,
  "results": [
    {
      "rank": 1,
      "score": 1.765118,
      "chunk_id": "01a29432-4ab5-76dc-90a6-d134c84bd91a",
      "document_id": "01a29432-4a42-79bc-8a9f-c1d9ef3c5158",
      "document_title": "travel-policy",
      "filename": "travel-policy.md",
      "content_type": "text/markdown",
      "version_number": 1,
      "chunk_index": 0,
      "content": "Travel policy\n\nForm TRV-204 is used for every booking; set TRAVEL_DESK_EMAIL in the booking tool.\n\nEmployees book flights through the travel desk at least ten days before the trip.\nEconomy class is the rule; business class needs approval from a director.",
      "token_count": 61,
      "page_number": null,
      "start_char": 0,
      "end_char": 254,
      "metadata": {"pages": [], "section": "Travel policy", "block_kinds": ["heading", "paragraph"]}
    }
  ],
  "timings_ms": {"analysis": 2.57, "search": 13.91, "total": 16.48}
}
```

- `score` (sparse) is a BM25 score: 0 or more, **no upper limit**, higher is better. It
  depends on the question's words and on your documents (how rare each word is among them,
  never among other users' documents), so compare it only within one result list.
- `model` is `null` for sparse search; `ranking` names the method and its parameters
  (`KNOWRIX_SEARCH_BM25_K1`, `KNOWRIX_SEARCH_BM25_B`). For dense search it is the other way
  round (`ranking` is `null`).
- `timings_ms` for sparse search: turning the question into searchable words (`analysis`),
  the database search, and both together.
- A question made only of very common words ("what is the") finds nothing with sparse
  search. Characters such as `& | ! : ( )` are treated as text, never as query operators.

| Status | `code` | When |
|---|---|---|
| 401 | `authentication_failed` | No or invalid access token |
| 422 | `validation_error` | A rule above broken, an unknown field or retriever, or `min_score` with `sparse` |
| 503 | `service_unavailable` | "Search is not available right now. Try again later." (dense search: the embedding model could not be loaded, e.g. no network for its first download) |

### `POST /api/v1/search/hybrid`: semantic and keyword search together

Needs `Authorization: Bearer <access_token>`. Runs dense and sparse search **at the same
time** and fuses their results into one list (TECHNICAL_DECISIONS TD-081): by default with
Reciprocal Rank Fusion (each chunk scores Σ weight / (k + rank) over the retrievers that
found it), so a chunk both retrievers rank high comes first, and a chunk only one of them
finds can still make the list. It found more evidence in the top 10 than either retriever
alone on both question sets (EXPERIMENT_LOG EXP-B-1). Same visibility rule as `POST
/search`: the newest version of your ready documents (every user's for administrators).

**Request** (only `query` is required):

```json
{
  "query": "Who approves business class? See form TRV-204",
  "top_k": 2,
  "filters": {"content_types": ["text/markdown"]},
  "fusion": {"method": "rrf", "rrf_k": 60, "candidates": 20, "dense_weight": 1.0, "sparse_weight": 1.0}
}
```

| Field | Rules | Default |
|---|---|---|
| `query`, `top_k`, `filters` | as in `POST /search` | |
| `fusion.method` | `rrf` (by rank) or `weighted` (each list's scores normalised to 0–1, then a weighted sum) | `KNOWRIX_SEARCH_HYBRID_METHOD` (`rrf`) |
| `fusion.rrf_k` | 0–1000; RRF only. Larger = first places count less | `KNOWRIX_SEARCH_RRF_K` (60) |
| `fusion.candidates` | 1–50 chunks each retriever contributes (at least `top_k` are always used) | `KNOWRIX_SEARCH_HYBRID_CANDIDATES` (20) |
| `fusion.dense_weight`, `fusion.sparse_weight` | 0–10, not both 0. A retriever with weight 0 is not run | `KNOWRIX_SEARCH_HYBRID_DENSE_WEIGHT` / `_SPARSE_WEIGHT` (1.0) |

`retriever` and `min_score` are not accepted here (422): fused scores have no fixed scale.

**200 OK** (a real response from the Phase 10 live check; a travel policy whose first chunk
answers both halves of the question):

```json
{
  "retriever": "hybrid",
  "model": {"model": "BAAI/bge-small-en-v1.5", "version": "aa8f8b060edb00e03bfdd08813a2949946c8ba55", "dimensions": 384},
  "ranking": {"method": "bm25", "k1": 1.2, "b": 0.75},
  "fusion": {"method": "rrf", "candidates": 20, "k": 60, "weights": {"dense": 1.0, "sparse": 1.0}},
  "top_k": 2,
  "results": [
    {
      "rank": 1,
      "score": 0.03278689,
      "chunk_id": "01a29443-5f46-7e77-90d0-e7e25bd9e8fe",
      "document_id": "01a29443-5ed9-7942-b6a2-88b3b7557409",
      "document_title": "travel-policy",
      "filename": "travel-policy.md",
      "content_type": "text/markdown",
      "version_number": 1,
      "chunk_index": 0,
      "content": "Travel policy\n\nForm TRV-204 is used for every booking; set TRAVEL_DESK_EMAIL in the booking tool.\n\nEmployees book flights through the travel desk at least ten days before the trip.\nEconomy class is the rule; business class needs approval from a director.",
      "token_count": 61,
      "page_number": null,
      "start_char": 0,
      "end_char": 254,
      "metadata": {"pages": [], "section": "Travel policy", "block_kinds": ["heading", "paragraph"]},
      "sources": {
        "dense": {"rank": 1, "score": 0.730542},
        "sparse": {"rank": 1, "score": 4.379359}
      }
    }
  ],
  "timings_ms": {"dense": 38.08, "sparse": 35.37, "retrieval": 39.78, "fusion": 0.13, "total": 39.91}
}
```

- `score` is the fused score: with RRF, Σ weight / (k + rank) (here 1/61 + 1/61 = 0.0328);
  with `weighted`, from 0 to the sum of the weights. Compare it only within one list.
- `sources` says where each retriever placed the chunk, with that retriever's own score
  (cosine 0–1 for dense, BM25 for sparse). A retriever missing from `sources` did not find
  it among its candidates.
- `model`, `ranking` and `fusion` describe how the list was made, for reproducing it.
- `timings_ms`: each retriever's own time (they run at the same time), the retrieval step
  (the slower of the two plus scheduling), fusion, and the total.
- A question made only of very common words still gets dense results.

| Status | `code` | When |
|---|---|---|
| 401 | `authentication_failed` | No or invalid access token |
| 422 | `validation_error` | A rule above broken, an unknown field, or both weights 0 |
| 503 | `service_unavailable` | "Search is not available right now. Try again later." (the embedding model could not be loaded). Hybrid search never quietly falls back to keyword search |

### `POST /api/v1/search/retrieve`: hybrid search, then reranking

Needs `Authorization: Bearer <access_token>`. The retrieval step answers will use (Phase
12): hybrid search (as `POST /search/hybrid`) finds candidates, then a **cross-encoder**
reads the question together with each candidate's text and scores how well it answers
(TECHNICAL_DECISIONS TD-082). The candidates are reordered by that score and the best
`top_k` returned. Reranking put the right passage first more often than hybrid search alone
(EXPERIMENT_LOG EXP-C-1). The reranking model runs locally (downloaded once from Hugging
Face, then offline). Same visibility rule as the other search endpoints.

**Request** (only `query` is required):

```json
{
  "query": "Who approves business class? See form TRV-204",
  "top_k": 3,
  "filters": {"content_types": ["text/markdown"]},
  "fusion": {"candidates": 20},
  "rerank": {"enabled": true, "candidates": 10}
}
```

| Field | Rules | Default |
|---|---|---|
| `query`, `top_k`, `filters`, `fusion` | as in `POST /search/hybrid` | |
| `rerank.enabled` | `true` / `false`; `false` returns the hybrid order unchanged | `KNOWRIX_RERANK_ENABLED` (`true`) |
| `rerank.candidates` | 1–50 fused candidates the reranker reads (at least `top_k` are always fetched). Each costs one model run (about 20–40 ms on the development laptop) | `KNOWRIX_RERANK_CANDIDATES` |

The model cannot be chosen per request (an unknown field gives 422): it is a server setting
(`KNOWRIX_RERANK_MODEL`).

**200 OK** (a real response from the Phase 11 live check: `{"query": "Who has to approve a
business class ticket?", "top_k": 2}` against a two-chunk travel policy, so only 2
candidates existed):

```json
{
  "retriever": "hybrid",
  "model": {"model": "BAAI/bge-small-en-v1.5", "version": "aa8f8b060edb00e03bfdd08813a2949946c8ba55", "dimensions": 384},
  "ranking": {"method": "bm25", "k1": 1.2, "b": 0.75},
  "fusion": {"method": "rrf", "candidates": 20, "k": 60, "weights": {"dense": 1.0, "sparse": 1.0}},
  "reranking": {"model": "knowrix/ms-marco-MiniLM-L-6-v2-int8", "candidates": 2},
  "top_k": 2,
  "results": [
    {
      "rank": 1,
      "score": 3.05854,
      "chunk_id": "01a29781-2119-79d2-bc1f-35ab5a9c6108",
      "document_id": "01a29781-20b2-782d-b68d-521eddb9daa0",
      "document_title": "travel-policy",
      "filename": "travel-policy.md",
      "content_type": "text/markdown",
      "version_number": 1,
      "chunk_index": 0,
      "content": "Travel policy\n\nForm TRV-204 is used for every booking; set TRAVEL_DESK_EMAIL in the booking tool.\n\nEmployees book flights through the travel desk at least ten days before the trip.\nEconomy class is the rule; business class needs approval from a director.",
      "token_count": 61,
      "page_number": null,
      "start_char": 0,
      "end_char": 254,
      "metadata": {"pages": [], "section": "Travel policy", "block_kinds": ["heading", "paragraph"]},
      "sources": {
        "dense": {"rank": 1, "score": 0.694184},
        "sparse": {"rank": 1, "score": 2.025868},
        "hybrid": {"rank": 1, "score": 0.03278689}
      }
    },
    {
      "rank": 2,
      "score": -11.418886,
      "chunk_index": 1,
      "content": "Expenses\n\nReceipts are uploaded within thirty days of returning. Meals are paid up to forty euros per day.",
      "sources": {"dense": {"rank": 2, "score": 0.467489}, "hybrid": {"rank": 2, "score": 0.01612903}},
      "…": "other fields as above"
    }
  ],
  "timings_ms": {"hybrid_dense": 27.99, "hybrid_sparse": 18.3, "hybrid_retrieval": 30.88, "hybrid_fusion": 0.12, "hybrid_total": 31.0, "rerank": 13.89, "total": 44.92}
}
```

The fields are the same as in hybrid search, plus:

- `reranking`: `{"model": "<name>", "candidates": <how many were read>}`, or `null` when
  reranking was switched off.
- `score`: the reranker's relevance score. Its scale belongs to the model (the ms-marco
  models give unbounded values, negative for poor matches); compare it only within one list.
- `sources`: where dense and sparse search placed the chunk, and `hybrid`: its place and
  score in the fused list before reranking.
- `timings_ms`: the hybrid steps (`hybrid_dense`, `hybrid_sparse`, `hybrid_retrieval`,
  `hybrid_fusion`, `hybrid_total`), `rerank` and `total`.

| Status | `code` | When |
|---|---|---|
| 401 | `authentication_failed` | No or invalid access token |
| 422 | `validation_error` | A rule above broken or an unknown field |
| 503 | `service_unavailable` | "Search is not available right now. Try again later." (the embedding or reranking model could not be loaded or run). Never an unreranked list presented as reranked; send `"rerank": {"enabled": false}` to search without the reranker |

## Chat endpoints

Answers to questions about your documents, with citations (Phase 12, TECHNICAL_DECISIONS
TD-083). Every endpoint needs `Authorization: Bearer <access_token>`. Conversations are
private: only their owner can read or continue them (administrators too).

### `POST /api/v1/chat`: ask a question

The question goes through the retrieval step (`POST /search/retrieve`: hybrid search and
reranking over the newest version of your ready documents); the best chunks within a token
budget are given to Claude, one document per chunk, with citations enabled. Claude answers
only from them and cites the sentences it uses; Knowrix checks every citation again and marks
any statement without one as unsupported. When the evidence is too weak, the answer says so
instead, and why (`abstention`, Phase 13, TD-084). Answers use only your own documents, also
for administrators (KI-109).

**Request:**

```json
{
  "question": "Who has to approve a business class ticket?",
  "conversation_id": null,
  "filters": {"content_types": ["text/markdown"]},
  "stream": false
}
```

| Field | Rules | Default |
|---|---|---|
| `question` | 1–2000 characters after trimming spaces | required |
| `conversation_id` | one of your conversations, to ask a follow-up (the last 3 exchanges are sent along) | a new conversation, titled with the question |
| `filters` | as in `POST /search` | all your documents |
| `stream` | `true`: Server-Sent Events (below) | `false` |

Unknown fields are refused (422): the model, temperature or prompt cannot be chosen per request.

**200 OK** (a real response from the Phase 12 live check, **made with the stand-in model**
`fake-llm-v1`, which cites the first sentence of the best chunk; Claude writes real answers
the same way once a key is set, KNOWN_ISSUES KI-057). The Phase 13 fields are described below
it:

```json
{
  "conversation_id": "…",
  "question_message_id": "…",
  "message_id": "…",
  "status": "answered",
  "answer": "According to your documents, Travel policy\n\nForm TRV-204 is used for every booking; set TRAVEL_DESK_EMAIL in the booking tool.",
  "segments": [
    {"text": "According to your documents, ", "start": 0, "end": 29, "citations": [], "supported": false},
    {"text": "Travel policy\n\nForm TRV-204 is used for every booking; set TRAVEL_DESK_EMAIL in the booking tool.", "start": 29, "end": 126, "citations": [1], "supported": true}
  ],
  "citations": [
    {
      "rank": 1,
      "chunk_id": "01a297a3-35a3-7aa2-8d4a-c1c14e969ce3",
      "document_id": "01a297a3-18bb-7fa3-adef-e2e6bf99777e",
      "document_title": "travel-policy",
      "filename": "travel-policy.md",
      "version_number": 1,
      "page_number": null,
      "section": "Travel policy",
      "quote": "Travel policy\n\nForm TRV-204 is used for every booking; set TRAVEL_DESK_EMAIL in the booking tool.",
      "start_char": 0,
      "end_char": 97,
      "answer_start": 29,
      "answer_end": 126
    }
  ],
  "sources": [
    {"number": 1, "chunk_id": "01a297a3-35a3-7aa2-8d4a-c1c14e969ce3", "document_id": "…", "document_title": "travel-policy", "filename": "travel-policy.md", "version_number": 1, "page_number": null, "section": "Travel policy", "retrieval_rank": 1, "retrieval_score": 4.1, "cited": true},
    {"number": 2, "…": "…", "cited": false}
  ],
  "uncertainty": {"supported_share": 0.776, "unsupported_segments": [], "citations_rejected": 0, "truncated": false, "fallback_used": false, "notes": []},
  "model": "fake-llm-v1",
  "stop_reason": "end_turn",
  "usage": {"input_tokens": 289, "output_tokens": 25, "cache_read_tokens": 0, "cache_write_tokens": 0},
  "cost_usd": null,
  "prompt_version": "answer-v2",
  "timings_ms": {"retrieval": 223.57, "generation": 0.25, "total": 223.82}
}
```

**Added in Phase 13** (values from the live check with two holiday policies):

```json
{
  "evidence": {
    "level": "sufficient", "top_score": 9.0147,
    "scorer": "knowrix/ms-marco-MiniLM-L-6-v2-int8",
    "thresholds": {"abstain_below": -4.0, "weak_below": -1.0},
    "term_coverage": 1.0, "missing_terms": [], "unknown_terms": []
  },
  "abstention": null,
  "conflicts": [
    {
      "kind": "different_values",
      "first": {"source": 1, "document_id": "…", "document_title": "policy-old", "sentence": "Every employee gets 25 days of paid holiday each year.", "uploaded_at": "…"},
      "second": {"source": 2, "document_id": "…", "document_title": "policy-new", "sentence": "Every employee gets 30 days of paid holiday each year.", "uploaded_at": "…"},
      "newer_source": 2
    }
  ]
}
```

- `evidence.level`, measured before the model is asked: `none`, `insufficient` (the model is not
  asked), `weak` (answered with a note, unless `unknown_terms` is not empty), `sufficient`, or
  `unmeasured` (no cut-offs for the reranker in use).
- `abstention`: `null`, or `{"reason", "detail"}`. Without asking the model (`stop_reason`
  `not_asked`, cost 0): `no_results`, `low_relevance`, `unknown_terms` (a word of the question
  is in none of your documents). Afterwards: `model_not_found`, `no_valid_citations` (a draft
  was written but none of its citations could be verified; the draft is not returned),
  `refused`.
- `conflicts`: pairs of sources that **may** disagree (`different_values` or `negation`), found
  by comparing sentences; not proof (KNOWN_ISSUES KI-063). `newer_source` is the more recently
  uploaded one, or `null`.
- `sources[]` also have `uploaded_at` and `stale` (older than `KNOWRIX_CHAT_STALE_AFTER_DAYS`);
  `citations[]` also have `passage` (the sentence around the quote) and `source_status`
  (`current`, `superseded` by a newer version, or `deleted`; it can change when messages are
  read later). `uncertainty` also has `evidence_level`, `conflicts`, `stale_sources`, and notes
  in plain words.
- `status`: `answered` (every claim cited), `partially_supported` (at least one claim without a
  citation: listed in `uncertainty.unsupported_segments`), `not_found` (no answer: see
  `abstention`), `refused` (the model declined; `answer` is empty), and `unverified` (no valid
  citation; only with `KNOWRIX_CHAT_WITHHOLD_UNCITED=false`).
- `segments` split the answer as the model wrote it; `supported: false` text is not backed by a
  citation and must not be shown as verified. A short connecting phrase ("According to your
  documents,") is not counted as a claim.
- `citations[].quote` is exactly the text at `start_char`–`end_char` of the cited document
  version (`GET /documents/{id}/content`); `answer_start`–`answer_end` is the part of the answer
  it supports. Citations are checked again before they are returned
  (`uncertainty.citations_rejected` counts dropped ones).
- `sources` are all chunks the model was given, `cited` or not.
- `usage` and `cost_usd` (US dollars, from `KNOWRIX_LLM_PRICES`; `null` for a model without a
  price, `0` when the model was not called). `model` is the model that answered (a fallback
  model after a safety decline: see `uncertainty.notes`).
- Questions and answers are never written to the logs.

**Streaming (`"stream": true`)**: `Content-Type: text/event-stream`. Events, in order:

| Event | `data` |
|---|---|
| `sources` | `{"conversation_id": "…", "sources": [...]}` (as above, `cited` still false) |
| `delta` | `{"text": "…"}`: the next piece of the answer, as written |
| `citation` | `{"source": <number in sources>, "quote": "…"}`: a citation for the text just written |
| `done` | the complete checked response, exactly as with `stream: false` |
| `error` | `{"code": "service_unavailable", "message": "Answers are not available right now. Try again later."}`; nothing is saved |

Streamed text is provisional: the answer is checked when it is complete, and `done` may replace
it (`abstention.reason` `no_valid_citations`). Show the `answer` in `done` as the final text.

Errors found before the answer starts (an unknown conversation, search unavailable) are normal
JSON errors also when streaming was asked for.

| Status | `code` | When |
|---|---|---|
| 401 | `authentication_failed` | No or invalid access token |
| 404 | `not_found` | "Conversation not found." (not yours, or does not exist) |
| 422 | `validation_error` | A rule above broken, or an unknown field |
| 503 | `service_unavailable` | "Answers are not available right now. Try again later." (the language model, embedding model or reranker could not be used: no credentials, network, rate limit after retries, provider error, or no answer within the overall deadline, Phase 18; a streamed answer ends with an `error` event instead) |

### `GET /api/v1/chat/conversations`

Your conversations, most recently active first. Query: `limit` 1–100 (20), `offset` (0).
**200**: `{"items": [{"id", "title", "created_at", "updated_at"}], "total", "limit", "offset"}`.

### `GET /api/v1/chat/conversations/{conversation_id}`

**200**: `{"id", "title", "created_at", "updated_at", "message_count"}`. **404** if it is not
yours.

### `GET /api/v1/chat/conversations/{conversation_id}/messages`

The questions and answers in order. Query: `limit` 1–100 (50), `offset`. Each item: `id`,
`role` (`user` / `assistant`), `content`, `created_at`, and for answers `status`, `model`,
`usage`, `cost_usd`, `abstention` and `citations` (as above; a citation keeps its quote and document details
even after the document is deleted, with `chunk_id: null`). **404** if it is not yours.

## Evaluation endpoints

Golden datasets, evaluation runs, their per-question results, and comparisons between runs
(Phase 14, TECHNICAL_DECISIONS TD-085). **Administrators only:** other accounts get 403
`permission_denied`. An administrator is made with the management command on the server
(`uv run python -m app.admin grant <email>`; the API cannot do it). Runs measure the
administrator's **own** documents: upload the corpus with the evaluation account first.

### `POST /api/v1/evaluation/datasets`: store a golden dataset

```json
{
  "name": "knowrix-docs-golden",
  "description": "optional",
  "questions": [
    {
      "id": "q02",
      "question": "What is the biggest file someone can upload?",
      "answerable": true,
      "evidence": [{"file": "docs/API_DOCUMENTATION.md", "quote": "The largest file accepted"}],
      "tags": ["uploads"]
    },
    {"id": "u01", "question": "Which payment provider is used?", "answerable": false, "tags": []}
  ]
}
```

- `evidence`: the passages that answer the question, each an exact quote (spacing and line
  breaks may differ) from the named file. Folders before the file name are ignored. An
  answerable question needs at least one; an unanswerable one has none. Ids must be unique.
- At most 1,000 questions; `question` at most 1,000 characters.

**201 Created:** a new version of this name (`version` 1, 2, 3, …). **200 OK:** exactly these
questions are already stored under this name; that version is returned and nothing changes.
Versions are never modified.

```json
{
  "id": "…", "name": "knowrix-docs-golden", "version": 1, "description": "…",
  "content_hash": "64 hexadecimal characters", "questions": 100, "unanswerable": 30,
  "created_at": "…"
}
```

### `GET /api/v1/evaluation/datasets` and `GET /api/v1/evaluation/datasets/{dataset_id}`

The list (`limit` 1–100, default 20; `offset`), by name and newest version first. One dataset
adds its `items` (the questions as stored). Unknown id: 404.

### `POST /api/v1/evaluation/run`: start an evaluation run

```json
{
  "dataset_id": "…",
  "mode": "answers",
  "label": "context 2000 tokens",
  "settings": {"context_tokens": 2000},
  "judge": false,
  "question_ids": null,
  "max_cost_usd": null
}
```

| Field | Meaning |
|---|---|
| `mode` | `retrieval`: search only, scored by rank metrics; no language model. `answers`: the whole `POST /chat` pipeline |
| `retriever` | retrieval mode: `dense`, `sparse`, `hybrid` or `rerank` (default: hybrid, reranked, as answers use) |
| `settings` | what to change for this run; anything left out is the server's setting: `top_k`, `fusion_method`, `rrf_k`, `hybrid_candidates`, `dense_weight`, `sparse_weight`, `rerank_enabled`, `rerank_candidates`; answers mode also `context_tokens`, `abstention_enabled`, `effort` |
| `judge` | answers mode: also score faithfulness, answer relevance and citation support with the judge model (one more paid call per answered question) |
| `question_ids` | measure only these questions |
| `max_cost_usd` | **required when a paid model answers**: the run stops once it has spent this much (at most `KNOWRIX_EVALUATION_MAX_COST_USD`, default 5) |

**202 Accepted** with the run (as in `GET /runs/{id}`), status `queued`; it runs in the
background. Errors:

| Status | When |
|---|---|
| 404 `not_found` | unknown dataset |
| 409 `conflict` | another run is queued or running (one at a time) |
| 422 `invalid_request` | an evidence quote is not found exactly once in your ready documents (`details` lists up to 20 problems); two of your documents have the same file name; an unknown question id; a paid run without `max_cost_usd`, or above the server's limit |
| 422 `validation_error` | e.g. `judge` or `effort` in retrieval mode, `retriever` in answers mode |

### `GET /api/v1/evaluation/runs` and `GET /api/v1/evaluation/runs/{run_id}`

The list (newest first; `dataset_id` to filter, `limit`, `offset`) and one run:

```json
{
  "id": "…", "dataset_id": "…", "dataset_name": "knowrix-docs-golden", "dataset_version": 1,
  "mode": "retrieval", "label": "…", "status": "succeeded", "simulated": false,
  "questions": 100, "questions_done": 100,
  "metrics": {
    "metrics": {"recall@5": {"mean": 0.78, "questions": 70}, "mrr": {"mean": 0.7, "questions": 70}},
    "questions": {"total": 100, "scored": 100, "failed": 0, "judge_failed": 0},
    "by_tag": {"set:knowrix-docs-keywords": {"questions": 25, "metrics": {"…": "…"}}},
    "abstention": {"answerable": 70, "answerable_withheld": 3, "unanswerable": 30, "unanswerable_withheld": 26},
    "latency_ms": {"p50": 120.5, "p95": 410.2}
  },
  "cost_usd": 0.0, "max_cost_usd": null, "error_message": null,
  "created_at": "…", "started_at": "…", "finished_at": "…"
}
```

`status`: `queued`, `running`, `succeeded` or `failed` (`error_message` says why: the spending
limit, a model that is not configured, a server restart). Every metric gives its mean **over
the questions it applies to** and their number: unanswerable questions have no recall, an
answer that was withheld has no citations. `abstention` appears in answer runs. `simulated`
is true when a stand-in model took part; the numbers then only show that the code works. One
run (`GET /runs/{id}`) adds `config` (every setting, model, prompt and judge version, the
dataset hash and the code commit) and `corpus` (the documents: file, version, text hash,
chunks, chunking, embedding, and a fingerprint of all of them).

### `GET /api/v1/evaluation/runs/{run_id}/results`: each question's result

`limit` 1–100 (default 50), `offset`; in dataset order. Each item: `question_id`, `question`,
`answerable`, `tags`, `metrics` (only those that apply), `abstained` (null in retrieval runs),
`latency_ms`, `cost_usd`, `error_message` (a question that could not be measured has no
metrics), and `details`: retrieval runs list the ranked results (file, chunk, score); answer
runs give the status, abstention reason, evidence level, the answer, a withheld draft, each
citation with whether it quotes the evidence, the context, model, tokens and, with the judge,
its claims and verdicts.

| Metric | Meaning |
|---|---|
| `recall@k`, `precision@k`, `mrr`, `ndcg@k` | retrieval runs, as in EVALUATION_REPORT |
| `context_precision` | are the chunks that hold evidence at the top of what the model read (mean precision@k at their ranks) |
| `context_recall` | share of the evidence passages in the model's context |
| `citation_validity` | share of the model's citations that match their source exactly |
| `citation_correctness` | share of the shown citations that quote marked evidence (a lower bound: unmarked passages that also answer count as wrong) |
| `citation_coverage` | share of the answer's text with a valid citation |
| `abstention_accuracy` | 1 if answerable and answered, or unanswerable and withheld |
| `faithfulness`, `citation_support`, `answer_relevance` | with the judge only (TD-085) |

### `GET /api/v1/evaluation/compare?baseline={run_id}&candidate={run_id}`

Compares two finished runs on the same questions (the same dataset content), question by
question:

```json
{
  "baseline": {"…": "run"}, "candidate": {"…": "run"},
  "metrics": [
    {"metric": "mrr", "questions": 70, "baseline": 0.70, "candidate": 0.74, "difference": 0.04,
     "ci_low": 0.01, "ci_high": 0.07, "better": 14, "worse": 6, "same": 50, "verdict": "improved"}
  ],
  "changed_settings": {"retrieval.retriever": ["hybrid", "rerank"]},
  "warnings": []
}
```

`verdict`: `improved` or `regressed` only when the 95% confidence interval of the difference
(paired bootstrap) excludes 0; otherwise `no_clear_change`; `too_few_questions` under 10.
`warnings` name what makes a comparison doubtful: different documents, different modes, a
stand-in model, questions measured in only one run. 422 if a run has not succeeded or the
questions differ.

## Caching and limits (Phase 16)

**Caching** (TECHNICAL_DECISIONS TD-087). Search responses have `cached: true` when the same
search over unchanged documents was done recently (`timings_ms` then has only `cache` and
`total`). Answers have `answer_cached: true` when exactly the same question with the same
passages was answered within the hour: the answer is replayed and checked again, and costs
nothing (`usage` zero, `cost_usd` 0). Any upload, processing, new version or deletion of your
documents makes earlier cached results unreachable at once. Results are never shared between
users.

**Rate limits** (TD-088), per minute by default (`KNOWRIX_RATE_LIMITS`):

| Group | Endpoints | Limit | Counted per |
|---|---|---|---|
| `auth` | `POST /auth/register`, `/auth/login`, `/auth/refresh` | 10 | client address |
| `upload` | `POST /documents/upload`, `/documents/{id}/versions` | 30 | user |
| `search` | `POST /search`, `/search/hybrid`, `/search/retrieve` | 120 | user |
| `chat` | `POST /chat` | 20 | user |
| `preview` | `POST /documents/{id}/chunks/preview` | 20 | user |
| `evaluation` | `POST /evaluation/run` | 10 | user |

Over a limit: 429 `rate_limited` with `Retry-After` (seconds). If the counter (Redis) cannot be
reached, requests are let through.

**Per-user limits:** the total size of your stored files, every version included, is limited
to `KNOWRIX_STORAGE_QUOTA_BYTES` (1 GB; 422 `quota_exceeded`); once your answers today (UTC)
have cost `KNOWRIX_CHAT_DAILY_SPEND_LIMIT_USD` ($5), new questions get 429 `spending_limit`
until midnight UTC (cached answers and withheld ones cost nothing).

### `GET /metrics`: Prometheus metrics (Phase 17)

At the root, not under `/api/v1`, and not in the OpenAPI schema. Prometheus text format: HTTP
request duration per route and status, step durations, model call duration and tokens, cost,
answers by outcome, cache lookups, rate-limit refusals, jobs, errors by code, dependency health,
waiting jobs and dead letters. No private text. With `KNOWRIX_METRICS_TOKEN` set it needs
`Authorization: Bearer <token>` (401 otherwise); without it the endpoint is open, which is safe
only while the API listens on 127.0.0.1 (KNOWN_ISSUES KI-081). See TECHNICAL_DECISIONS TD-089
for the metric names, and `docker compose --profile observability up -d` for Prometheus,
Grafana and Jaeger.

### `GET /api/v1/system/stats`: cache, rate limits and database pool (administrators)

Counters of this server process since it started:

```json
{
  "cache": {"backend": "redis", "kinds": {"retrieval": {"hits": 70, "misses": 70, "hit_rate": 0.5},
            "query_embedding": {"hits": 0, "misses": 70, "hit_rate": 0.0}, "answer": {"hits": 65, "misses": 70, "hit_rate": 0.481}},
            "errors": 0},
  "rate_limits": {"enabled": true, "rules": {"auth": "10/minute", "…": "…"}, "rejected": {"auth": 3}, "errors": 0},
  "database_pool": {"size": 5, "checked_out": 0, "overflow": 0, "max_overflow": 10}
}
```

## Job endpoints

Background jobs (Phase 15, TECHNICAL_DECISIONS TD-086). **Administrators only** (403
otherwise). Owners follow their own documents' jobs in `GET /documents/{id}/status`.

With the Celery backend (`KNOWRIX_TASK_BACKEND=celery`, the default), jobs run in a separate
worker process. Start it from `backend/`, with Docker running:

```powershell
uv run python -m celery -A app.worker worker --pool threads --concurrency 2 --queues ingestion,embedding,evaluation --loglevel INFO
```

### `GET /api/v1/jobs`: every document job

`status` (`queued`, `running`, `succeeded`, `failed`), `dead_letters` (true: only jobs given up
on after a temporary failure and not yet dealt with), `limit` 1–100 (default 20), `offset`.
Newest first. Each item: `id`, `document_id`, `version_number`, `job_type`, `status`,
`attempts`, `error_code`, `error_message`, `created_at`, `dispatched_at` (last sent to the
queue), `started_at`, `heartbeat_at` (the worker's last sign of life), `finished_at`,
`next_attempt_at`, `dead_lettered_at`.

### `POST /api/v1/jobs/{job_id}/retry`: process a failed job's version again

**202 Accepted** with the new `ingestion` job (its own tries). The failed job is no longer a
dead letter. 404 unknown job; 409 the version is already being processed; 422 the job has not
failed, or a newer version of the document exists.

### `GET /api/v1/jobs/workers`: workers, queues and counts

```json
{
  "backend": "celery",
  "workers": [
    {"name": "worker1@host", "active": 1, "active_tasks": [{"task": "knowrix.embedding", "record_id": "…"}],
     "concurrency": 2, "processed": 14, "queues": ["embedding", "evaluation", "ingestion"], "pid": 3408}
  ],
  "queues": {"ingestion": 0, "embedding": 0, "evaluation": 0, "unacknowledged": 1},
  "jobs": {"ingestion": {"succeeded": 12, "failed": 1}, "embedding": {"succeeded": 11}, "evaluation": {"succeeded": 6}},
  "dead_letters": 0,
  "error": null
}
```

Workers answer within one second or are left out; `error` names what could not be reached
(Redis down: `OperationalError`). `queues` counts messages waiting, and taken but not finished.
The inline backend has no workers or queues.

## Endpoints

### `GET /api/v1/health`: liveness

Is the process running? Never contacts a dependency, so it stays fast even when the database
is down.

**200 OK**

```json
{
  "status": "ok",
  "service": "Knowrix",
  "version": "0.1.0",
  "environment": "development",
  "commit": null
}
```

`commit` (added in Phase 20) is the Git commit the running image was built from
(`KNOWRIX_GIT_COMMIT`, first 12 characters), or `null` when it is not set. It confirms which
release is running after a deployment or a rollback.

### `GET /api/v1/health/ready`: readiness

Can the service do real work? Runs every registered check concurrently, each with a 2-second
timeout.

**200 OK**: all checks passed (or none are registered yet)

```json
{
  "status": "ready",
  "checks": {
    "database": {"status": "ok", "duration_ms": 1.42, "error": null}
  }
}
```

**503 Service Unavailable**: at least one check failed

```json
{
  "status": "not_ready",
  "checks": {
    "database": {"status": "error", "duration_ms": 2001.7, "error": "TimeoutError"}
  }
}
```

`error` holds only the exception's type name. The message is logged on the server, never
returned, because it can contain hostnames or connection details.

Since Phase 15, with the Celery backend, a `queue` check pings Redis (with the database
check: `{"database": …, "queue": …}`). Uploads still succeed while Redis is down: the job
stays queued and a worker sends it again once Redis is back.

Since Phase 2 the `database` check runs `SELECT 1` on PostgreSQL. Observed on this machine:
about 127 ms for the first request (opening the first pooled connection), then 6–8 ms; with
the database stopped, 503 `TimeoutError` after ~2 s (PERFORMANCE_REPORT.md).

## Error format

Every error response has the same shape:

```json
{
  "error": {
    "code": "not_found",
    "message": "Not Found",
    "request_id": "a1f8195226fa487eb3b00d8a39834088",
    "details": []
  }
}
```

| Field | Meaning |
|---|---|
| `code` | Stable, machine-readable error code. Clients should branch on this. |
| `message` | Human-readable summary. May change; do not parse it. |
| `request_id` | Same value as the `X-Request-ID` header. |
| `details` | List of extra information, e.g. validation errors. Often empty. |

### Error codes

| HTTP | `code` | When |
|---|---|---|
| 401 | `authentication_failed` | Missing or invalid credentials; always with `WWW-Authenticate: Bearer` |
| 403 | `permission_denied` | Logged in, but the role is not allowed ("You do not have permission to do this.") |
| 404 | `not_found` | Unknown URL, or a resource that does not exist |
| 405 | `method_not_allowed` | Wrong HTTP method for the URL |
| 409 | `conflict` | The request conflicts with stored data or state, e.g. a duplicate email, deleting something still in use, processing a document that is already being processed, or reading the text of a document that is not `ready` |
| 413 | `payload_too_large` | The uploaded file or the whole request is too large |
| 415 | `unsupported_file_type` | The file is not an accepted type, or its content does not match its extension |
| 422 | `invalid_file` | The file is empty, or a new version is a different type of file |
| 422 | `invalid_request` | Well-formed, but cannot be done as asked; `details` says why (evaluation runs, Phase 14) |
| 422 | `quota_exceeded` | The upload would take your stored files over your quota (Phase 16) |
| 429 | `rate_limited` | Too many requests of one kind; `Retry-After` gives the seconds to wait (Phase 16) |
| 429 | `spending_limit` | Your answers today have cost your daily limit; `Retry-After` runs to midnight UTC (Phase 16) |
| 429 | `answers_in_progress` | You already have as many answers being written as allowed at once (`KNOWRIX_CHAT_MAX_CONCURRENT_PER_USER`, default 2); `Retry-After: 5` (KI-107) |
| 422 | `validation_error` | Request data failed validation |
| 500 | `internal_error` | Unexpected server error; message is always generic |
| 503 | `service_unavailable` | A required dependency is unavailable, e.g. the database is down or every pooled connection is busy |
| other | `http_error` | Any other HTTP error raised by the framework |

### Database errors (409, 503)

Database rule violations return 409 with one of these messages; SQL, values and constraint
names are never returned:

| Database rule | `message` |
|---|---|
| Unique value already exists | "A record with these details already exists." |
| Reference to a missing row | "This record is linked to other records that are missing or still in use." |
| Row still referenced (`RESTRICT`) | "This record is still in use by other records." |
| `CHECK` rule broken | "The data breaks a database rule." |

When the database cannot be reached, the response is 503 with the message "The database is
temporarily unavailable. Please try again shortly." Clients may retry after a short delay.

### Validation errors (422)

`details` lists each problem's location, message and type. The rejected value is never echoed
back, because it might be a password or token.

```json
{
  "error": {
    "code": "validation_error",
    "message": "The request is invalid.",
    "request_id": "…",
    "details": [
      {
        "location": ["query", "limit"],
        "message": "Input should be a valid integer, unable to parse string as an integer",
        "type": "int_parsing"
      }
    ]
  }
}
```

## Planned endpoints

From the master instruction. Each is designed and documented in the phase that builds it.
Phase 16 added `GET /system/stats`. Every endpoint in the master instruction's list is built and documented above: the auth group
(Phase 3), the documents group (Phases 4 to 7), `POST /search` (dense in Phase 8, sparse in
Phase 9), `POST /search/hybrid` (Phase 10), `POST /search/retrieve` (Phase 11), the chat group
(Phase 12) and the evaluation group (Phase 14, which added datasets, results and comparisons to
the three listed endpoints). Phase 15 added the job group for administrators. Later phases may
add monitoring endpoints.

## Versioning policy

All endpoints live under `/api/v1`. A breaking change (removing or renaming a field, changing
a type or status code) goes into a new version (`/api/v2`) with a documented migration, while
v1 keeps working (master instruction, rule 10). Adding optional fields is not breaking.
