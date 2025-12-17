"""API routers module exports."""

from src.api.health import router as health_router
from src.api.agents import router as agents_router
from src.api.signals import router as signals_router
from src.api.admin import router as admin_router

__all__ = [
    "health_router",
    "agents_router",
    "signals_router",
    "admin_router",
]
