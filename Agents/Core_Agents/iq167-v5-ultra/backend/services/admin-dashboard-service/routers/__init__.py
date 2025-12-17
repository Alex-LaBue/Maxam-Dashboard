"""
IQ-167 V5.0 ULTRA - Admin Dashboard Service Routers

All API routers for the admin dashboard service.
"""

from routers import (
    health,
    dashboard,
    users,
    services,
    config,
    audit,
    api_keys,
    alerts,
    reports,
    backups,
    feature_flags,
    metrics
)

__all__ = [
    "health",
    "dashboard",
    "users",
    "services",
    "config",
    "audit",
    "api_keys",
    "alerts",
    "reports",
    "backups",
    "feature_flags",
    "metrics"
]
