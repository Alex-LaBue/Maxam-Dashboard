"""API routers module exports."""

from src.api.health import router as health_router
from src.api.risk import router as risk_router
from src.api.admin import router as admin_router

__all__ = [
    "health_router",
    "risk_router",
    "admin_router",
]
