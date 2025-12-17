"""API endpoints."""
from src.api.health import router as health_router
from src.api.backtests import router as backtests_router
from src.api.strategies import router as strategies_router
from src.api.optimization import router as optimization_router
from src.api.data import router as data_router

__all__ = [
    "health_router",
    "backtests_router",
    "strategies_router",
    "optimization_router",
    "data_router",
]
