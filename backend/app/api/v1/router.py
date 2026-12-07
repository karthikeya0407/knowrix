"""Combines every v1 endpoint group into one router, mounted at /api/v1 in main.py."""

from fastapi import APIRouter

from app.api.v1.endpoints import auth, documents, health

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(documents.router)

# Later phases add their groups here, for example:
# api_router.include_router(search.router)
