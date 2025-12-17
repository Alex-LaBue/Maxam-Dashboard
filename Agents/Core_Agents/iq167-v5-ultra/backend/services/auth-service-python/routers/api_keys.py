"""
IQ-167 V5.0 ULTRA - API Key Management Router
Handles API key creation, listing, and revocation.
"""

import logging
from datetime import datetime, timedelta
from typing import Optional, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_db_session
from models import User, ApiKey, SecurityEvent, SecurityEventType
from redis_client import redis_manager
from utils import jwt_manager, hash_token, generate_api_key_token

logger = logging.getLogger(__name__)
router = APIRouter()
security = HTTPBearer()


# ============================================================
# Request/Response Models
# ============================================================

class CreateApiKeyRequest(BaseModel):
    """API key creation request."""
    name: str = Field(..., min_length=1, max_length=200)
    scopes: Optional[List[str]] = []
    permissions: Optional[List[str]] = []
    ip_whitelist: Optional[List[str]] = None
    rate_limit: Optional[int] = 1000
    rate_limit_period: Optional[int] = 3600
    expires_in_days: Optional[int] = 365


class ApiKeyResponse(BaseModel):
    """API key response (without full key)."""
    id: str
    name: str
    key_prefix: str
    scopes: List[str]
    permissions: List[str]
    ip_whitelist: Optional[List[str]]
    rate_limit: int
    rate_limit_period: int
    is_active: bool
    last_used_at: Optional[str]
    usage_count: int
    created_at: str
    expires_at: Optional[str]


class ApiKeyCreatedResponse(BaseModel):
    """API key creation response (includes full key once)."""
    id: str
    name: str
    api_key: str  # Full key - shown only once
    key_prefix: str
    scopes: List[str]
    permissions: List[str]
    expires_at: Optional[str]
    warning: str = "Store this API key securely. It will not be shown again."


class ApiKeyListResponse(BaseModel):
    """API key list response."""
    api_keys: List[ApiKeyResponse]
    total: int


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


async def get_current_user(
    credentials: HTTPAuthorizationCredentials,
    db: AsyncSession
) -> User:
    """Get current authenticated user."""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )
    
    payload = jwt_manager.verify_access_token(credentials.credentials)
    
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )
    
    user_id = payload.get("sub")
    
    result = await db.execute(
        select(User).where(User.id == UUID(user_id))
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return user


# ============================================================
# Endpoints
# ============================================================

@router.get("/", response_model=ApiKeyListResponse)
async def list_api_keys(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    List all API keys for the authenticated user.
    """
    user = await get_current_user(credentials, db)
    
    result = await db.execute(
        select(ApiKey)
        .where(ApiKey.user_id == user.id)
        .where(ApiKey.revoked_at.is_(None))
        .order_by(ApiKey.created_at.desc())
    )
    
    api_keys = result.scalars().all()
    
    key_list = [
        ApiKeyResponse(
            id=str(key.id),
            name=key.name,
            key_prefix=key.key_prefix,
            scopes=key.scopes or [],
            permissions=key.permissions or [],
            ip_whitelist=key.ip_whitelist,
            rate_limit=key.rate_limit,
            rate_limit_period=key.rate_limit_period,
            is_active=key.is_active,
            last_used_at=key.last_used_at.isoformat() if key.last_used_at else None,
            usage_count=key.usage_count,
            created_at=key.created_at.isoformat(),
            expires_at=key.expires_at.isoformat() if key.expires_at else None
        )
        for key in api_keys
    ]
    
    return ApiKeyListResponse(
        api_keys=key_list,
        total=len(key_list)
    )


@router.post("/", response_model=ApiKeyCreatedResponse)
async def create_api_key(
    request: Request,
    key_data: CreateApiKeyRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Create a new API key.
    
    Returns the full API key once. Store it securely as it cannot be retrieved again.
    """
    ip_address, user_agent = get_client_info(request)
    user = await get_current_user(credentials, db)
    
    # Check API key limit
    result = await db.execute(
        select(ApiKey)
        .where(ApiKey.user_id == user.id)
        .where(ApiKey.revoked_at.is_(None))
    )
    existing_keys = result.scalars().all()
    
    if len(existing_keys) >= settings.API_KEY_MAX_PER_USER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum {settings.API_KEY_MAX_PER_USER} API keys allowed per user"
        )
    
    # Generate API key
    full_key = generate_api_key_token()
    key_hash = hash_token(full_key)
    key_prefix = full_key[:16]
    
    # Calculate expiry
    expires_at = None
    if key_data.expires_in_days:
        expires_at = datetime.utcnow() + timedelta(days=key_data.expires_in_days)
    
    # Create API key record
    api_key = ApiKey(
        user_id=user.id,
        name=key_data.name,
        key_hash=key_hash,
        key_prefix=key_prefix,
        scopes=key_data.scopes or [],
        permissions=key_data.permissions or [],
        ip_whitelist=key_data.ip_whitelist,
        rate_limit=key_data.rate_limit or 1000,
        rate_limit_period=key_data.rate_limit_period or 3600,
        expires_at=expires_at
    )
    
    db.add(api_key)
    
    # Log security event
    event = SecurityEvent(
        user_id=user.id,
        event_type=SecurityEventType.API_KEY_CREATED,
        ip_address=ip_address,
        user_agent=user_agent,
        details={"key_name": key_data.name, "key_prefix": key_prefix}
    )
    db.add(event)
    
    await db.commit()
    await db.refresh(api_key)
    
    return ApiKeyCreatedResponse(
        id=str(api_key.id),
        name=api_key.name,
        api_key=full_key,
        key_prefix=key_prefix,
        scopes=api_key.scopes or [],
        permissions=api_key.permissions or [],
        expires_at=api_key.expires_at.isoformat() if api_key.expires_at else None
    )


@router.get("/{key_id}", response_model=ApiKeyResponse)
async def get_api_key(
    key_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Get API key details by ID.
    """
    user = await get_current_user(credentials, db)
    
    result = await db.execute(
        select(ApiKey)
        .where(ApiKey.id == UUID(key_id))
        .where(ApiKey.user_id == user.id)
    )
    
    api_key = result.scalar_one_or_none()
    
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="API key not found"
        )
    
    return ApiKeyResponse(
        id=str(api_key.id),
        name=api_key.name,
        key_prefix=api_key.key_prefix,
        scopes=api_key.scopes or [],
        permissions=api_key.permissions or [],
        ip_whitelist=api_key.ip_whitelist,
        rate_limit=api_key.rate_limit,
        rate_limit_period=api_key.rate_limit_period,
        is_active=api_key.is_active,
        last_used_at=api_key.last_used_at.isoformat() if api_key.last_used_at else None,
        usage_count=api_key.usage_count,
        created_at=api_key.created_at.isoformat(),
        expires_at=api_key.expires_at.isoformat() if api_key.expires_at else None
    )


@router.delete("/{key_id}", response_model=MessageResponse)
async def revoke_api_key(
    key_id: str,
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Revoke an API key.
    """
    ip_address, user_agent = get_client_info(request)
    user = await get_current_user(credentials, db)
    
    result = await db.execute(
        select(ApiKey)
        .where(ApiKey.id == UUID(key_id))
        .where(ApiKey.user_id == user.id)
    )
    
    api_key = result.scalar_one_or_none()
    
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="API key not found"
        )
    
    if api_key.revoked_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="API key already revoked"
        )
    
    # Revoke the key
    api_key.is_active = False
    api_key.revoked_at = datetime.utcnow()
    api_key.revoked_by = user.id
    
    # Invalidate cache
    await redis_manager.invalidate_api_key_cache(api_key.key_hash)
    
    # Log security event
    event = SecurityEvent(
        user_id=user.id,
        event_type=SecurityEventType.API_KEY_REVOKED,
        ip_address=ip_address,
        user_agent=user_agent,
        details={"key_name": api_key.name, "key_prefix": api_key.key_prefix}
    )
    db.add(event)
    
    await db.commit()
    
    return MessageResponse(message="API key revoked")


@router.post("/{key_id}/regenerate", response_model=ApiKeyCreatedResponse)
async def regenerate_api_key(
    key_id: str,
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Regenerate an API key (revoke old, create new with same settings).
    """
    ip_address, user_agent = get_client_info(request)
    user = await get_current_user(credentials, db)
    
    result = await db.execute(
        select(ApiKey)
        .where(ApiKey.id == UUID(key_id))
        .where(ApiKey.user_id == user.id)
    )
    
    old_key = result.scalar_one_or_none()
    
    if not old_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="API key not found"
        )
    
    # Revoke old key
    old_key.is_active = False
    old_key.revoked_at = datetime.utcnow()
    old_key.revoked_by = user.id
    
    # Invalidate cache
    await redis_manager.invalidate_api_key_cache(old_key.key_hash)
    
    # Generate new key with same settings
    full_key = generate_api_key_token()
    key_hash = hash_token(full_key)
    key_prefix = full_key[:16]
    
    new_key = ApiKey(
        user_id=user.id,
        name=old_key.name,
        key_hash=key_hash,
        key_prefix=key_prefix,
        scopes=old_key.scopes,
        permissions=old_key.permissions,
        ip_whitelist=old_key.ip_whitelist,
        rate_limit=old_key.rate_limit,
        rate_limit_period=old_key.rate_limit_period,
        expires_at=old_key.expires_at
    )
    
    db.add(new_key)
    
    # Log security event
    event = SecurityEvent(
        user_id=user.id,
        event_type=SecurityEventType.API_KEY_CREATED,
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "action": "regenerate",
            "old_key_prefix": old_key.key_prefix,
            "new_key_prefix": key_prefix
        }
    )
    db.add(event)
    
    await db.commit()
    await db.refresh(new_key)
    
    return ApiKeyCreatedResponse(
        id=str(new_key.id),
        name=new_key.name,
        api_key=full_key,
        key_prefix=key_prefix,
        scopes=new_key.scopes or [],
        permissions=new_key.permissions or [],
        expires_at=new_key.expires_at.isoformat() if new_key.expires_at else None
    )


@router.post("/validate")
async def validate_api_key(
    request: Request,
    db: AsyncSession = Depends(get_db_session)
):
    """
    Validate an API key from the X-API-Key header.
    """
    api_key = request.headers.get("X-API-Key")
    
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key required"
        )
    
    ip_address, user_agent = get_client_info(request)
    
    # Hash the key
    key_hash = hash_token(api_key)
    
    # Check cache first
    cached = await redis_manager.get_cached_api_key(key_hash)
    
    if cached:
        if cached.get("valid"):
            return {
                "valid": True,
                "user_id": cached.get("user_id"),
                "scopes": cached.get("scopes", []),
                "permissions": cached.get("permissions", [])
            }
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API key"
            )
    
    # Look up in database
    result = await db.execute(
        select(ApiKey)
        .where(ApiKey.key_hash == key_hash)
    )
    
    key_record = result.scalar_one_or_none()
    
    if not key_record:
        # Cache negative result
        await redis_manager.cache_api_key(key_hash, {"valid": False}, ttl=60)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key"
        )
    
    # Check if active
    if not key_record.is_active:
        await redis_manager.cache_api_key(key_hash, {"valid": False}, ttl=60)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key is not active"
        )
    
    # Check expiry
    if key_record.expires_at and key_record.expires_at < datetime.utcnow():
        await redis_manager.cache_api_key(key_hash, {"valid": False}, ttl=60)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key has expired"
        )
    
    # Check IP whitelist
    if key_record.ip_whitelist and ip_address not in key_record.ip_whitelist:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="IP address not allowed"
        )
    
    # Check rate limit
    allowed, remaining = await redis_manager.check_rate_limit(
        f"apikey:{key_hash}",
        key_record.rate_limit,
        key_record.rate_limit_period
    )
    
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded"
        )
    
    # Update usage
    key_record.last_used_at = datetime.utcnow()
    key_record.last_used_ip = ip_address
    key_record.usage_count += 1
    
    await db.commit()
    
    # Cache positive result
    cache_data = {
        "valid": True,
        "user_id": str(key_record.user_id),
        "scopes": key_record.scopes or [],
        "permissions": key_record.permissions or []
    }
    await redis_manager.cache_api_key(key_hash, cache_data, ttl=300)
    
    return {
        "valid": True,
        "user_id": str(key_record.user_id),
        "scopes": key_record.scopes or [],
        "permissions": key_record.permissions or [],
        "rate_limit_remaining": remaining
    }
