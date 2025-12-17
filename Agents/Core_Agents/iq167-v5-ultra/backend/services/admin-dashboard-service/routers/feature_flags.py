"""
IQ-167 V5.0 ULTRA - Feature Flags Router

Feature flag management endpoints.
"""

import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from config import get_settings
from database import get_db
from models import FeatureFlag, AuditLog

router = APIRouter()
settings = get_settings()


# =============================================================================
# Schemas
# =============================================================================

class FeatureFlagCreate(BaseModel):
    """Feature flag creation schema."""
    key: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    is_enabled: bool = False
    enabled_for_users: Optional[List[str]] = None
    enabled_for_roles: Optional[List[str]] = None
    rollout_percentage: int = Field(default=100, ge=0, le=100)
    config: Optional[Dict] = None


class FeatureFlagUpdate(BaseModel):
    """Feature flag update schema."""
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    is_enabled: Optional[bool] = None
    enabled_for_users: Optional[List[str]] = None
    enabled_for_roles: Optional[List[str]] = None
    rollout_percentage: Optional[int] = Field(None, ge=0, le=100)
    config: Optional[Dict] = None


class FeatureFlagCheck(BaseModel):
    """Feature flag check request."""
    user_id: Optional[str] = None
    user_role: Optional[str] = None


# =============================================================================
# Feature Flag CRUD Endpoints
# =============================================================================

@router.get("")
async def list_feature_flags(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    is_enabled: Optional[bool] = None,
    search: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """List all feature flags."""
    query = select(FeatureFlag)
    
    if is_enabled is not None:
        query = query.where(FeatureFlag.is_enabled == is_enabled)
    if search:
        query = query.where(
            FeatureFlag.key.ilike(f"%{search}%") |
            FeatureFlag.name.ilike(f"%{search}%")
        )
    
    # Get total count
    count_result = await db.execute(
        select(func.count()).select_from(query.subquery())
    )
    total = count_result.scalar()
    
    # Apply pagination
    offset = (page - 1) * page_size
    query = query.order_by(FeatureFlag.key).offset(offset).limit(page_size)
    
    result = await db.execute(query)
    flags = result.scalars().all()
    
    return {
        "feature_flags": [
            {
                "id": str(f.id),
                "key": f.key,
                "name": f.name,
                "description": f.description,
                "is_enabled": f.is_enabled,
                "rollout_percentage": f.rollout_percentage,
                "enabled_for_users": f.enabled_for_users,
                "enabled_for_roles": f.enabled_for_roles,
                "updated_at": f.updated_at.isoformat()
            }
            for f in flags
        ],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "pages": (total + page_size - 1) // page_size
        }
    }


@router.post("")
async def create_feature_flag(
    flag_data: FeatureFlagCreate,
    created_by: str = Query(None, description="User ID creating the flag"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Create a new feature flag."""
    # Check if key exists
    existing = await db.execute(
        select(FeatureFlag).where(FeatureFlag.key == flag_data.key)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Feature flag key already exists")
    
    new_flag = FeatureFlag(
        id=str(uuid.uuid4()),
        key=flag_data.key,
        name=flag_data.name,
        description=flag_data.description,
        is_enabled=flag_data.is_enabled,
        enabled_for_users=flag_data.enabled_for_users,
        enabled_for_roles=flag_data.enabled_for_roles,
        rollout_percentage=flag_data.rollout_percentage,
        config=flag_data.config or {},
        updated_by=created_by
    )
    
    db.add(new_flag)
    await db.commit()
    await db.refresh(new_flag)
    
    return {
        "message": "Feature flag created successfully",
        "feature_flag": {
            "id": str(new_flag.id),
            "key": new_flag.key,
            "name": new_flag.name,
            "is_enabled": new_flag.is_enabled
        }
    }


@router.get("/{flag_key}")
async def get_feature_flag(
    flag_key: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get feature flag details."""
    result = await db.execute(
        select(FeatureFlag).where(FeatureFlag.key == flag_key)
    )
    flag = result.scalar_one_or_none()
    
    if not flag:
        raise HTTPException(status_code=404, detail="Feature flag not found")
    
    return {
        "feature_flag": {
            "id": str(flag.id),
            "key": flag.key,
            "name": flag.name,
            "description": flag.description,
            "is_enabled": flag.is_enabled,
            "enabled_for_users": flag.enabled_for_users,
            "enabled_for_roles": flag.enabled_for_roles,
            "rollout_percentage": flag.rollout_percentage,
            "config": flag.config,
            "updated_by": flag.updated_by,
            "created_at": flag.created_at.isoformat(),
            "updated_at": flag.updated_at.isoformat()
        }
    }


@router.put("/{flag_key}")
async def update_feature_flag(
    flag_key: str,
    update: FeatureFlagUpdate,
    updated_by: str = Query(None),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Update a feature flag."""
    result = await db.execute(
        select(FeatureFlag).where(FeatureFlag.key == flag_key)
    )
    flag = result.scalar_one_or_none()
    
    if not flag:
        raise HTTPException(status_code=404, detail="Feature flag not found")
    
    old_enabled = flag.is_enabled
    
    if update.name is not None:
        flag.name = update.name
    if update.description is not None:
        flag.description = update.description
    if update.is_enabled is not None:
        flag.is_enabled = update.is_enabled
    if update.enabled_for_users is not None:
        flag.enabled_for_users = update.enabled_for_users
    if update.enabled_for_roles is not None:
        flag.enabled_for_roles = update.enabled_for_roles
    if update.rollout_percentage is not None:
        flag.rollout_percentage = update.rollout_percentage
    if update.config is not None:
        flag.config = update.config
    
    flag.updated_by = updated_by
    
    # Create audit log if enabled state changed
    if update.is_enabled is not None and update.is_enabled != old_enabled:
        audit = AuditLog(
            id=str(uuid.uuid4()),
            event_type="config.feature_toggled",
            category="config",
            severity="info",
            actor_id=updated_by,
            actor_type="user",
            target_type="feature_flag",
            target_id=str(flag.id),
            target_name=flag.key,
            action="toggle",
            description=f"Feature '{flag.key}' {'enabled' if update.is_enabled else 'disabled'}",
            old_values={"is_enabled": old_enabled},
            new_values={"is_enabled": update.is_enabled},
            status="success"
        )
        db.add(audit)
    
    await db.commit()
    await db.refresh(flag)
    
    return {
        "message": "Feature flag updated successfully",
        "feature_flag": {
            "key": flag.key,
            "is_enabled": flag.is_enabled,
            "rollout_percentage": flag.rollout_percentage
        }
    }


@router.delete("/{flag_key}")
async def delete_feature_flag(
    flag_key: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, str]:
    """Delete a feature flag."""
    result = await db.execute(
        select(FeatureFlag).where(FeatureFlag.key == flag_key)
    )
    flag = result.scalar_one_or_none()
    
    if not flag:
        raise HTTPException(status_code=404, detail="Feature flag not found")
    
    await db.delete(flag)
    await db.commit()
    
    return {"message": "Feature flag deleted successfully"}


# =============================================================================
# Feature Flag Actions
# =============================================================================

@router.post("/{flag_key}/enable")
async def enable_feature_flag(
    flag_key: str,
    enabled_by: str = Query(None),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Enable a feature flag."""
    result = await db.execute(
        select(FeatureFlag).where(FeatureFlag.key == flag_key)
    )
    flag = result.scalar_one_or_none()
    
    if not flag:
        raise HTTPException(status_code=404, detail="Feature flag not found")
    
    flag.is_enabled = True
    flag.updated_by = enabled_by
    
    await db.commit()
    
    return {
        "message": f"Feature '{flag_key}' enabled",
        "is_enabled": True
    }


@router.post("/{flag_key}/disable")
async def disable_feature_flag(
    flag_key: str,
    disabled_by: str = Query(None),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Disable a feature flag."""
    result = await db.execute(
        select(FeatureFlag).where(FeatureFlag.key == flag_key)
    )
    flag = result.scalar_one_or_none()
    
    if not flag:
        raise HTTPException(status_code=404, detail="Feature flag not found")
    
    flag.is_enabled = False
    flag.updated_by = disabled_by
    
    await db.commit()
    
    return {
        "message": f"Feature '{flag_key}' disabled",
        "is_enabled": False
    }


@router.post("/{flag_key}/check")
async def check_feature_flag(
    flag_key: str,
    check: FeatureFlagCheck,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Check if a feature flag is enabled for a user."""
    result = await db.execute(
        select(FeatureFlag).where(FeatureFlag.key == flag_key)
    )
    flag = result.scalar_one_or_none()
    
    if not flag:
        return {"enabled": False, "reason": "Flag not found"}
    
    if not flag.is_enabled:
        return {"enabled": False, "reason": "Flag is disabled"}
    
    # Check user-specific targeting
    if flag.enabled_for_users and check.user_id:
        if check.user_id in flag.enabled_for_users:
            return {"enabled": True, "reason": "User is in enabled list"}
    
    # Check role-based targeting
    if flag.enabled_for_roles and check.user_role:
        if check.user_role in flag.enabled_for_roles:
            return {"enabled": True, "reason": "User role is in enabled list"}
    
    # Check rollout percentage
    if flag.rollout_percentage < 100:
        # Use user_id hash for consistent rollout
        if check.user_id:
            import hashlib
            hash_value = int(hashlib.md5(check.user_id.encode()).hexdigest(), 16) % 100
            if hash_value >= flag.rollout_percentage:
                return {"enabled": False, "reason": "Outside rollout percentage"}
    
    return {"enabled": True, "reason": "Flag is enabled"}


@router.post("/{flag_key}/rollout")
async def update_rollout_percentage(
    flag_key: str,
    percentage: int = Query(..., ge=0, le=100),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Update rollout percentage."""
    result = await db.execute(
        select(FeatureFlag).where(FeatureFlag.key == flag_key)
    )
    flag = result.scalar_one_or_none()
    
    if not flag:
        raise HTTPException(status_code=404, detail="Feature flag not found")
    
    flag.rollout_percentage = percentage
    
    await db.commit()
    
    return {
        "message": f"Rollout percentage updated to {percentage}%",
        "rollout_percentage": percentage
    }


# =============================================================================
# Bulk Operations
# =============================================================================

@router.get("/enabled")
async def list_enabled_flags(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """List all enabled feature flags."""
    result = await db.execute(
        select(FeatureFlag).where(FeatureFlag.is_enabled == True)
    )
    flags = result.scalars().all()
    
    return {
        "enabled_flags": [f.key for f in flags],
        "total": len(flags)
    }


@router.post("/bulk-toggle")
async def bulk_toggle_flags(
    flag_keys: List[str],
    enable: bool,
    updated_by: str = Query(None),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Enable or disable multiple flags at once."""
    result = await db.execute(
        select(FeatureFlag).where(FeatureFlag.key.in_(flag_keys))
    )
    flags = result.scalars().all()
    
    updated = []
    for flag in flags:
        flag.is_enabled = enable
        flag.updated_by = updated_by
        updated.append(flag.key)
    
    await db.commit()
    
    return {
        "message": f"{'Enabled' if enable else 'Disabled'} {len(updated)} flags",
        "updated": updated
    }


# =============================================================================
# Statistics
# =============================================================================

@router.get("/stats/summary")
async def get_feature_flag_stats(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get feature flag statistics."""
    # Total flags
    total_result = await db.execute(select(func.count(FeatureFlag.id)))
    total = total_result.scalar()
    
    # Enabled flags
    enabled_result = await db.execute(
        select(func.count(FeatureFlag.id)).where(FeatureFlag.is_enabled == True)
    )
    enabled = enabled_result.scalar()
    
    return {
        "stats": {
            "total_flags": total,
            "enabled_flags": enabled,
            "disabled_flags": total - enabled,
            "enabled_percentage": round((enabled / total * 100) if total > 0 else 0, 1)
        }
    }
