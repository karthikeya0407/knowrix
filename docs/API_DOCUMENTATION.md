# API Documentation

_Version 0.1.0, end of Backend Phase 3. Phase 3 added the five authentication endpoints under
`/api/v1/auth`._

- **Base path:** `/api/v1`
- **Interactive docs (non-production only):** `http://127.0.0.1:8001/docs` on this machine
  (Uvicorn's default port is 8000, which another local project uses; KNOWN_ISSUES KI-012)
- **OpenAPI schema (non-production only):** `http://127.0.0.1:8001/api/v1/openapi.json`
- **Format:** JSON (UTF-8)
- **Authentication:** Bearer access token (see [Authentication](#authentication)). Health
  endpoints and `register`, `login`, `refresh`, `logout` need no token; `GET /auth/me` does.

## Common response headers

| Header | Meaning |
|---|---|
| `X-Request-ID` | ID of this request. Quote it when reporting a problem. A client may send its own (1–64 characters from `A-Z a-z 0-9 . _ -`); anything else is replaced by a generated 32-character hex ID. Not yet present on 500 responses (KNOWN_ISSUES KI-007). |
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

Request: `{"refresh_token": "…"}`.

**200 OK**: the same shape as login. The refresh token sent in is no longer valid.

| Status | `code` | When |
|---|---|---|
| 401 | `authentication_failed` | "Your session is no longer valid. Please log in again." Unknown, expired, already used or logged-out token, or the account is disabled |

### `POST /api/v1/auth/logout`: end the session

Request: `{"refresh_token": "…"}`.

**204 No Content**, also for an unknown or already revoked token, so logout never fails for
the client.

### `GET /api/v1/auth/me`: the logged-in user

Header: `Authorization: Bearer <access_token>`.

**200 OK**: the same user shape as register.

| Status | `code` | When |
|---|---|---|
| 401 | `authentication_failed` | "Not authenticated." (no token) or "Invalid or expired token." (bad, expired or wrong-type token; user missing or disabled) |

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
| 401 | `authentication_failed` | Missing or invalid credentials; always with `WWW-Authenticate: Bearer` |
| 403 | `permission_denied` | Logged in, but the role is not allowed ("You do not have permission to do this.") |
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
The auth group (Phase 3) is built and documented above.

| Group | Endpoints | Phase |
|---|---|---|
| Documents | `POST /documents/upload`, `GET /documents`, `GET /documents/{document_id}`, `DELETE /documents/{document_id}`, `GET /documents/{document_id}/status` | 4–5 |
| Search | `POST /search`, `POST /search/hybrid`, `POST /search/retrieve` | 8–11 |
| Chat | `POST /chat`, `GET /chat/conversations`, `GET /chat/conversations/{conversation_id}`, `GET /chat/conversations/{conversation_id}/messages` | 12–13 |
| Evaluation | `POST /evaluation/run`, `GET /evaluation/runs`, `GET /evaluation/runs/{run_id}` | 14 |

## Versioning policy

All endpoints live under `/api/v1`. A breaking change (removing or renaming a field, changing
a type or status code) goes into a new version (`/api/v2`) with a documented migration, while
v1 keeps working (master instruction, rule 10). Adding optional fields is not breaking.
