"""
=============================================================================
IQ-167 V5.0 ULTRA - Security Module
=============================================================================
© 2024-2025 Maxam Capital Management LLC
JWT validation and authentication utilities
=============================================================================
"""

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import httpx
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel

from app.core.config import settings


# =============================================================================
# TOKEN MODELS
# =============================================================================


class TokenPayload(BaseModel):
    """JWT token payload."""

    sub: str  # User ID
    uid: UUID  # User ID (UUID)
    email: str
    role: str
    sid: UUID | None = None  # Session ID
    type: str  # Token type (access, refresh, mfa)
    exp: int  # Expiration timestamp
    iat: int  # Issued at timestamp
    iss: str  # Issuer
    aud: str | list[str]  # Audience


class CurrentUser(BaseModel):
    """Current authenticated user."""

    id: UUID
    email: str
    role: str
    session_id: UUID | None = None

    @property
    def is_admin(self) -> bool:
        """Check if user has admin role."""
        return self.role in ("admin", "owner", "system_admin")

    @property
    def is_portfolio_manager(self) -> bool:
        """Check if user can manage portfolios."""
        return self.role in ("admin", "owner", "portfolio_manager")

    @property
    def is_trader(self) -> bool:
        """Check if user can execute trades."""
        return self.role in ("admin", "owner", "portfolio_manager", "trader")


# =============================================================================
# SECURITY BEARER
# =============================================================================

security = HTTPBearer(
    scheme_name="Bearer",
    description="JWT access token",
    auto_error=True,
)


# =============================================================================
# JWT VALIDATION
# =============================================================================


def decode_token(token: str) -> TokenPayload:
    """
    Decode and validate a JWT token.
    
    Args:
        token: JWT token string
        
    Returns:
        TokenPayload with decoded claims
        
    Raises:
        HTTPException: If token is invalid or expired
    """
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
            audience=settings.JWT_AUDIENCE,
            issuer=settings.JWT_ISSUER,
        )
        
        # Validate required claims
        required_claims = ["sub", "uid", "email", "role", "type", "exp"]
        for claim in required_claims:
            if claim not in payload:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=f"Missing required claim: {claim}",
                    headers={"WWW-Authenticate": "Bearer"},
                )
        
        # Check if token is expired
        exp = payload.get("exp", 0)
        if datetime.fromtimestamp(exp, tz=timezone.utc) < datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has expired",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        # Check token type
        if payload.get("type") != "access":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        return TokenPayload(**payload)
        
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )


# =============================================================================
# DEPENDENCIES
# =============================================================================


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> CurrentUser:
    """
    Get the current authenticated user from JWT token.
    
    This dependency validates the JWT token and extracts user information.
    
    Args:
        credentials: HTTP Bearer credentials
        
    Returns:
        CurrentUser with user information
        
    Raises:
        HTTPException: If authentication fails
    """
    token = credentials.credentials
    payload = decode_token(token)
    
    return CurrentUser(
        id=payload.uid,
        email=payload.email,
        role=payload.role,
        session_id=payload.sid,
    )


async def get_current_active_user(
    current_user: CurrentUser = Depends(get_current_user),
) -> CurrentUser:
    """
    Get current user and verify they are active.
    
    This can be extended to check user status from database/cache.
    
    Args:
        current_user: Current user from JWT
        
    Returns:
        CurrentUser if active
        
    Raises:
        HTTPException: If user is not active
    """
    # In production, verify user status from database or cache
    # For now, return the user from JWT
    return current_user


def require_role(*allowed_roles: str):
    """
    Dependency factory for role-based access control.
    
    Usage:
        @router.get("/admin", dependencies=[Depends(require_role("admin", "owner"))])
        async def admin_endpoint():
            ...
    
    Args:
        allowed_roles: Roles that are allowed to access the endpoint
        
    Returns:
        Dependency function
    """
    async def role_checker(
        current_user: CurrentUser = Depends(get_current_user),
    ) -> CurrentUser:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user
    
    return role_checker


def require_admin():
    """Require admin role."""
    return require_role("admin", "owner", "system_admin")


def require_portfolio_manager():
    """Require portfolio manager or higher role."""
    return require_role("admin", "owner", "portfolio_manager")


def require_trader():
    """Require trader or higher role."""
    return require_role("admin", "owner", "portfolio_manager", "trader")


# =============================================================================
# OPTIONAL AUTHENTICATION
# =============================================================================


async def get_optional_user(
    request: Request,
) -> CurrentUser | None:
    """
    Get current user if authenticated, None otherwise.
    
    Useful for endpoints that work for both authenticated and anonymous users.
    
    Args:
        request: FastAPI request
        
    Returns:
        CurrentUser if authenticated, None otherwise
    """
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        return None
    
    try:
        token = auth_header.split(" ")[1]
        payload = decode_token(token)
        return CurrentUser(
            id=payload.uid,
            email=payload.email,
            role=payload.role,
            session_id=payload.sid,
        )
    except HTTPException:
        return None


# =============================================================================
# SERVICE-TO-SERVICE AUTHENTICATION
# =============================================================================


class ServiceClient:
    """HTTP client for inter-service communication."""
    
    def __init__(self, base_url: str, timeout: int = 10):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None
    
    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
            )
        return self._client
    
    async def close(self):
        """Close HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None
    
    async def get(
        self,
        path: str,
        token: str | None = None,
        params: dict[str, Any] | None = None,
    ) -> httpx.Response:
        """Make GET request."""
        client = await self._get_client()
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return await client.get(path, headers=headers, params=params)
    
    async def post(
        self,
        path: str,
        token: str | None = None,
        json: dict[str, Any] | None = None,
    ) -> httpx.Response:
        """Make POST request."""
        client = await self._get_client()
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return await client.post(path, headers=headers, json=json)


# Auth service client
auth_service = ServiceClient(
    base_url=settings.AUTH_SERVICE_URL,
    timeout=settings.AUTH_SERVICE_TIMEOUT,
)
