"""Health endpoints: liveness (/health) and readiness (/health/ready)."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app.core.config import Settings, get_settings
from app.schemas.health import CheckResult, HealthResponse, ReadinessResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])

# A readiness check is an async function that raises an exception if its dependency is down.
ReadinessCheck = Callable[[], Awaitable[None]]

# A check that takes longer than this counts as failed, so /health/ready never hangs.
CHECK_TIMEOUT_SECONDS = 2.0


@router.get("/health", response_model=HealthResponse)
async def liveness(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Is the process alive? Answers instantly and never touches a dependency."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )


async def _run_check(name: str, check: ReadinessCheck) -> CheckResult:
    """Run one check with a timeout and time how long it took."""
    start = time.perf_counter()
    try:
        await asyncio.wait_for(check(), timeout=CHECK_TIMEOUT_SECONDS)
    except Exception as exc:
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        # Log the full exception on the server; return only its type name to the client,
        # because messages can contain hostnames or connection details.
        logger.warning(
            "Readiness check failed",
            exc_info=exc,
            extra={"check": name, "duration_ms": duration_ms},
        )
        return CheckResult(
            status="error", duration_ms=duration_ms, error=type(exc).__name__
        )
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    return CheckResult(status="ok", duration_ms=duration_ms)


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={
        503: {"model": ReadinessResponse, "description": "A dependency is down"}
    },
)
async def readiness(request: Request, response: Response) -> ReadinessResponse:
    """Can the app do real work? Runs every registered check at the same time."""
    checks: dict[str, ReadinessCheck] = getattr(
        request.app.state, "readiness_checks", {}
    )
    names = list(checks)
    results = await asyncio.gather(*(_run_check(name, checks[name]) for name in names))
    report = dict(zip(names, results, strict=True))

    all_ok = all(result.status == "ok" for result in results)
    if not all_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(status="ready" if all_ok else "not_ready", checks=report)
