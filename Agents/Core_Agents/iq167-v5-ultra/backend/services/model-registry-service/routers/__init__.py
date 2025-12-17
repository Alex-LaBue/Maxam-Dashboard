"""
IQ-167 V5.0 ULTRA - Model Registry Service
Router exports.
"""

from routers.health import router as health_router
from routers.models import router as models_router
from routers.versions import router as versions_router
from routers.artifacts import router as artifacts_router
from routers.deployments import router as deployments_router
from routers.endpoints import router as endpoints_router
from routers.ab_tests import router as ab_tests_router
from routers.serving import router as serving_router
from routers.lineage import router as lineage_router
from routers.alerts import router as alerts_router
from routers.metrics import router as metrics_router

__all__ = [
    "health_router",
    "models_router",
    "versions_router",
    "artifacts_router",
    "deployments_router",
    "endpoints_router",
    "ab_tests_router",
    "serving_router",
    "lineage_router",
    "alerts_router",
    "metrics_router"
]
