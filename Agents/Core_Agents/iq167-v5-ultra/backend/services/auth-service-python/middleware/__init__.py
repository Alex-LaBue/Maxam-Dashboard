"""
IQ-167 V5.0 ULTRA - Authentication Middleware
"""

import logging
from typing import Optional, List, Callable
from datetime import datetime

from fastapi import Request, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from config import settings
from redis_client import redis_manager
from utils import jwt_manager, hash_token

logger = logging.getLogger(__name__)


class AuthenticationMiddleware(BaseHTTPMiddleware):
    """
    Middleware for authentication and session validation.
    """
    
    # Paths that don't require authentication
    PUBLIC_PATHS = [
        "/health",
        "/ready",
        "/live",
        "/metrics",
        "/docs",
        "/redoc",
        "/openapi.json",
        "/auth/login",
        "/auth/password/reset/request",
        "/auth/password/reset/confirm",
        "/auth/password/validate",
        "/oauth/.well-known/openid-configuration",
        "/oauth/token",
        "/oauth/authorize",
        "/tokens/jwks",
    ]
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request through authentication middleware."""
        
        # Check if path is public
        path = request.url.path
        if self._is_public_path(path):
            return await call_next(request)
        
        # Get authorization header
        auth_header = request.headers.get("Authorization")
        api_key = request.headers.get("X-API-Key")
        
        # Try JWT authentication
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header[7:]
            
            # Verify token
            payload = jwt_manager.verify_access_token(token)
            
            if not payload:
                return Response(
                    status_code=401,
                    content='{"error": "Invalid or expired token"}',
                    media_type="application/json"
                )
            
            # Check if token is blacklisted
            jti = payload.get("jti")
            if jti and await redis_manager.is_token_blacklisted(jti):
                return Response(
                    status_code=401,
                    content='{"error": "Token has been revoked"}',
                    media_type="application/json"
                )
            
            # Update session activity if session ID provided
            session_id = request.headers.get("X-Session-ID")
            if session_id:
                await redis_manager.update_session_activity(session_id)
            
            # Add user info to request state
            request.state.user_id = payload.get("sub")
            request.state.email = payload.get("email")
            request.state.roles = payload.get("roles", [])
            request.state.permissions = payload.get("permissions", [])
            request.state.scopes = payload.get("scopes", [])
            request.state.auth_type = "jwt"
            
            return await call_next(request)
        
        # Try API key authentication
        if api_key:
            key_hash = hash_token(api_key)
            
            # Check cache
            cached = await redis_manager.get_cached_api_key(key_hash)
            
            if cached and cached.get("valid"):
                request.state.user_id = cached.get("user_id")
                request.state.scopes = cached.get("scopes", [])
                request.state.permissions = cached.get("permissions", [])
                request.state.auth_type = "api_key"
                
                return await call_next(request)
            elif cached and not cached.get("valid"):
                return Response(
                    status_code=401,
                    content='{"error": "Invalid API key"}',
                    media_type="application/json"
                )
            
            # Need to validate API key - let the api_keys router handle it
            # This is a fallback for paths that accept API keys
            request.state.api_key = api_key
            request.state.auth_type = "api_key_pending"
            
            return await call_next(request)
        
        # No authentication provided
        return Response(
            status_code=401,
            content='{"error": "Authentication required"}',
            media_type="application/json"
        )
    
    def _is_public_path(self, path: str) -> bool:
        """Check if path is public (no auth required)."""
        for public_path in self.PUBLIC_PATHS:
            if path.startswith(public_path):
                return True
        return False


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Middleware for API rate limiting.
    """
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request through rate limiting."""
        
        # Get client identifier
        identifier = self._get_client_identifier(request)
        
        # Check rate limit
        allowed, remaining = await redis_manager.check_rate_limit(
            f"api:{identifier}",
            settings.RATE_LIMIT_API,
            settings.RATE_LIMIT_API_WINDOW
        )
        
        if not allowed:
            return Response(
                status_code=429,
                content='{"error": "Rate limit exceeded"}',
                media_type="application/json",
                headers={
                    "X-RateLimit-Limit": str(settings.RATE_LIMIT_API),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(settings.RATE_LIMIT_API_WINDOW)
                }
            )
        
        # Add rate limit headers to response
        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(settings.RATE_LIMIT_API)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        
        return response
    
    def _get_client_identifier(self, request: Request) -> str:
        """Get client identifier for rate limiting."""
        # Try to get user ID from request state
        if hasattr(request.state, "user_id") and request.state.user_id:
            return f"user:{request.state.user_id}"
        
        # Fall back to IP address
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            ip = forwarded.split(",")[0].strip()
        else:
            ip = request.client.host if request.client else "unknown"
        
        return f"ip:{ip}"


def require_permissions(*required_permissions: str):
    """
    Decorator to require specific permissions for an endpoint.
    
    Usage:
        @router.get("/admin/users")
        @require_permissions("users:read", "admin:access")
        async def get_users(...):
            ...
    """
    def decorator(func: Callable) -> Callable:
        async def wrapper(request: Request, *args, **kwargs):
            # Get user permissions from request state
            user_permissions = getattr(request.state, "permissions", [])
            
            # Check if user has all required permissions
            for perm in required_permissions:
                if perm not in user_permissions:
                    # Check for wildcard permissions
                    resource = perm.split(":")[0]
                    if f"{resource}:*" not in user_permissions and "*:*" not in user_permissions:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail=f"Permission denied: {perm} required"
                        )
            
            return await func(request, *args, **kwargs)
        
        return wrapper
    return decorator


def require_roles(*required_roles: str):
    """
    Decorator to require specific roles for an endpoint.
    
    Usage:
        @router.get("/admin/settings")
        @require_roles("admin", "super_admin")
        async def get_settings(...):
            ...
    """
    def decorator(func: Callable) -> Callable:
        async def wrapper(request: Request, *args, **kwargs):
            # Get user roles from request state
            user_roles = getattr(request.state, "roles", [])
            
            # Check if user has any of the required roles
            if not any(role in user_roles for role in required_roles):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Role required: one of {required_roles}"
                )
            
            return await func(request, *args, **kwargs)
        
        return wrapper
    return decorator


def require_scopes(*required_scopes: str):
    """
    Decorator to require specific OAuth scopes for an endpoint.
    
    Usage:
        @router.get("/api/trading")
        @require_scopes("trading:read")
        async def get_trading_data(...):
            ...
    """
    def decorator(func: Callable) -> Callable:
        async def wrapper(request: Request, *args, **kwargs):
            # Get user scopes from request state
            user_scopes = getattr(request.state, "scopes", [])
            
            # Check if user has all required scopes
            for scope in required_scopes:
                if scope not in user_scopes:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=f"Scope required: {scope}"
                    )
            
            return await func(request, *args, **kwargs)
        
        return wrapper
    return decorator
