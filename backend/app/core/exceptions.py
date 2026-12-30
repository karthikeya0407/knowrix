"""Application errors and the handlers that turn them into one consistent JSON error format.

Every error response has this shape:
    {"error": {"code": "...", "message": "...", "request_id": "...", "details": [...]}}
Internal details (stack traces, SQL, file paths) are logged, never sent to the client.
"""

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from opentelemetry import trace
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging_config import request_id_var
from app.core.telemetry import instruments

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base class for expected errors raised by Knowrix code."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    code: str = "internal_error"
    # Extra response headers this error needs (for example WWW-Authenticate on 401).
    headers: dict[str, str] = {}

    def __init__(self, message: str, details: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or []


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "not_found"


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = "conflict"


class AuthenticationError(AppError):
    status_code = status.HTTP_401_UNAUTHORIZED
    code = "authentication_failed"
    # Tells the client which kind of credentials to send (HTTP standard for 401).
    headers = {"WWW-Authenticate": "Bearer"}


class PermissionDeniedError(AppError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "permission_denied"


class ServiceUnavailableError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "service_unavailable"


class InvalidRequestError(AppError):
    """The request is well-formed but cannot be carried out as asked (details say why)."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "invalid_request"


class InvalidFileError(AppError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "invalid_file"


class UnsupportedFileTypeError(AppError):
    status_code = status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    code = "unsupported_file_type"


class QuotaExceededError(AppError):
    """The user's storage quota would be exceeded (Phase 16)."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "quota_exceeded"


class SpendingLimitError(AppError):
    """The user's answers have cost their daily limit (Phase 16)."""

    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "spending_limit"

    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message)
        self.headers = {"Retry-After": str(retry_after)}


class AnswersInProgressError(AppError):
    """The user already has as many answers being written as allowed at once."""

    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "answers_in_progress"

    def __init__(self) -> None:
        super().__init__(
            "Your other answers are still being written. Wait for them to finish, then ask again."
        )
        self.headers = {"Retry-After": "5"}


class WrongPasswordError(AppError):
    """The current password given to change it is not the account's password."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "wrong_password"


class PayloadTooLargeError(AppError):
    status_code = status.HTTP_413_CONTENT_TOO_LARGE
    code = "payload_too_large"


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    """Build an error response in the standard Knowrix format."""
    # Every error response is counted by code and status (Phase 17: error monitoring).
    instruments().errors.add(1, {"code": code, "http.response.status_code": status_code})
    body = {
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id_var.get(),
            "details": details or [],
        }
    }
    return JSONResponse(status_code=status_code, content=body)


async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    logger.warning(
        "application error",
        extra={
            "error_code": exc.code,
            "status_code": exc.status_code,
            "path": request.url.path,
        },
    )
    response = error_response(exc.status_code, exc.code, exc.message, exc.details)
    response.headers.update(exc.headers)
    return response


async def _handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Only the location, message and type are returned; the rejected input is never echoed back,
    # because it may contain secrets such as passwords.
    details = [
        {"location": list(error["loc"]), "message": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "validation_error",
        "The request is invalid.",
        details,
    )


async def _handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    codes = {
        status.HTTP_404_NOT_FOUND: "not_found",
        status.HTTP_405_METHOD_NOT_ALLOWED: "method_not_allowed",
        # The request body is bigger than the app accepts (BodySizeLimitMiddleware).
        status.HTTP_413_CONTENT_TOO_LARGE: "payload_too_large",
    }
    response = error_response(
        exc.status_code, codes.get(exc.status_code, "http_error"), str(exc.detail)
    )
    if exc.headers:
        response.headers.update(exc.headers)
    return response


async def _handle_database_unavailable(request: Request, exc: Exception) -> JSONResponse:
    # The database is down, unreachable or overloaded. Only the error type is logged:
    # the message can contain connection details.
    logger.error(
        "database unavailable",
        extra={"path": request.url.path, "error_type": type(exc).__name__},
    )
    return error_response(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "service_unavailable",
        "The database is temporarily unavailable. Please try again shortly.",
    )


async def _handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # The full stack trace goes to the logs; the client only gets a generic message.
    logger.exception("unhandled error", extra={"path": request.url.path})
    response = error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "internal_error",
        "An unexpected error occurred.",
    )
    # Starlette sends this response outside the request middlewares, so the IDs and security
    # headers they would add are added here (KI-007).
    from app.core.middleware import API_CONTENT_POLICY, HSTS, SECURITY_HEADERS

    response.headers.update(SECURITY_HEADERS)
    if request.app.state.settings.environment == "production":
        response.headers["Strict-Transport-Security"] = HSTS
    response.headers["Content-Security-Policy"] = API_CONTENT_POLICY
    request_id = request_id_var.get()
    if request_id:
        response.headers["X-Request-ID"] = request_id
    context = trace.get_current_span().get_span_context()
    if context.is_valid:
        response.headers["X-Trace-ID"] = format(context.trace_id, "032x")
    return response


def register_exception_handlers(app: FastAPI) -> None:
    """Attach all error handlers to the application."""
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    # Connection lost or refused (OperationalError, InterfaceError), or no free
    # connection in the pool in time (PoolTimeoutError): all mean "try again later".
    for database_error in (OperationalError, InterfaceError, PoolTimeoutError):
        app.add_exception_handler(database_error, _handle_database_unavailable)
    app.add_exception_handler(Exception, _handle_unexpected_error)
