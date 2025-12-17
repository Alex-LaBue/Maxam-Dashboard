"""
IQ-167 V5.0 ULTRA - Feature Store Service
Feature Sets Router - Collections of features for specific use cases.
"""

from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, func, and_

from database import get_db
from models import FeatureSet, Feature, feature_set_features
from redis_client import redis_manager

router = APIRouter()


# ============================================================
# Schemas
# ============================================================

class FeatureSetCreate(BaseModel):
    """Schema for creating a feature set."""
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    entity_type: str = Field(..., description="Entity type")
    agent_type: Optional[str] = None
    feature_ids: Optional[List[UUID]] = []
    feature_names: Optional[List[str]] = []
    online_enabled: bool = True
    offline_enabled: bool = True
    ttl_seconds: Optional[int] = None
    owner: Optional[str] = None
    tags: Optional[List[str]] = []
    labels: Optional[Dict[str, str]] = {}


class FeatureSetUpdate(BaseModel):
    """Schema for updating a feature set."""
    name: Optional[str] = None
    description: Optional[str] = None
    online_enabled: Optional[bool] = None
    offline_enabled: Optional[bool] = None
    ttl_seconds: Optional[int] = None
    owner: Optional[str] = None
    tags: Optional[List[str]] = None
    labels: Optional[Dict[str, str]] = None
    is_active: Optional[bool] = None


class FeatureSetResponse(BaseModel):
    """Feature set response schema."""
    id: UUID
    name: str
    description: Optional[str]
    entity_type: str
    agent_type: Optional[str]
    feature_count: int
    online_enabled: bool
    offline_enabled: bool
    ttl_seconds: Optional[int]
    owner: Optional[str]
    tags: List[str]
    labels: Dict[str, str]
    is_active: bool
    version: int
    total_rows: Optional[int]
    last_updated_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class FeatureSetDetailResponse(FeatureSetResponse):
    """Detailed feature set response with features."""
    features: List[Dict[str, Any]]


# ============================================================
# Endpoints
# ============================================================

@router.post("", response_model=FeatureSetResponse, status_code=201)
async def create_feature_set(
    data: FeatureSetCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new feature set."""
    # Check for duplicate name
    existing = await db.execute(select(FeatureSet).where(FeatureSet.name == data.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"Feature set '{data.name}' already exists")
    
    # Resolve feature names to IDs
    feature_ids = set(data.feature_ids or [])
    
    if data.feature_names:
        for name in data.feature_names:
            result = await db.execute(select(Feature).where(Feature.name == name))
            feature = result.scalar_one_or_none()
            if feature:
                feature_ids.add(feature.id)
            else:
                raise HTTPException(status_code=404, detail=f"Feature '{name}' not found")
    
    # Validate features exist
    features = []
    for fid in feature_ids:
        result = await db.execute(select(Feature).where(Feature.id == fid))
        feature = result.scalar_one_or_none()
        if not feature:
            raise HTTPException(status_code=404, detail=f"Feature {fid} not found")
        features.append(feature)
    
    # Create feature set
    feature_set = FeatureSet(
        id=uuid4(),
        name=data.name,
        description=data.description,
        entity_type=data.entity_type,
        agent_type=data.agent_type,
        online_enabled=data.online_enabled,
        offline_enabled=data.offline_enabled,
        ttl_seconds=data.ttl_seconds,
        owner=data.owner,
        tags=data.tags or [],
        labels=data.labels or {},
        feature_count=len(features),
        version=1,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    feature_set.features = features
    
    db.add(feature_set)
    await db.commit()
    await db.refresh(feature_set)
    
    return _feature_set_to_response(feature_set)


@router.get("", response_model=List[FeatureSetResponse])
async def list_feature_sets(
    entity_type: Optional[str] = None,
    agent_type: Optional[str] = None,
    is_active: Optional[bool] = None,
    online_enabled: Optional[bool] = None,
    tags: Optional[List[str]] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List feature sets with filtering."""
    query = select(FeatureSet)
    
    if entity_type:
        query = query.where(FeatureSet.entity_type == entity_type)
    if agent_type:
        query = query.where(FeatureSet.agent_type == agent_type)
    if is_active is not None:
        query = query.where(FeatureSet.is_active == is_active)
    if online_enabled is not None:
        query = query.where(FeatureSet.online_enabled == online_enabled)
    if tags:
        query = query.where(FeatureSet.tags.contains(tags))
    
    query = query.order_by(FeatureSet.name).offset(skip).limit(limit)
    
    result = await db.execute(query)
    feature_sets = result.scalars().all()
    
    return [_feature_set_to_response(fs) for fs in feature_sets]


@router.get("/{feature_set_id}", response_model=FeatureSetDetailResponse)
async def get_feature_set(
    feature_set_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get feature set by ID with features."""
    result = await db.execute(select(FeatureSet).where(FeatureSet.id == feature_set_id))
    feature_set = result.scalar_one_or_none()
    
    if not feature_set:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    # Get features
    features = []
    for f in feature_set.features:
        features.append({
            "id": str(f.id),
            "name": f.name,
            "dtype": f.dtype,
            "description": f.description
        })
    
    response = _feature_set_to_response(feature_set)
    return FeatureSetDetailResponse(
        **response.model_dump(),
        features=features
    )


@router.get("/by-name/{name}")
async def get_feature_set_by_name(
    name: str,
    db: AsyncSession = Depends(get_db)
):
    """Get feature set by name."""
    result = await db.execute(select(FeatureSet).where(FeatureSet.name == name))
    feature_set = result.scalar_one_or_none()
    
    if not feature_set:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    return _feature_set_to_response(feature_set)


@router.put("/{feature_set_id}", response_model=FeatureSetResponse)
async def update_feature_set(
    feature_set_id: UUID,
    data: FeatureSetUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a feature set."""
    result = await db.execute(select(FeatureSet).where(FeatureSet.id == feature_set_id))
    feature_set = result.scalar_one_or_none()
    
    if not feature_set:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        if hasattr(feature_set, key):
            setattr(feature_set, key, value)
    
    feature_set.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(feature_set)
    
    # Invalidate cache
    await redis_manager.delete(f"feature_set:{feature_set_id}")
    
    return _feature_set_to_response(feature_set)


@router.delete("/{feature_set_id}", status_code=204)
async def delete_feature_set(
    feature_set_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Delete a feature set."""
    result = await db.execute(select(FeatureSet).where(FeatureSet.id == feature_set_id))
    feature_set = result.scalar_one_or_none()
    
    if not feature_set:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    await db.execute(delete(FeatureSet).where(FeatureSet.id == feature_set_id))
    await db.commit()
    
    # Clear cache
    await redis_manager.delete(f"feature_set:{feature_set_id}")


# ============================================================
# Feature Management
# ============================================================

@router.get("/{feature_set_id}/features")
async def get_feature_set_features(
    feature_set_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get all features in a feature set."""
    result = await db.execute(select(FeatureSet).where(FeatureSet.id == feature_set_id))
    feature_set = result.scalar_one_or_none()
    
    if not feature_set:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    features = []
    for f in feature_set.features:
        features.append({
            "id": str(f.id),
            "name": f.name,
            "dtype": f.dtype,
            "entity_type": f.entity_type,
            "description": f.description,
            "is_active": f.is_active,
            "is_deprecated": f.is_deprecated
        })
    
    return {
        "feature_set_id": str(feature_set_id),
        "feature_set_name": feature_set.name,
        "feature_count": len(features),
        "features": features
    }


@router.post("/{feature_set_id}/features")
async def add_features_to_set(
    feature_set_id: UUID,
    feature_ids: Optional[List[UUID]] = None,
    feature_names: Optional[List[str]] = None,
    db: AsyncSession = Depends(get_db)
):
    """Add features to a feature set."""
    result = await db.execute(select(FeatureSet).where(FeatureSet.id == feature_set_id))
    feature_set = result.scalar_one_or_none()
    
    if not feature_set:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    # Resolve names to IDs
    ids_to_add = set(feature_ids or [])
    
    if feature_names:
        for name in feature_names:
            fres = await db.execute(select(Feature).where(Feature.name == name))
            feature = fres.scalar_one_or_none()
            if feature:
                ids_to_add.add(feature.id)
            else:
                raise HTTPException(status_code=404, detail=f"Feature '{name}' not found")
    
    # Get existing feature IDs
    existing_ids = {f.id for f in feature_set.features}
    
    # Add new features
    added = []
    for fid in ids_to_add:
        if fid not in existing_ids:
            fres = await db.execute(select(Feature).where(Feature.id == fid))
            feature = fres.scalar_one_or_none()
            if feature:
                feature_set.features.append(feature)
                added.append(str(fid))
    
    feature_set.feature_count = len(feature_set.features)
    feature_set.updated_at = datetime.utcnow()
    feature_set.version += 1
    
    await db.commit()
    
    return {
        "message": f"Added {len(added)} features",
        "added_feature_ids": added,
        "total_features": feature_set.feature_count
    }


@router.delete("/{feature_set_id}/features/{feature_id}")
async def remove_feature_from_set(
    feature_set_id: UUID,
    feature_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Remove a feature from a feature set."""
    result = await db.execute(select(FeatureSet).where(FeatureSet.id == feature_set_id))
    feature_set = result.scalar_one_or_none()
    
    if not feature_set:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    # Find and remove feature
    feature_to_remove = None
    for f in feature_set.features:
        if f.id == feature_id:
            feature_to_remove = f
            break
    
    if not feature_to_remove:
        raise HTTPException(status_code=404, detail="Feature not in this set")
    
    feature_set.features.remove(feature_to_remove)
    feature_set.feature_count = len(feature_set.features)
    feature_set.updated_at = datetime.utcnow()
    feature_set.version += 1
    
    await db.commit()
    
    return {"message": "Feature removed", "total_features": feature_set.feature_count}


# ============================================================
# Schema Operations
# ============================================================

@router.get("/{feature_set_id}/schema")
async def get_feature_set_schema(
    feature_set_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get the schema definition for a feature set."""
    result = await db.execute(select(FeatureSet).where(FeatureSet.id == feature_set_id))
    feature_set = result.scalar_one_or_none()
    
    if not feature_set:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    schema = {}
    for f in feature_set.features:
        schema[f.name] = {
            "dtype": f.dtype,
            "nullable": True,
            "default": f.default_value
        }
    
    return {
        "feature_set_id": str(feature_set_id),
        "name": feature_set.name,
        "entity_type": feature_set.entity_type,
        "schema": schema
    }


# ============================================================
# Serving Configuration
# ============================================================

@router.get("/{feature_set_id}/serving-config")
async def get_serving_config(
    feature_set_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get serving configuration for a feature set."""
    result = await db.execute(select(FeatureSet).where(FeatureSet.id == feature_set_id))
    feature_set = result.scalar_one_or_none()
    
    if not feature_set:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    return {
        "feature_set_id": str(feature_set_id),
        "name": feature_set.name,
        "online_enabled": feature_set.online_enabled,
        "offline_enabled": feature_set.offline_enabled,
        "ttl_seconds": feature_set.ttl_seconds,
        "entity_type": feature_set.entity_type
    }


@router.put("/{feature_set_id}/serving-config")
async def update_serving_config(
    feature_set_id: UUID,
    online_enabled: Optional[bool] = None,
    offline_enabled: Optional[bool] = None,
    ttl_seconds: Optional[int] = None,
    db: AsyncSession = Depends(get_db)
):
    """Update serving configuration."""
    result = await db.execute(select(FeatureSet).where(FeatureSet.id == feature_set_id))
    feature_set = result.scalar_one_or_none()
    
    if not feature_set:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    if online_enabled is not None:
        feature_set.online_enabled = online_enabled
    if offline_enabled is not None:
        feature_set.offline_enabled = offline_enabled
    if ttl_seconds is not None:
        feature_set.ttl_seconds = ttl_seconds
    
    feature_set.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {
        "message": "Serving configuration updated",
        "online_enabled": feature_set.online_enabled,
        "offline_enabled": feature_set.offline_enabled,
        "ttl_seconds": feature_set.ttl_seconds
    }


# ============================================================
# Agent Feature Sets
# ============================================================

@router.get("/agents/{agent_type}/recommended")
async def get_recommended_feature_set(
    agent_type: str,
    db: AsyncSession = Depends(get_db)
):
    """Get recommended feature set for an agent type."""
    result = await db.execute(
        select(FeatureSet)
        .where(and_(FeatureSet.agent_type == agent_type, FeatureSet.is_active == True))
        .order_by(FeatureSet.feature_count.desc())
        .limit(1)
    )
    feature_set = result.scalar_one_or_none()
    
    if not feature_set:
        return {"message": f"No feature set found for agent type: {agent_type}"}
    
    return _feature_set_to_response(feature_set)


# ============================================================
# Helper Functions
# ============================================================

def _feature_set_to_response(fs: FeatureSet) -> FeatureSetResponse:
    """Convert FeatureSet model to response."""
    return FeatureSetResponse(
        id=fs.id,
        name=fs.name,
        description=fs.description,
        entity_type=fs.entity_type,
        agent_type=fs.agent_type,
        feature_count=fs.feature_count,
        online_enabled=fs.online_enabled,
        offline_enabled=fs.offline_enabled,
        ttl_seconds=fs.ttl_seconds,
        owner=fs.owner,
        tags=fs.tags or [],
        labels=fs.labels or {},
        is_active=fs.is_active,
        version=fs.version,
        total_rows=fs.total_rows,
        last_updated_at=fs.last_updated_at,
        created_at=fs.created_at,
        updated_at=fs.updated_at
    )
