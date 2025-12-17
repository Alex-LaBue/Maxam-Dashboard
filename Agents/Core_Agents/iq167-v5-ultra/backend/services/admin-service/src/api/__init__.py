"""
IQ-167 V5.0 ULTRA - Admin Service API Module
"""

from src.api.health import router as health_router
from src.api.config import router as config_router
from src.api.users import router as users_router
from src.api.roles import router as roles_router
from src.api.agents import router as agents_router
from src.api.exchanges import router as exchanges_router
from src.api.audit import router as audit_router
from src.api.features import router as features_router
from src.api.maintenance import router as maintenance_router
from src.api.secrets import router as secrets_router

__all__ = [
    "health_router",
    "config_router",
    "users_router",
    "roles_router",
    "agents_router",
    "exchanges_router",
    "audit_router",
    "features_router",
    "maintenance_router",
    "secrets_router",
]
