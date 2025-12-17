"""
API module for notification service.
"""
from src.api.health import router as health_router
from src.api.notifications import router as notifications_router
from src.api.preferences import router as preferences_router
from src.api.alerts import router as alerts_router
from src.api.webhooks import router as webhooks_router
from src.api.templates import router as templates_router
from src.api.devices import router as devices_router

__all__ = [
    "health_router",
    "notifications_router",
    "preferences_router",
    "alerts_router",
    "webhooks_router",
    "templates_router",
    "devices_router",
]
