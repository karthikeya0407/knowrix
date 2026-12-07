# API Documentation

_Version 0.1.0, end of Backend Phase 2. Phase 2 added no endpoints; it connected the
readiness check to PostgreSQL and added the 409 and 503 database errors._

- **Base path:** `/api/v1`
- **Interactive docs (non-production only):** `http://127.0.0.1:8001/docs` on this machine
  (Uvicorn's default port is 8000, which another local project uses; KNOWN_ISSUES KI-012)
- **OpenAPI schema (non-production only):** `http://127.0.0.1:8001/api/v1/openapi.json`
- **Format:** JSON (UTF-8)
- **Authentication:** none yet (Phase 3)

## Common response headers

| Header | Meaning |
|---|---|
| `X-Request-ID` | ID of this request. Quote it when reporting a problem. A client may send its own (1–64 characters from `A-Z a-z 0-9 . _ -`); anything else is replaced by a generated 32-character hex ID. Not yet present on 500 responses (KNOWN_ISSUES KI-007). |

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
  "environment": "development"
}
```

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
| 401 | `authentication_failed` | Missing or invalid credentials (from Phase 3) |
| 403 | `permission_denied` | Authenticated but not allowed (from Phase 3) |
| 404 | `not_found` | Unknown URL, or a resource that does not exist |
| 405 | `method_not_allowed` | Wrong HTTP method for the URL |
| 409 | `conflict` | The request conflicts with stored data, e.g. a duplicate email or deleting something still in use |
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

| Group | Endpoints | Phase |
|---|---|---|
| Auth | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me` | 3 |
| Documents | `POST /documents/upload`, `GET /documents`, `GET /documents/{document_id}`, `DELETE /documents/{document_id}`, `GET /documents/{document_id}/status` | 4–5 |
| Search | `POST /search`, `POST /search/hybrid`, `POST /search/retrieve` | 8–11 |
| Chat | `POST /chat`, `GET /chat/conversations`, `GET /chat/conversations/{conversation_id}`, `GET /chat/conversations/{conversation_id}/messages` | 12–13 |
| Evaluation | `POST /evaluation/run`, `GET /evaluation/runs`, `GET /evaluation/runs/{run_id}` | 14 |

## Versioning policy

All endpoints live under `/api/v1`. A breaking change (removing or renaming a field, changing
a type or status code) goes into a new version (`/api/v2`) with a documented migration, while
v1 keeps working (master instruction, rule 10). Adding optional fields is not breaking.
