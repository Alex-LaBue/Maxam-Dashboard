"""
IQ-167 V5.0 ULTRA - Wallet & Custody Service Middleware
Authentication, authorization, and request processing middleware.
"""

import logging
import time
from datetime import datetime
from typing import Optional, List, Callable
from uuid import UUID

from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import httpx
import jwt

from config import settings

logger = logging.getLogger(__name__)


class AuthenticationMiddleware(BaseHTTPMiddleware):
    """
    Middleware for JWT and API key authentication.
    Validates tokens and populates request.state with user information.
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
    ]
    
    def __init__(self, app, auth_service_url: str = None):
        super().__init__(app)
        self.auth_service_url = auth_service_url or settings.AUTH_SERVICE_URL
        self.http_client = httpx.AsyncClient(timeout=10.0)
    
    async def dispatch(self, request: Request, call_next: Callable):
        """Process each request for authentication."""
        # Skip authentication for public paths
        if self._is_public_path(request.url.path):
            return await call_next(request)
        
        # Try to get token from Authorization header
        auth_header = request.headers.get("Authorization")
        api_key = request.headers.get("X-API-Key")
        
        try:
            if auth_header and auth_header.startswith("Bearer "):
                # JWT authentication
                token = auth_header.split(" ")[1]
                user_info = await self._validate_jwt(token)
                request.state.user = user_info
                request.state.auth_type = "jwt"
                
            elif api_key:
                # API key authentication
                user_info = await self._validate_api_key(api_key)
                request.state.user = user_info
                request.state.auth_type = "api_key"
                
            else:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Missing authentication credentials",
                    headers={"WWW-Authenticate": "Bearer"}
                )
            
            response = await call_next(request)
            return response
            
        except HTTPException:
            raise
        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has expired",
                headers={"WWW-Authenticate": "Bearer"}
            )
        except jwt.InvalidTokenError as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid token: {str(e)}",
                headers={"WWW-Authenticate": "Bearer"}
            )
        except Exception as e:
            logger.error(f"Authentication error: {e}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication failed"
            )
    
    def _is_public_path(self, path: str) -> bool:
        """Check if path is public."""
        return any(path.startswith(p) for p in self.PUBLIC_PATHS)
    
    async def _validate_jwt(self, token: str) -> dict:
        """Validate JWT token."""
        # For production, validate with auth service or decode locally
        # Here we decode locally with the shared secret
        try:
            # Try to introspect with auth service first
            response = await self.http_client.post(
                f"{self.auth_service_url}/tokens/introspect",
                json={"token": token},
                timeout=5.0
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get("active"):
                    return {
                        "user_id": data.get("user_id"),
                        "email": data.get("email"),
                        "roles": data.get("roles", []),
                        "permissions": data.get("permissions", []),
                        "scopes": data.get("scopes", [])
                    }
            
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or inactive token"
            )
            
        except httpx.RequestError:
            # Fallback to local validation if auth service unavailable
            logger.warning("Auth service unavailable, using local validation")
            return self._decode_jwt_locally(token)
    
    def _decode_jwt_locally(self, token: str) -> dict:
        """Decode JWT token locally (fallback)."""
        # In production, use proper secret management
        secret = settings.ENCRYPTION_KEY[:32]
        
        payload = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            options={"verify_exp": True}
        )
        
        return {
            "user_id": payload.get("sub") or payload.get("user_id"),
            "email": payload.get("email"),
            "roles": payload.get("roles", []),
            "permissions": payload.get("permissions", []),
            "scopes": payload.get("scopes", [])
        }
    
    async def _validate_api_key(self, api_key: str) -> dict:
        """Validate API key with auth service."""
        try:
            response = await self.http_client.post(
                f"{self.auth_service_url}/api-keys/validate",
                json={"key": api_key},
                timeout=5.0
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get("valid"):
                    return {
                        "user_id": data.get("user_id"),
                        "email": data.get("email"),
                        "roles": data.get("roles", []),
                        "permissions": data.get("permissions", []),
                        "scopes": data.get("scopes", []),
                        "api_key_id": data.get("api_key_id")
                    }
            
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API key"
            )
            
        except httpx.RequestError:
            logger.error("Auth service unavailable for API key validation")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service unavailable"
            )


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Middleware for rate limiting requests.
    Uses Redis for distributed rate limiting.
    """
    
    def __init__(self, app, redis_manager=None):
        super().__init__(app)
        self.redis_manager = redis_manager
    
    async def dispatch(self, request: Request, call_next: Callable):
        """Apply rate limiting."""
        if not self.redis_manager:
            return await call_next(request)
        
        # Get rate limit key
        user_id = getattr(request.state, 'user', {}).get('user_id')
        client_ip = request.client.host if request.client else 'unknown'
        
        # Different limits for different endpoints
        path = request.url.path
        
        if '/withdrawals' in path and request.method == 'POST':
            limit = settings.RATE_LIMIT_WITHDRAWALS
            window = settings.RATE_LIMIT_WITHDRAWAL_WINDOW
            key_suffix = f"withdrawal:{user_id or client_ip}"
        else:
            limit = settings.RATE_LIMIT_TRANSACTIONS
            window = settings.RATE_LIMIT_WINDOW
            key_suffix = f"general:{user_id or client_ip}"
        
        try:
            allowed, remaining = await self.redis_manager.check_rate_limit(
                key_suffix, limit, window
            )
            
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    content={
                        "error": "Rate limit exceeded",
                        "retry_after": window
                    },
                    headers={
                        "X-RateLimit-Limit": str(limit),
                        "X-RateLimit-Remaining": "0",
                        "X-RateLimit-Reset": str(int(time.time()) + window),
                        "Retry-After": str(window)
                    }
                )
            
            response = await call_next(request)
            
            # Add rate limit headers
            response.headers["X-RateLimit-Limit"] = str(limit)
            response.headers["X-RateLimit-Remaining"] = str(remaining)
            
            return response
            
        except Exception as e:
            logger.error(f"Rate limiting error: {e}")
            # Continue without rate limiting on error
            return await call_next(request)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """
    Middleware for logging requests and responses.
    """
    
    async def dispatch(self, request: Request, call_next: Callable):
        """Log request and response details."""
        start_time = time.time()
        
        # Generate request ID
        request_id = request.headers.get("X-Request-ID") or str(time.time())
        request.state.request_id = request_id
        
        # Log request
        logger.info(
            f"Request: {request.method} {request.url.path} "
            f"[{request_id}] from {request.client.host if request.client else 'unknown'}"
        )
        
        response = await call_next(request)
        
        # Calculate duration
        duration = time.time() - start_time
        
        # Log response
        logger.info(
            f"Response: {request.method} {request.url.path} "
            f"[{request_id}] {response.status_code} {duration:.3f}s"
        )
        
        # Add headers
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time"] = f"{duration:.3f}s"
        
        return response


class WithdrawalSecurityMiddleware(BaseHTTPMiddleware):
    """
    Additional security checks for withdrawal endpoints.
    """
    
    WITHDRAWAL_PATHS = ["/withdrawals"]
    
    async def dispatch(self, request: Request, call_next: Callable):
        """Apply additional security for withdrawals."""
        path = request.url.path
        
        # Only apply to withdrawal endpoints
        if not any(path.startswith(p) for p in self.WITHDRAWAL_PATHS):
            return await call_next(request)
        
        # For POST requests (creating withdrawals)
        if request.method == "POST" and "/approve" not in path and "/reject" not in path:
            user = getattr(request.state, 'user', None)
            
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required for withdrawals"
                )
            
            # Check for required permissions
            permissions = user.get('permissions', [])
            if 'wallet:withdraw' not in permissions and 'wallet:*' not in permissions:
                # Check roles as fallback
                roles = user.get('roles', [])
                if 'admin' not in roles and 'trader' not in roles:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Insufficient permissions for withdrawals"
                    )
            
            # Log security-relevant withdrawal attempt
            logger.info(
                f"Withdrawal attempt by user {user.get('user_id')} "
                f"from {request.client.host if request.client else 'unknown'}"
            )
        
        return await call_next(request)


def require_permissions(*required_permissions: str):
    """
    Dependency for checking user permissions.
    
    Usage:
        @router.post("/wallets", dependencies=[Depends(require_permissions("wallet:create"))])
    """
    async def permission_checker(request: Request):
        user = getattr(request.state, 'user', None)
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required"
            )
        
        user_permissions = set(user.get('permissions', []))
        user_roles = set(user.get('roles', []))
        
        # Admin bypasses permission checks
        if 'admin' in user_roles:
            return True
        
        # Check for wildcard permission
        if 'wallet:*' in user_permissions or '*' in user_permissions:
            return True
        
        # Check specific permissions
        for perm in required_permissions:
            if perm not in user_permissions:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Missing required permission: {perm}"
                )
        
        return True
    
    return permission_checker


def require_roles(*required_roles: str):
    """
    Dependency for checking user roles.
    
    Usage:
        @router.delete("/wallets/{id}", dependencies=[Depends(require_roles("admin"))])
    """
    async def role_checker(request: Request):
        user = getattr(request.state, 'user', None)
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required"
            )
        
        user_roles = set(user.get('roles', []))
        
        if not any(role in user_roles for role in required_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Required role: {' or '.join(required_roles)}"
            )
        
        return True
    
    return role_checker


def get_current_user(request: Request) -> dict:
    """
    Dependency for getting current authenticated user.
    
    Usage:
        @router.get("/me")
        async def get_me(user: dict = Depends(get_current_user)):
            return user
    """
    user = getattr(request.state, 'user', None)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )
    
    return user


def get_current_user_id(request: Request) -> UUID:
    """
    Dependency for getting current user's ID.
    """
    user = get_current_user(request)
    user_id = user.get('user_id')
    
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User ID not found in token"
        )
    
    return UUID(user_id) if isinstance(user_id, str) else user_id
