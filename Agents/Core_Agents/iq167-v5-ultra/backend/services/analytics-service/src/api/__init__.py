"""
API routers for analytics service.
"""
from src.api.health import router as health_router
from src.api.dashboards import router as dashboards_router
from src.api.performance import router as performance_router
from src.api.reports import router as reports_router
from src.api.exports import router as exports_router
from src.api.alerts import router as alerts_router
from src.api.trades import router as trades_router

__all__ = [
    "health_router",
    "dashboards_router",
    "performance_router",
    "reports_router",
    "exports_router",
    "alerts_router",
    "trades_router",
]


def get_all_routers():
    """Get all API routers."""
    return [
        health_router,
        dashboards_router,
        performance_router,
        reports_router,
        exports_router,
        alerts_router,
        trades_router,
    ]
