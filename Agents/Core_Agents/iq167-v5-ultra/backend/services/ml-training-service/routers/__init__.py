"""
IQ-167 V5.0 ULTRA - ML Training Service Routers
"""

from .health import router as health_router
from .training import router as training_router
from .experiments import router as experiments_router
from .models import router as models_router
from .features import router as features_router
from .pipelines import router as pipelines_router
from .deployments import router as deployments_router
from .metrics import router as metrics_router
from .hyperparameters import router as hyperparameters_router
from .evaluation import router as evaluation_router
from .datasets import router as datasets_router

__all__ = [
    "health_router",
    "training_router",
    "experiments_router",
    "models_router",
    "features_router",
    "pipelines_router",
    "deployments_router",
    "metrics_router",
    "hyperparameters_router",
    "evaluation_router",
    "datasets_router",
]
