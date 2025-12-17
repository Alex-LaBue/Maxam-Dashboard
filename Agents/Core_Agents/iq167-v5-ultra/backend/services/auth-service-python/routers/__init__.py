"""
IQ-167 V5.0 ULTRA - Authentication Service Routers
"""

from routers import health
from routers import auth
from routers import tokens
from routers import mfa
from routers import sessions
from routers import oauth
from routers import api_keys
from routers import permissions

__all__ = [
    "health",
    "auth",
    "tokens",
    "mfa",
    "sessions",
    "oauth",
    "api_keys",
    "permissions",
]
