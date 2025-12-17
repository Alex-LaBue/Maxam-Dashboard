"""
IQ-167 V5.0 ULTRA - API Keys Router

API key management endpoints.
"""

import uuid
import secrets
import hashlib
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from config import get_settings
from database import get_db
from models import ApiKey, AuditLog

router = APIRouter()
settings = get_settings()


# =============================================================================
# Schemas
# =============================================================================

class ApiKeyCreate(BaseModel):
    """API key creation schema."""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    permissions: List[str] = Field(default_factory=list)
    scopes: List[str] = Field(default_factory=list)
    allowed_ips: Optional[List[str]] = None
    allowed_origins: Optional[List[str]] = None
    rate_limit_per_minute: int = Field(default=60, ge=1, le=1000)
    rate_limit_per_hour: int = Field(default=1000, ge=1, le=10000)
    expires_in_days: Optional[int] = Field(None, ge=1, le=365)


class ApiKeyUpdate(BaseModel):
    """API key update schema."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    permissions: Optional[List[str]] = None
    scopes: Optional[List[str]] = None
    allowed_ips: Optional[List[str]] = None
    allowed_origins: Optional[List[str]] = None
    rate_limit_per_minute: Optional[int] = Field(None, ge=1, le=1000)
    rate_limit_per_hour: Optional[int] = Field(None, ge=1, le=10000)
    is_active: Optional[bool] = None


# =============================================================================
# Helper Functions
# =============================================================================

def generate_api_key() -> tuple[str, str, str]:
    """Generate API key, prefix, and hash."""
    key = f"iq167_{secrets.token_urlsafe(32)}"
    prefix = key[:10]
    key_hash = hashlib.sha256(key.encode()).hexdigest()
    return key, prefix, key_hash


def hash_api_key(key: str) -> str:
    """Hash an API key."""
    return hashlib.sha256(key.encode()).hexdigest()


# =============================================================================
# API Key CRUD Endpoints
# =============================================================================

@router.get("")
async def list_api_keys(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    is_active: Optional[bool] = None,
    created_by: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """List all API keys."""
    query = select(ApiKey)
    
    if is_active is not None:
        query = query.where(ApiKey.is_active == is_active)
    if created_by:
        query = query.where(ApiKey.created_by == created_by)
    
    # Get total count
    count_result = await db.execute(
        select(func.count()).select_from(query.subquery())
    )
    total = count_result.scalar()
    
    # Apply pagination
    offset = (page - 1) * page_size
    query = query.order_by(ApiKey.created_at.desc()).offset(offset).limit(page_size)
    
    result = await db.execute(query)
    keys = result.scalars().all()
    
    return {
        "api_keys": [
            {
                "id": str(k.id),
                "name": k.name,
                "description": k.description,
                "key_prefix": k.key_prefix,
                "permissions": k.permissions,
                "scopes": k.scopes,
                "is_active": k.is_active,
                "expires_at": k.expires_at.isoformat() if k.expires_at else None,
                "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
                "usage_count": k.usage_count,
                "created_at": k.created_at.isoformat()
            }
            for k in keys
        ],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "pages": (total + page_size - 1) // page_size
        }
    }


@router.post("")
async def create_api_key(
    key_data: ApiKeyCreate,
    created_by: str = Query(..., description="User ID creating the key"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Create a new API key."""
    # Generate key
    key, prefix, key_hash = generate_api_key()
    
    # Calculate expiration
    expires_at = None
    if key_data.expires_in_days:
        expires_at = datetime.utcnow() + timedelta(days=key_data.expires_in_days)
    
    new_key = ApiKey(
        id=str(uuid.uuid4()),
        name=key_data.name,
        description=key_data.description,
        key_prefix=prefix,
        key_hash=key_hash,
        created_by=created_by,
        permissions=key_data.permissions,
        scopes=key_data.scopes,
        allowed_ips=key_data.allowed_ips,
        allowed_origins=key_data.allowed_origins,
        rate_limit_per_minute=key_data.rate_limit_per_minute,
        rate_limit_per_hour=key_data.rate_limit_per_hour,
        expires_at=expires_at
    )
    
    db.add(new_key)
    
    # Create audit log
    audit = AuditLog(
        id=str(uuid.uuid4()),
        event_type="api_key.created",
        category="api_key",
        severity="info",
        actor_id=created_by,
        actor_type="user",
        target_type="api_key",
        target_id=str(new_key.id),
        target_name=key_data.name,
        action="create",
        description=f"API key '{key_data.name}' created",
        status="success"
    )
    db.add(audit)
    
    await db.commit()
    await db.refresh(new_key)
    
    return {
        "message": "API key created successfully",
        "api_key": {
            "id": str(new_key.id),
            "name": new_key.name,
            "key": key,  # Only shown once!
            "key_prefix": prefix,
            "expires_at": expires_at.isoformat() if expires_at else None
        },
        "warning": "Save this key - it will not be shown again!"
    }


@router.get("/{key_id}")
async def get_api_key(
    key_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get API key details."""
    result = await db.execute(
        select(ApiKey).where(ApiKey.id == key_id)
    )
    key = result.scalar_one_or_none()
    
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    
    return {
        "api_key": {
            "id": str(key.id),
            "name": key.name,
            "description": key.description,
            "key_prefix": key.key_prefix,
            "permissions": key.permissions,
            "scopes": key.scopes,
            "allowed_ips": key.allowed_ips,
            "allowed_origins": key.allowed_origins,
            "rate_limit_per_minute": key.rate_limit_per_minute,
            "rate_limit_per_hour": key.rate_limit_per_hour,
            "is_active": key.is_active,
            "expires_at": key.expires_at.isoformat() if key.expires_at else None,
            "last_used_at": key.last_used_at.isoformat() if key.last_used_at else None,
            "last_used_ip": key.last_used_ip,
            "usage_count": key.usage_count,
            "created_by": key.created_by,
            "created_at": key.created_at.isoformat(),
            "updated_at": key.updated_at.isoformat()
        }
    }


@router.put("/{key_id}")
async def update_api_key(
    key_id: str,
    update: ApiKeyUpdate,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Update an API key."""
    result = await db.execute(
        select(ApiKey).where(ApiKey.id == key_id)
    )
    key = result.scalar_one_or_none()
    
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    
    if update.name is not None:
        key.name = update.name
    if update.description is not None:
        key.description = update.description
    if update.permissions is not None:
        key.permissions = update.permissions
    if update.scopes is not None:
        key.scopes = update.scopes
    if update.allowed_ips is not None:
        key.allowed_ips = update.allowed_ips
    if update.allowed_origins is not None:
        key.allowed_origins = update.allowed_origins
    if update.rate_limit_per_minute is not None:
        key.rate_limit_per_minute = update.rate_limit_per_minute
    if update.rate_limit_per_hour is not None:
        key.rate_limit_per_hour = update.rate_limit_per_hour
    if update.is_active is not None:
        key.is_active = update.is_active
    
    await db.commit()
    await db.refresh(key)
    
    return {
        "message": "API key updated successfully",
        "api_key": {
            "id": str(key.id),
            "name": key.name,
            "is_active": key.is_active
        }
    }


@router.delete("/{key_id}")
async def delete_api_key(
    key_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, str]:
    """Delete an API key."""
    result = await db.execute(
        select(ApiKey).where(ApiKey.id == key_id)
    )
    key = result.scalar_one_or_none()
    
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    
    await db.delete(key)
    await db.commit()
    
    return {"message": "API key deleted successfully"}


# =============================================================================
# API Key Actions
# =============================================================================

@router.post("/{key_id}/revoke")
async def revoke_api_key(
    key_id: str,
    revoked_by: str = Query(..., description="User ID revoking the key"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, str]:
    """Revoke an API key."""
    result = await db.execute(
        select(ApiKey).where(ApiKey.id == key_id)
    )
    key = result.scalar_one_or_none()
    
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    
    key.is_active = False
    
    # Create audit log
    audit = AuditLog(
        id=str(uuid.uuid4()),
        event_type="api_key.revoked",
        category="api_key",
        severity="warning",
        actor_id=revoked_by,
        actor_type="user",
        target_type="api_key",
        target_id=str(key.id),
        target_name=key.name,
        action="revoke",
        description=f"API key '{key.name}' revoked",
        status="success"
    )
    db.add(audit)
    
    await db.commit()
    
    return {"message": "API key revoked successfully"}


@router.post("/{key_id}/regenerate")
async def regenerate_api_key(
    key_id: str,
    regenerated_by: str = Query(..., description="User ID regenerating the key"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Regenerate an API key (create new key value)."""
    result = await db.execute(
        select(ApiKey).where(ApiKey.id == key_id)
    )
    key = result.scalar_one_or_none()
    
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    
    # Generate new key
    new_key_value, new_prefix, new_hash = generate_api_key()
    
    key.key_prefix = new_prefix
    key.key_hash = new_hash
    key.usage_count = 0
    key.last_used_at = None
    key.last_used_ip = None
    
    # Create audit log
    audit = AuditLog(
        id=str(uuid.uuid4()),
        event_type="api_key.regenerated",
        category="api_key",
        severity="warning",
        actor_id=regenerated_by,
        actor_type="user",
        target_type="api_key",
        target_id=str(key.id),
        target_name=key.name,
        action="regenerate",
        description=f"API key '{key.name}' regenerated",
        status="success"
    )
    db.add(audit)
    
    await db.commit()
    
    return {
        "message": "API key regenerated successfully",
        "api_key": {
            "id": str(key.id),
            "name": key.name,
            "key": new_key_value,  # Only shown once!
            "key_prefix": new_prefix
        },
        "warning": "Save this key - it will not be shown again!"
    }


@router.post("/validate")
async def validate_api_key(
    key: str = Query(..., description="API key to validate"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Validate an API key."""
    key_hash = hash_api_key(key)
    
    result = await db.execute(
        select(ApiKey).where(ApiKey.key_hash == key_hash)
    )
    api_key = result.scalar_one_or_none()
    
    if not api_key:
        return {"valid": False, "reason": "Key not found"}
    
    if not api_key.is_active:
        return {"valid": False, "reason": "Key is revoked"}
    
    if api_key.expires_at and api_key.expires_at < datetime.utcnow():
        return {"valid": False, "reason": "Key has expired"}
    
    return {
        "valid": True,
        "key_id": str(api_key.id),
        "name": api_key.name,
        "permissions": api_key.permissions,
        "scopes": api_key.scopes
    }


# =============================================================================
# API Key Statistics
# =============================================================================

@router.get("/stats/overview")
async def get_api_key_stats(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get API key statistics."""
    # Total keys
    total_result = await db.execute(select(func.count(ApiKey.id)))
    total = total_result.scalar()
    
    # Active keys
    active_result = await db.execute(
        select(func.count(ApiKey.id)).where(ApiKey.is_active == True)
    )
    active = active_result.scalar()
    
    # Expired keys
    expired_result = await db.execute(
        select(func.count(ApiKey.id)).where(
            ApiKey.expires_at < datetime.utcnow()
        )
    )
    expired = expired_result.scalar()
    
    # Total usage
    usage_result = await db.execute(select(func.sum(ApiKey.usage_count)))
    total_usage = usage_result.scalar() or 0
    
    return {
        "stats": {
            "total_keys": total,
            "active_keys": active,
            "inactive_keys": total - active,
            "expired_keys": expired,
            "total_usage": total_usage
        }
    }


@router.get("/stats/usage")
async def get_api_key_usage_stats(
    top: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get top API keys by usage."""
    result = await db.execute(
        select(ApiKey)
        .order_by(ApiKey.usage_count.desc())
        .limit(top)
    )
    keys = result.scalars().all()
    
    return {
        "top_keys": [
            {
                "id": str(k.id),
                "name": k.name,
                "key_prefix": k.key_prefix,
                "usage_count": k.usage_count,
                "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None
            }
            for k in keys
        ]
    }
