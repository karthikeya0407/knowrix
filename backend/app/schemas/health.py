"""Response schemas for the health endpoints."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness: the process is running and able to answer requests."""

    status: Literal["ok"]
    service: str
    version: str
    environment: str
    # The Git commit of the running image (KNOWRIX_GIT_COMMIT, set when the image is built), so
    # a deployment or a rollback can be confirmed. None when it is not set.
    commit: str | None = None


class CheckResult(BaseModel):
    """The outcome of one readiness check (for example, "can we reach the database?")."""

    status: Literal["ok", "error"]
    duration_ms: float
    error: str | None = None


class ReadinessResponse(BaseModel):
    """Readiness: every dependency the service needs is reachable."""

    status: Literal["ready", "not_ready"]
    checks: dict[str, CheckResult]
