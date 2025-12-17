"""
IQ-167 V5.0 ULTRA - Token Management Router
Handles token refresh, revocation, and introspection.
"""

import logging
from datetime import datetime
from typing import Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db_session
from services.auth_service import AuthService
from redis_client import redis_manager
from utils import jwt_manager

logger = logging.getLogger(__name__)
router = APIRouter()
security = HTTPBearer(auto_error=False)


# ============================================================
# Request/Response Models
# ============================================================

class RefreshTokenRequest(BaseModel):
    """Refresh token request."""
    refresh_token: str


class RefreshTokenResponse(BaseModel):
    """Refresh token response."""
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "Bearer"
    expires_in: int
    refresh_expires_in: Optional[int] = None


class TokenIntrospectionResponse(BaseModel):
    """Token introspection response (RFC 7662)."""
    active: bool
    scope: Optional[str] = None
    client_id: Optional[str] = None
    username: Optional[str] = None
    token_type: Optional[str] = None
    exp: Optional[int] = None
    iat: Optional[int] = None
    nbf: Optional[int] = None
    sub: Optional[str] = None
    aud: Optional[str] = None
    iss: Optional[str] = None
    jti: Optional[str] = None


class RevokeTokenRequest(BaseModel):
    """Token revocation request."""
    token: str
    token_type_hint: Optional[str] = None  # "access_token" or "refresh_token"


class MessageResponse(BaseModel):
    """Simple message response."""
    message: str
    success: bool = True


# ============================================================
# Helper Functions
# ============================================================

def get_client_info(request: Request) -> tuple:
    """Extract client IP and user agent from request."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        ip = forwarded.split(",")[0].strip()
    else:
        ip = request.client.host if request.client else "unknown"
    
    user_agent = request.headers.get("User-Agent", "unknown")
    
    return ip, user_agent


# ============================================================
# Endpoints
# ============================================================

@router.post("/refresh", response_model=RefreshTokenResponse)
async def refresh_tokens(
    request: Request,
    refresh_data: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """
    Refresh access token using refresh token.
    
    If token rotation is enabled, also returns a new refresh token.
    """
    ip_address, user_agent = get_client_info(request)
    
    auth_service = AuthService(db)
    
    result, refresh_status = await auth_service.refresh_tokens(
        refresh_data.refresh_token,
        ip_address,
        user_agent
    )
    
    if refresh_status == "invalid_token":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token"
        )
    
    if refresh_status == "token_reused":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been reused. All sessions invalidated for security."
        )
    
    if refresh_status == "token_not_found":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token not found or expired"
        )
    
    if refresh_status == "user_not_found":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive"
        )
    
    return RefreshTokenResponse(**result)


@router.post("/introspect", response_model=TokenIntrospectionResponse)
async def introspect_token(
    request: Request,
    token: str,
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    """
    Token introspection endpoint (RFC 7662).
    
    Returns information about the token's validity and claims.
    Requires authentication to prevent token enumeration.
    """
    # Require authentication for introspection
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required for introspection"
        )
    
    # Verify the caller's token
    caller_payload = jwt_manager.verify_access_token(credentials.credentials)
    if not caller_payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication"
        )
    
    # Try to decode the target token
    payload = jwt_manager.decode_token(token, verify_exp=False)
    
    if not payload:
        return TokenIntrospectionResponse(active=False)
    
    # Check if token is blacklisted
    jti = payload.get("jti")
    if jti and await redis_manager.is_token_blacklisted(jti):
        return TokenIntrospectionResponse(active=False)
    
    # Check expiration
    exp = payload.get("exp")
    if exp and datetime.utcfromtimestamp(exp) < datetime.utcnow():
        return TokenIntrospectionResponse(active=False)
    
    # Token is active
    return TokenIntrospectionResponse(
        active=True,
        scope=" ".join(payload.get("scopes", [])),
        username=payload.get("email"),
        token_type=payload.get("type"),
        exp=payload.get("exp"),
        iat=payload.get("iat"),
        sub=payload.get("sub"),
        aud=payload.get("aud"),
        iss=payload.get("iss"),
        jti=payload.get("jti")
    )


@router.post("/revoke", response_model=MessageResponse)
async def revoke_token(
    request: Request,
    revoke_data: RevokeTokenRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    """
    Revoke a token (access or refresh).
    
    RFC 7009 compliant token revocation endpoint.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required"
        )
    
    # Verify caller's token
    caller_payload = jwt_manager.verify_access_token(credentials.credentials)
    if not caller_payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication"
        )
    
    ip_address, user_agent = get_client_info(request)
    
    # Decode target token
    payload = jwt_manager.decode_token(revoke_data.token, verify_exp=False)
    
    if not payload:
        # Per RFC 7009, return success even if token is invalid
        return MessageResponse(message="Token revoked")
    
    # Verify ownership - user can only revoke their own tokens
    caller_id = caller_payload.get("sub")
    token_owner = payload.get("sub")
    
    # Allow admins to revoke any token
    caller_roles = caller_payload.get("roles", [])
    is_admin = "admin" in caller_roles or "super_admin" in caller_roles
    
    if caller_id != token_owner and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot revoke tokens belonging to other users"
        )
    
    # Blacklist the token
    jti = payload.get("jti")
    exp = payload.get("exp")
    token_type = payload.get("type", revoke_data.token_type_hint or "unknown")
    
    if jti and exp:
        expires_at = datetime.utcfromtimestamp(exp)
        await redis_manager.blacklist_token(
            jti, token_owner, token_type, expires_at, "revoked"
        )
        
        # If it's a refresh token, also remove from Redis
        if token_type == "refresh":
            await redis_manager.revoke_refresh_token(jti)
    
    logger.info(f"Token revoked: type={token_type}, user={token_owner}")
    
    return MessageResponse(message="Token revoked")


@router.get("/verify")
async def verify_token(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    """
    Verify if the current access token is valid.
    
    Returns token claims if valid.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No token provided"
        )
    
    payload = jwt_manager.verify_access_token(credentials.credentials)
    
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token"
        )
    
    # Check blacklist
    jti = payload.get("jti")
    if jti and await redis_manager.is_token_blacklisted(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked"
        )
    
    return {
        "valid": True,
        "user_id": payload.get("sub"),
        "email": payload.get("email"),
        "roles": payload.get("roles", []),
        "permissions": payload.get("permissions", []),
        "scopes": payload.get("scopes", []),
        "expires_at": datetime.utcfromtimestamp(payload["exp"]).isoformat()
    }


@router.get("/jwks")
async def get_jwks():
    """
    JSON Web Key Set endpoint.
    
    Returns public keys for token verification.
    Note: Only applicable when using asymmetric signing (RS256).
    """
    # For symmetric signing (HS256), JWKS is not applicable
    # This endpoint would return public keys if RS256 is used
    
    return {
        "keys": []
        # Would contain public key info if using RS256:
        # {
        #     "kty": "RSA",
        #     "use": "sig",
        #     "alg": "RS256",
        #     "n": "...",
        #     "e": "AQAB",
        #     "kid": "..."
        # }
    }
