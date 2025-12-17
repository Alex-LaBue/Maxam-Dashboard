"""
IQ-167 V5.0 ULTRA - Notification Service Routers

API route handlers for notification management.
"""

from routers import health
from routers import notifications
from routers import templates
from routers import channels
from routers import subscriptions
from routers import preferences
from routers import delivery
from routers import webhooks
from routers import history
from routers import metrics

__all__ = [
    "health",
    "notifications",
    "templates",
    "channels",
    "subscriptions",
    "preferences",
    "delivery",
    "webhooks",
    "history",
    "metrics"
]
