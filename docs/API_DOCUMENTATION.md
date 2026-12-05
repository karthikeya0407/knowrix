# API Documentation

_Version 0.1.0, end of Backend Phase 1._

- **Base path:** `/api/v1`
- **Interactive docs (non-production only):** `http://127.0.0.1:8000/docs`
- **OpenAPI schema (non-production only):** `http://127.0.0.1:8000/api/v1/openapi.json`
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

In Phase 1 no checks are registered, so the live server answers
`{"status": "ready", "checks": {}}`. The database check arrives in Phase 2.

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
| 409 | `conflict` | The request conflicts with current state (from Phase 2) |
| 422 | `validation_error` | Request data failed validation |
| 500 | `internal_error` | Unexpected server error; message is always generic |
| 503 | `service_unavailable` | A required dependency is unavailable |
| other | `http_error` | Any other HTTP error raised by the framework |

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
