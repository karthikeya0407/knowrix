"""Combines every v1 endpoint group into one router, mounted at /api/v1 in main.py."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    chat,
    documents,
    evaluation,
    health,
    jobs,
    search,
    system,
)

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(documents.router)
api_router.include_router(search.router)
api_router.include_router(chat.router)
api_router.include_router(evaluation.router)
api_router.include_router(jobs.router)
api_router.include_router(system.router)
