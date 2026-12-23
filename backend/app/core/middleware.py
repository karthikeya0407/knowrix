"""Request middleware: a request ID and an access-log line per request; a request size limit."""

import logging
import re
import time
import uuid

from opentelemetry import trace
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.exceptions import error_response
from app.core.logging_config import request_id_var

logger = logging.getLogger("knowrix.access")

REQUEST_ID_HEADER = "X-Request-ID"
TRACE_ID_HEADER = "X-Trace-ID"

# Reuse a caller's request ID only if it is short and uses safe characters,
# so nobody can inject fake log lines or huge values through the header.
_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


class RequestContextMiddleware:
    """Runs around every HTTP request: assigns a request ID, then logs the result."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Only handle HTTP requests; pass anything else (like startup events) straight through.
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = Headers(scope=scope).get(REQUEST_ID_HEADER)
        if incoming and _VALID_REQUEST_ID.fullmatch(incoming):
            request_id = incoming
        else:
            request_id = uuid.uuid4().hex
        # From here on, every log line in this request carries this ID.
        request_id_var.set(request_id)
        # The request's trace (Phase 17) records the same ID, and the client gets the trace ID.
        span = trace.get_current_span()
        context = span.get_span_context()
        if span.is_recording():
            span.set_attribute("knowrix.request_id", request_id)
        trace_id = format(context.trace_id, "032x") if context.is_valid else None

        status_code = 500  # what the client gets if the app crashes before responding
        start = time.perf_counter()

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = MutableHeaders(scope=message)
                headers.append(REQUEST_ID_HEADER, request_id)
                if trace_id is not None:
                    headers.append(TRACE_ID_HEADER, trace_id)
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            # Log the path only, never the query string: it can contain private data.
            logger.info(
                "%s %s %s",
                scope["method"],
                scope["path"],
                status_code,
                extra={
                    "method": scope["method"],
                    "path": scope["path"],
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )


REQUEST_TOO_LARGE = "The request is too large."


# Sent with every response (Phase 18). The API returns JSON, so it can forbid everything a
# browser could do with a page; the interactive docs (/docs) load their own scripts and styles,
# so they get the headers without the content policy. HSTS needs HTTPS (Phase 20).
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
API_CONTENT_POLICY = "default-src 'none'; frame-ancestors 'none'"
# Production only (Phase 20): browsers that reached the API over HTTPS keep using HTTPS for a
# year. Sent behind the TLS proxy; browsers ignore it on plain HTTP.
HSTS = "max-age=31536000; includeSubDomains"
DOCS_PATHS = ("/docs", "/redoc")


class SecurityHeadersMiddleware:
    """Adds `SECURITY_HEADERS` to every HTTP response, and a strict content policy to all but
    the interactive docs."""

    def __init__(self, app: ASGIApp, hsts: bool = False) -> None:
        self.app = app
        self.headers = {**SECURITY_HEADERS, **({"Strict-Transport-Security": HSTS} if hsts else {})}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        docs = scope["path"].startswith(DOCS_PATHS)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in self.headers.items():
                    headers.setdefault(name, value)
                if not docs:
                    headers.setdefault("Content-Security-Policy", API_CONTENT_POLICY)
            await send(message)

        await self.app(scope, receive, send_with_headers)


class BodySizeLimitMiddleware:
    """Refuses request bodies bigger than a limit with 413, before they are fully received."""

    def __init__(self, app: ASGIApp, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # If the client announces a size over the limit, refuse at once without reading the body.
        declared = Headers(scope=scope).get("content-length", "")
        if declared.isdigit() and int(declared) > self.max_body_bytes:
            response = error_response(413, "payload_too_large", REQUEST_TOO_LARGE)
            await response(scope, receive, send)
            return

        # Otherwise count the bytes as they arrive (the announced size could be missing or false).
        received = 0

        async def receive_with_limit() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_body_bytes:
                    # FastAPI passes Starlette's HTTPException through unchanged, so the normal
                    # error handler turns it into a 413 in the standard error format.
                    raise StarletteHTTPException(status_code=413, detail=REQUEST_TOO_LARGE)
            return message

        await self.app(scope, receive_with_limit, send)
