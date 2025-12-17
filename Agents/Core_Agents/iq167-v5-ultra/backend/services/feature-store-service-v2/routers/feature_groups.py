"""
IQ-167 V5.0 ULTRA - Feature Store Service Feature Groups Router

Endpoints for managing feature groups.
"""

import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field

from database import get_db
from redis_client import get_redis, FeatureStoreRedisClient
from models import FeatureGroup, Feature, DataSource
from config import get_settings, FEATURE_GROUP_TYPES, ENTITY_TYPES

router = APIRouter()
settings = get_settings()


# =============================================================================
# SCHEMAS
# =============================================================================

class FeatureGroupCreate(BaseModel):
    """Schema for creating a feature group."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    group_type: str = Field(default="batch", description="Type of feature group")
    entity_type: str = Field(..., description="Entity type for features")
    entity_columns: Optional[List[str]] = None
    data_source_id: Optional[str] = None
    source_query: Optional[str] = None
    event_timestamp_column: Optional[str] = None
    created_timestamp_column: Optional[str] = None
    ttl_seconds: Optional[int] = None
    online_enabled: bool = True
    offline_enabled: bool = True
    owner: Optional[str] = None
    team: Optional[str] = None
    tags: Optional[List[str]] = None
    labels: Optional[Dict[str, str]] = None
    metadata: Optional[Dict[str, Any]] = None


class FeatureGroupUpdate(BaseModel):
    """Schema for updating a feature group."""
    description: Optional[str] = None
    source_query: Optional[str] = None
    event_timestamp_column: Optional[str] = None
    created_timestamp_column: Optional[str] = None
    ttl_seconds: Optional[int] = None
    online_enabled: Optional[bool] = None
    offline_enabled: Optional[bool] = None
    status: Optional[str] = None
    owner: Optional[str] = None
    team: Optional[str] = None
    tags: Optional[List[str]] = None
    labels: Optional[Dict[str, str]] = None
    metadata: Optional[Dict[str, Any]] = None


class FeatureGroupResponse(BaseModel):
    """Schema for feature group response."""
    id: str
    name: str
    description: Optional[str]
    group_type: str
    entity_type: str
    entity_columns: List[str]
    data_source_id: Optional[str]
    source_query: Optional[str]
    event_timestamp_column: Optional[str]
    created_timestamp_column: Optional[str]
    ttl_seconds: Optional[int]
    online_enabled: bool
    offline_enabled: bool
    version: int
    is_current: bool
    status: str
    owner: Optional[str]
    team: Optional[str]
    tags: List[str]
    labels: Dict[str, str]
    metadata: Dict[str, Any]
    feature_count: int
    last_materialized_at: Optional[datetime]
    materialization_count: int
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class FeatureGroupDetailResponse(FeatureGroupResponse):
    """Schema for detailed feature group response."""
    features: List[Dict[str, Any]]
    data_source: Optional[Dict[str, Any]]


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.post("", response_model=FeatureGroupResponse, status_code=201)
async def create_feature_group(
    data: FeatureGroupCreate,
    db: AsyncSession = Depends(get_db),
    redis: FeatureStoreRedisClient = Depends(get_redis)
):
    """
    Create a new feature group.
    
    Feature groups are logical collections of related features.
    """
    # Validate group type
    if data.group_type not in FEATURE_GROUP_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid group type. Must be one of: {list(FEATURE_GROUP_TYPES.keys())}"
        )
    
    # Validate entity type
    if data.entity_type not in ENTITY_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid entity type. Must be one of: {list(ENTITY_TYPES.keys())}"
        )
    
    # Check for duplicate name
    result = await db.execute(
        select(FeatureGroup).where(FeatureGroup.name == data.name)
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Feature group with this name already exists")
    
    # Check limits
    result = await db.execute(select(func.count(FeatureGroup.id)))
    count = result.scalar()
    if count >= settings.MAX_FEATURE_GROUPS:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum number of feature groups ({settings.MAX_FEATURE_GROUPS}) reached"
        )
    
    # Validate data source if provided
    data_source_uuid = None
    if data.data_source_id:
        try:
            data_source_uuid = uuid.UUID(data.data_source_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid data source ID format")
        
        result = await db.execute(
            select(DataSource).where(DataSource.id == data_source_uuid)
        )
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Data source not found")
    
    # Create feature group
    feature_group = FeatureGroup(
        name=data.name,
        description=data.description,
        group_type=data.group_type,
        entity_type=data.entity_type,
        entity_columns=data.entity_columns or [],
        data_source_id=data_source_uuid,
        source_query=data.source_query,
        event_timestamp_column=data.event_timestamp_column,
        created_timestamp_column=data.created_timestamp_column,
        ttl_seconds=data.ttl_seconds,
        online_enabled=data.online_enabled,
        offline_enabled=data.offline_enabled,
        owner=data.owner,
        team=data.team,
        tags=data.tags or [],
        labels=data.labels or {},
        metadata=data.metadata or {},
        status="created"
    )
    
    db.add(feature_group)
    await db.commit()
    await db.refresh(feature_group)
    
    # Register in Redis for quick lookup
    await redis.register_feature_group(
        str(feature_group.id),
        {
            "name": feature_group.name,
            "entity_type": feature_group.entity_type,
            "group_type": feature_group.group_type,
            "online_enabled": feature_group.online_enabled
        }
    )
    
    return FeatureGroupResponse(
        id=str(feature_group.id),
        name=feature_group.name,
        description=feature_group.description,
        group_type=feature_group.group_type,
        entity_type=feature_group.entity_type,
        entity_columns=feature_group.entity_columns,
        data_source_id=str(feature_group.data_source_id) if feature_group.data_source_id else None,
        source_query=feature_group.source_query,
        event_timestamp_column=feature_group.event_timestamp_column,
        created_timestamp_column=feature_group.created_timestamp_column,
        ttl_seconds=feature_group.ttl_seconds,
        online_enabled=feature_group.online_enabled,
        offline_enabled=feature_group.offline_enabled,
        version=feature_group.version,
        is_current=feature_group.is_current,
        status=feature_group.status,
        owner=feature_group.owner,
        team=feature_group.team,
        tags=feature_group.tags,
        labels=feature_group.labels,
        metadata=feature_group.metadata,
        feature_count=feature_group.feature_count,
        last_materialized_at=feature_group.last_materialized_at,
        materialization_count=feature_group.materialization_count,
        created_at=feature_group.created_at,
        updated_at=feature_group.updated_at
    )


@router.get("", response_model=List[FeatureGroupResponse])
async def list_feature_groups(
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    group_type: Optional[str] = Query(None, description="Filter by group type"),
    status: Optional[str] = Query(None, description="Filter by status"),
    online_enabled: Optional[bool] = Query(None, description="Filter by online enabled"),
    owner: Optional[str] = Query(None, description="Filter by owner"),
    team: Optional[str] = Query(None, description="Filter by team"),
    search: Optional[str] = Query(None, description="Search in name and description"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List all feature groups with optional filters."""
    query = select(FeatureGroup)
    
    # Apply filters
    conditions = []
    if entity_type:
        conditions.append(FeatureGroup.entity_type == entity_type)
    if group_type:
        conditions.append(FeatureGroup.group_type == group_type)
    if status:
        conditions.append(FeatureGroup.status == status)
    if online_enabled is not None:
        conditions.append(FeatureGroup.online_enabled == online_enabled)
    if owner:
        conditions.append(FeatureGroup.owner == owner)
    if team:
        conditions.append(FeatureGroup.team == team)
    if search:
        conditions.append(
            or_(
                FeatureGroup.name.ilike(f"%{search}%"),
                FeatureGroup.description.ilike(f"%{search}%")
            )
        )
    
    if conditions:
        query = query.where(and_(*conditions))
    
    query = query.order_by(FeatureGroup.name).offset(skip).limit(limit)
    
    result = await db.execute(query)
    feature_groups = result.scalars().all()
    
    return [
        FeatureGroupResponse(
            id=str(fg.id),
            name=fg.name,
            description=fg.description,
            group_type=fg.group_type,
            entity_type=fg.entity_type,
            entity_columns=fg.entity_columns,
            data_source_id=str(fg.data_source_id) if fg.data_source_id else None,
            source_query=fg.source_query,
            event_timestamp_column=fg.event_timestamp_column,
            created_timestamp_column=fg.created_timestamp_column,
            ttl_seconds=fg.ttl_seconds,
            online_enabled=fg.online_enabled,
            offline_enabled=fg.offline_enabled,
            version=fg.version,
            is_current=fg.is_current,
            status=fg.status,
            owner=fg.owner,
            team=fg.team,
            tags=fg.tags,
            labels=fg.labels,
            metadata=fg.metadata,
            feature_count=fg.feature_count,
            last_materialized_at=fg.last_materialized_at,
            materialization_count=fg.materialization_count,
            created_at=fg.created_at,
            updated_at=fg.updated_at
        )
        for fg in feature_groups
    ]


@router.get("/types")
async def list_feature_group_types():
    """List all available feature group types."""
    return FEATURE_GROUP_TYPES


@router.get("/entity-types")
async def list_entity_types():
    """List all available entity types."""
    return ENTITY_TYPES


@router.get("/{feature_group_id}", response_model=FeatureGroupDetailResponse)
async def get_feature_group(
    feature_group_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a feature group by ID with details."""
    try:
        fg_uuid = uuid.UUID(feature_group_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature group ID format")
    
    result = await db.execute(
        select(FeatureGroup)
        .options(selectinload(FeatureGroup.features))
        .options(selectinload(FeatureGroup.data_source))
        .where(FeatureGroup.id == fg_uuid)
    )
    feature_group = result.scalar_one_or_none()
    
    if not feature_group:
        raise HTTPException(status_code=404, detail="Feature group not found")
    
    # Build features list
    features = [
        {
            "id": str(f.id),
            "name": f.name,
            "description": f.description,
            "value_type": f.value_type,
            "is_current": f.is_current
        }
        for f in feature_group.features
    ]
    
    # Build data source info
    data_source = None
    if feature_group.data_source:
        data_source = {
            "id": str(feature_group.data_source.id),
            "name": feature_group.data_source.name,
            "source_type": feature_group.data_source.source_type
        }
    
    return FeatureGroupDetailResponse(
        id=str(feature_group.id),
        name=feature_group.name,
        description=feature_group.description,
        group_type=feature_group.group_type,
        entity_type=feature_group.entity_type,
        entity_columns=feature_group.entity_columns,
        data_source_id=str(feature_group.data_source_id) if feature_group.data_source_id else None,
        source_query=feature_group.source_query,
        event_timestamp_column=feature_group.event_timestamp_column,
        created_timestamp_column=feature_group.created_timestamp_column,
        ttl_seconds=feature_group.ttl_seconds,
        online_enabled=feature_group.online_enabled,
        offline_enabled=feature_group.offline_enabled,
        version=feature_group.version,
        is_current=feature_group.is_current,
        status=feature_group.status,
        owner=feature_group.owner,
        team=feature_group.team,
        tags=feature_group.tags,
        labels=feature_group.labels,
        metadata=feature_group.metadata,
        feature_count=feature_group.feature_count,
        last_materialized_at=feature_group.last_materialized_at,
        materialization_count=feature_group.materialization_count,
        created_at=feature_group.created_at,
        updated_at=feature_group.updated_at,
        features=features,
        data_source=data_source
    )


@router.put("/{feature_group_id}", response_model=FeatureGroupResponse)
async def update_feature_group(
    feature_group_id: str,
    data: FeatureGroupUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a feature group."""
    try:
        fg_uuid = uuid.UUID(feature_group_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature group ID format")
    
    result = await db.execute(
        select(FeatureGroup).where(FeatureGroup.id == fg_uuid)
    )
    feature_group = result.scalar_one_or_none()
    
    if not feature_group:
        raise HTTPException(status_code=404, detail="Feature group not found")
    
    # Validate status if provided
    valid_statuses = ["created", "active", "deprecated", "archived"]
    if data.status and data.status not in valid_statuses:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status. Must be one of: {valid_statuses}"
        )
    
    # Update fields
    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(feature_group, field, value)
    
    await db.commit()
    await db.refresh(feature_group)
    
    return FeatureGroupResponse(
        id=str(feature_group.id),
        name=feature_group.name,
        description=feature_group.description,
        group_type=feature_group.group_type,
        entity_type=feature_group.entity_type,
        entity_columns=feature_group.entity_columns,
        data_source_id=str(feature_group.data_source_id) if feature_group.data_source_id else None,
        source_query=feature_group.source_query,
        event_timestamp_column=feature_group.event_timestamp_column,
        created_timestamp_column=feature_group.created_timestamp_column,
        ttl_seconds=feature_group.ttl_seconds,
        online_enabled=feature_group.online_enabled,
        offline_enabled=feature_group.offline_enabled,
        version=feature_group.version,
        is_current=feature_group.is_current,
        status=feature_group.status,
        owner=feature_group.owner,
        team=feature_group.team,
        tags=feature_group.tags,
        labels=feature_group.labels,
        metadata=feature_group.metadata,
        feature_count=feature_group.feature_count,
        last_materialized_at=feature_group.last_materialized_at,
        materialization_count=feature_group.materialization_count,
        created_at=feature_group.created_at,
        updated_at=feature_group.updated_at
    )


@router.delete("/{feature_group_id}", status_code=204)
async def delete_feature_group(
    feature_group_id: str,
    force: bool = Query(False, description="Force delete even with features"),
    db: AsyncSession = Depends(get_db)
):
    """Delete a feature group."""
    try:
        fg_uuid = uuid.UUID(feature_group_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature group ID format")
    
    result = await db.execute(
        select(FeatureGroup).options(selectinload(FeatureGroup.features)).where(FeatureGroup.id == fg_uuid)
    )
    feature_group = result.scalar_one_or_none()
    
    if not feature_group:
        raise HTTPException(status_code=404, detail="Feature group not found")
    
    # Check for features
    if feature_group.features and not force:
        raise HTTPException(
            status_code=400,
            detail=f"Feature group has {len(feature_group.features)} feature(s). Use force=true to delete anyway."
        )
    
    await db.delete(feature_group)
    await db.commit()


@router.post("/{feature_group_id}/activate")
async def activate_feature_group(
    feature_group_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Activate a feature group."""
    try:
        fg_uuid = uuid.UUID(feature_group_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature group ID format")
    
    result = await db.execute(
        select(FeatureGroup).where(FeatureGroup.id == fg_uuid)
    )
    feature_group = result.scalar_one_or_none()
    
    if not feature_group:
        raise HTTPException(status_code=404, detail="Feature group not found")
    
    if feature_group.status == "archived":
        raise HTTPException(status_code=400, detail="Cannot activate archived feature group")
    
    feature_group.status = "active"
    await db.commit()
    
    return {"message": "Feature group activated", "status": "active"}


@router.post("/{feature_group_id}/deprecate")
async def deprecate_feature_group(
    feature_group_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Deprecate a feature group."""
    try:
        fg_uuid = uuid.UUID(feature_group_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature group ID format")
    
    result = await db.execute(
        select(FeatureGroup).where(FeatureGroup.id == fg_uuid)
    )
    feature_group = result.scalar_one_or_none()
    
    if not feature_group:
        raise HTTPException(status_code=404, detail="Feature group not found")
    
    feature_group.status = "deprecated"
    await db.commit()
    
    return {"message": "Feature group deprecated", "status": "deprecated"}


@router.get("/{feature_group_id}/stats")
async def get_feature_group_stats(
    feature_group_id: str,
    db: AsyncSession = Depends(get_db),
    redis: FeatureStoreRedisClient = Depends(get_redis)
):
    """Get statistics for a feature group."""
    try:
        fg_uuid = uuid.UUID(feature_group_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature group ID format")
    
    result = await db.execute(
        select(FeatureGroup).options(selectinload(FeatureGroup.features)).where(FeatureGroup.id == fg_uuid)
    )
    feature_group = result.scalar_one_or_none()
    
    if not feature_group:
        raise HTTPException(status_code=404, detail="Feature group not found")
    
    # Get Redis stats if online enabled
    redis_stats = None
    if feature_group.online_enabled:
        redis_stats = await redis.get_feature_group(feature_group_id)
    
    return {
        "feature_group_id": feature_group_id,
        "name": feature_group.name,
        "feature_count": feature_group.feature_count,
        "materialization_count": feature_group.materialization_count,
        "last_materialized_at": feature_group.last_materialized_at.isoformat() if feature_group.last_materialized_at else None,
        "features_by_type": {},  # Would aggregate feature types
        "online_store": redis_stats,
        "timestamp": datetime.utcnow().isoformat()
    }
