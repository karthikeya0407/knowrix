"""System statistics (Phase 16, administrators only): cache hits and misses, rate-limit
refusals, and the database connection pool, for this server process."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from app.api.dependencies import SettingsDep, require_role
from app.models import User
from app.services.documents import ADMIN_ROLE

router = APIRouter(prefix="/system", tags=["system"])

Administrator = Annotated[User, Depends(require_role(ADMIN_ROLE))]


@router.get("/stats")
async def stats(request: Request, user: Administrator, settings: SettingsDep) -> dict[str, Any]:
    """Counters since this server process started (each process has its own)."""
    state = request.app.state
    cache = state.cache
    limiter = state.rate_limiter
    pool = getattr(getattr(state.database, "engine", None), "pool", None)
    return {
        "cache": {"backend": cache.name, **cache.stats.as_dict()},
        "rate_limits": {
            "enabled": limiter is not None,
            "rules": settings.rate_limits if limiter is not None else {},
            "rejected": dict(limiter.rejected) if limiter is not None else {},
            "errors": limiter.errors if limiter is not None else 0,
        },
        "database_pool": {
            "size": pool.size(),
            "checked_out": pool.checkedout(),
            "overflow": pool.overflow(),
            "max_overflow": settings.database_max_overflow,
        }
        if pool is not None and hasattr(pool, "checkedout")
        else None,
    }
