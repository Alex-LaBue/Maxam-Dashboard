"""
IQ-167 V5.0 ULTRA - Admin Service Feature Flag Endpoints
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, and_

from src.models import FeatureFlag

router = APIRouter()


# ==================== Request/Response Models ====================

class FeatureFlagCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    display_name: Optional[str] = None
    description: Optional[str] = None
    is_enabled: bool = False
    enabled_for_users: List[str] = []
    enabled_for_roles: List[str] = []
    enabled_percentage: int = Field(default=0, ge=0, le=100)
    conditions: Dict[str, Any] = {}
    category: Optional[str] = None
    tags: List[str] = []
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None


class FeatureFlagUpdate(BaseModel):
    display_name: Optional[str] = None
    description: Optional[str] = None
    is_enabled: Optional[bool] = None
    enabled_for_users: Optional[List[str]] = None
    enabled_for_roles: Optional[List[str]] = None
    enabled_percentage: Optional[int] = Field(default=None, ge=0, le=100)
    conditions: Optional[Dict[str, Any]] = None
    category: Optional[str] = None
    tags: Optional[List[str]] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None


# ==================== Endpoints ====================

@router.get("")
async def list_feature_flags(
    request: Request,
    category: Optional[str] = None,
    is_enabled: Optional[bool] = None
):
    """List all feature flags."""
    async with request.app.state.db_session_factory() as session:
        query = select(FeatureFlag)
        
        conditions = []
        if category:
            conditions.append(FeatureFlag.category == category)
        if is_enabled is not None:
            conditions.append(FeatureFlag.is_enabled == is_enabled)
        
        if conditions:
            query = query.where(and_(*conditions))
        
        query = query.order_by(FeatureFlag.category, FeatureFlag.name)
        
        result = await session.execute(query)
        flags = result.scalars().all()
        
        return {
            "items": [_serialize_flag(f) for f in flags],
            "total": len(flags)
        }


@router.post("")
async def create_feature_flag(
    flag: FeatureFlagCreate,
    request: Request
):
    """Create a new feature flag."""
    user_id = getattr(request.state, 'user_id', None)
    
    async with request.app.state.db_session_factory() as session:
        # Check for existing
        existing = await session.execute(
            select(FeatureFlag).where(FeatureFlag.name == flag.name)
        )
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=400, detail=f"Feature flag '{flag.name}' already exists")
        
        feature_flag = FeatureFlag(
            name=flag.name,
            display_name=flag.display_name or flag.name.replace("_", " ").title(),
            description=flag.description,
            is_enabled=flag.is_enabled,
            enabled_for_users=flag.enabled_for_users,
            enabled_for_roles=flag.enabled_for_roles,
            enabled_percentage=flag.enabled_percentage,
            conditions=flag.conditions,
            category=flag.category,
            tags=flag.tags,
            starts_at=flag.starts_at,
            ends_at=flag.ends_at,
            updated_by=user_id
        )
        session.add(feature_flag)
        await session.commit()
        await session.refresh(feature_flag)
        
        # Update Redis cache
        await request.app.state.redis.set_feature_flag(
            feature_flag.name,
            feature_flag.is_enabled,
            {"percentage": feature_flag.enabled_percentage}
        )
        
        return _serialize_flag(feature_flag)


@router.get("/{flag_id}")
async def get_feature_flag(
    flag_id: str,
    request: Request
):
    """Get a specific feature flag."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(FeatureFlag).where(FeatureFlag.id == flag_id)
        )
        flag = result.scalar_one_or_none()
        
        if not flag:
            raise HTTPException(status_code=404, detail="Feature flag not found")
        
        return _serialize_flag(flag)


@router.get("/by-name/{name}")
async def get_feature_flag_by_name(
    name: str,
    request: Request
):
    """Get a feature flag by name."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(FeatureFlag).where(FeatureFlag.name == name)
        )
        flag = result.scalar_one_or_none()
        
        if not flag:
            raise HTTPException(status_code=404, detail="Feature flag not found")
        
        return _serialize_flag(flag)


@router.put("/{flag_id}")
async def update_feature_flag(
    flag_id: str,
    update: FeatureFlagUpdate,
    request: Request
):
    """Update a feature flag."""
    user_id = getattr(request.state, 'user_id', None)
    
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(FeatureFlag).where(FeatureFlag.id == flag_id)
        )
        flag = result.scalar_one_or_none()
        
        if not flag:
            raise HTTPException(status_code=404, detail="Feature flag not found")
        
        update_data = update.model_dump(exclude_none=True)
        for field, value in update_data.items():
            if hasattr(flag, field):
                setattr(flag, field, value)
        
        flag.updated_at = datetime.utcnow()
        flag.updated_by = user_id
        
        await session.commit()
        await session.refresh(flag)
        
        # Update Redis cache
        await request.app.state.redis.set_feature_flag(
            flag.name,
            flag.is_enabled,
            {"percentage": flag.enabled_percentage}
        )
        
        return _serialize_flag(flag)


@router.delete("/{flag_id}")
async def delete_feature_flag(
    flag_id: str,
    request: Request
):
    """Delete a feature flag."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(FeatureFlag).where(FeatureFlag.id == flag_id)
        )
        flag = result.scalar_one_or_none()
        
        if not flag:
            raise HTTPException(status_code=404, detail="Feature flag not found")
        
        flag_name = flag.name
        await session.delete(flag)
        await session.commit()
        
        return {"message": f"Feature flag '{flag_name}' deleted"}


@router.post("/{flag_id}/enable")
async def enable_feature_flag(
    flag_id: str,
    request: Request
):
    """Enable a feature flag."""
    return await _set_flag_enabled(flag_id, True, request)


@router.post("/{flag_id}/disable")
async def disable_feature_flag(
    flag_id: str,
    request: Request
):
    """Disable a feature flag."""
    return await _set_flag_enabled(flag_id, False, request)


async def _set_flag_enabled(flag_id: str, enabled: bool, request: Request):
    """Helper to enable/disable feature flag."""
    user_id = getattr(request.state, 'user_id', None)
    
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(FeatureFlag).where(FeatureFlag.id == flag_id)
        )
        flag = result.scalar_one_or_none()
        
        if not flag:
            raise HTTPException(status_code=404, detail="Feature flag not found")
        
        flag.is_enabled = enabled
        flag.updated_at = datetime.utcnow()
        flag.updated_by = user_id
        
        await session.commit()
        
        # Update Redis cache
        await request.app.state.redis.set_feature_flag(
            flag.name,
            enabled,
            {"percentage": flag.enabled_percentage}
        )
        
        return {
            "message": f"Feature flag {'enabled' if enabled else 'disabled'}",
            "flag_id": flag_id,
            "name": flag.name,
            "is_enabled": enabled
        }


@router.get("/check/{flag_name}")
async def check_feature_flag(
    flag_name: str,
    request: Request,
    user_id: Optional[str] = None,
    user_role: Optional[str] = None
):
    """Check if a feature flag is enabled for a user."""
    # Check Redis cache first
    cached = await request.app.state.redis.get_feature_flag(flag_name)
    
    if cached:
        is_enabled = cached.get("enabled", False)
    else:
        # Fetch from database
        async with request.app.state.db_session_factory() as session:
            result = await session.execute(
                select(FeatureFlag).where(FeatureFlag.name == flag_name)
            )
            flag = result.scalar_one_or_none()
            
            if not flag:
                return {"flag": flag_name, "is_enabled": False, "reason": "not_found"}
            
            is_enabled = flag.is_enabled
            
            # Check time constraints
            now = datetime.utcnow()
            if flag.starts_at and now < flag.starts_at:
                is_enabled = False
            if flag.ends_at and now > flag.ends_at:
                is_enabled = False
            
            # Check user-specific targeting
            if user_id and flag.enabled_for_users:
                if user_id in flag.enabled_for_users:
                    is_enabled = True
            
            # Check role-specific targeting
            if user_role and flag.enabled_for_roles:
                if user_role in flag.enabled_for_roles:
                    is_enabled = True
    
    return {
        "flag": flag_name,
        "is_enabled": is_enabled,
        "user_id": user_id,
        "user_role": user_role
    }


@router.get("/categories")
async def list_categories(request: Request):
    """List all feature flag categories."""
    async with request.app.state.db_session_factory() as session:
        from sqlalchemy import distinct
        
        result = await session.execute(
            select(distinct(FeatureFlag.category)).where(FeatureFlag.category.isnot(None))
        )
        categories = [row[0] for row in result.all()]
        
        return {"categories": categories}


def _serialize_flag(flag: FeatureFlag) -> Dict[str, Any]:
    """Serialize feature flag for API response."""
    return {
        "id": str(flag.id),
        "name": flag.name,
        "display_name": flag.display_name,
        "description": flag.description,
        "is_enabled": flag.is_enabled,
        "enabled_for_users": flag.enabled_for_users,
        "enabled_for_roles": flag.enabled_for_roles,
        "enabled_percentage": flag.enabled_percentage,
        "conditions": flag.conditions,
        "category": flag.category,
        "tags": flag.tags,
        "starts_at": flag.starts_at.isoformat() if flag.starts_at else None,
        "ends_at": flag.ends_at.isoformat() if flag.ends_at else None,
        "created_at": flag.created_at.isoformat(),
        "updated_at": flag.updated_at.isoformat() if flag.updated_at else None
    }
