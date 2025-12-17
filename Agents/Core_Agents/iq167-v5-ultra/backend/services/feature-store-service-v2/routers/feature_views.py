"""
IQ-167 V5.0 ULTRA - Feature Store Service Feature Views Router

Endpoints for managing feature views that combine features for serving.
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
from models import FeatureView, FeatureViewSource, FeatureGroup
from config import get_settings, FEATURE_VIEW_TYPES, ENTITY_TYPES

router = APIRouter()
settings = get_settings()


# =============================================================================
# SCHEMAS
# =============================================================================

class FeatureViewSourceCreate(BaseModel):
    """Schema for feature view source."""
    feature_group_id: str
    feature_names: Optional[List[str]] = None  # None = all features
    feature_aliases: Optional[Dict[str, str]] = None


class FeatureViewCreate(BaseModel):
    """Schema for creating a feature view."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    view_type: str = Field(default="standard")
    entity_type: str = Field(..., description="Entity type for the view")
    entity_columns: Optional[List[str]] = None
    online: bool = True
    ttl_seconds: Optional[int] = None
    sources: List[FeatureViewSourceCreate] = Field(..., min_items=1)
    on_demand_transformations: Optional[List[Dict[str, Any]]] = None
    owner: Optional[str] = None
    team: Optional[str] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class FeatureViewUpdate(BaseModel):
    """Schema for updating a feature view."""
    description: Optional[str] = None
    online: Optional[bool] = None
    ttl_seconds: Optional[int] = None
    on_demand_transformations: Optional[List[Dict[str, Any]]] = None
    status: Optional[str] = None
    owner: Optional[str] = None
    team: Optional[str] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class FeatureViewResponse(BaseModel):
    """Schema for feature view response."""
    id: str
    name: str
    description: Optional[str]
    view_type: str
    entity_type: str
    entity_columns: List[str]
    online: bool
    ttl_seconds: Optional[int]
    feature_references: List[Dict[str, Any]]
    on_demand_transformations: List[Dict[str, Any]]
    version: int
    is_current: bool
    status: str
    owner: Optional[str]
    team: Optional[str]
    tags: List[str]
    metadata: Dict[str, Any]
    request_count: int
    last_accessed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class FeatureViewDetailResponse(FeatureViewResponse):
    """Detailed feature view response with sources."""
    sources: List[Dict[str, Any]]


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.post("", response_model=FeatureViewResponse, status_code=201)
async def create_feature_view(
    data: FeatureViewCreate,
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new feature view.
    
    Feature views combine features from multiple feature groups for serving.
    """
    # Validate view type
    if data.view_type not in FEATURE_VIEW_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid view type. Must be one of: {list(FEATURE_VIEW_TYPES.keys())}"
        )
    
    # Validate entity type
    if data.entity_type not in ENTITY_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid entity type. Must be one of: {list(ENTITY_TYPES.keys())}"
        )
    
    # Check for duplicate name
    result = await db.execute(
        select(FeatureView).where(FeatureView.name == data.name)
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Feature view with this name already exists")
    
    # Validate all feature groups exist
    feature_references = []
    for source in data.sources:
        try:
            fg_uuid = uuid.UUID(source.feature_group_id)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid feature group ID: {source.feature_group_id}")
        
        result = await db.execute(
            select(FeatureGroup).where(FeatureGroup.id == fg_uuid)
        )
        feature_group = result.scalar_one_or_none()
        if not feature_group:
            raise HTTPException(status_code=404, detail=f"Feature group not found: {source.feature_group_id}")
        
        # Check entity type compatibility
        if feature_group.entity_type != data.entity_type:
            raise HTTPException(
                status_code=400,
                detail=f"Feature group {feature_group.name} has entity type {feature_group.entity_type}, expected {data.entity_type}"
            )
        
        feature_references.append({
            "group_id": str(fg_uuid),
            "group_name": feature_group.name,
            "feature_names": source.feature_names,
            "feature_aliases": source.feature_aliases or {}
        })
    
    # Create feature view
    feature_view = FeatureView(
        name=data.name,
        description=data.description,
        view_type=data.view_type,
        entity_type=data.entity_type,
        entity_columns=data.entity_columns or [],
        online=data.online,
        ttl_seconds=data.ttl_seconds,
        feature_references=feature_references,
        on_demand_transformations=data.on_demand_transformations or [],
        owner=data.owner,
        team=data.team,
        tags=data.tags or [],
        metadata=data.metadata or {},
        status="created"
    )
    
    db.add(feature_view)
    await db.flush()
    
    # Create feature view sources
    for source in data.sources:
        fv_source = FeatureViewSource(
            feature_view_id=feature_view.id,
            feature_group_id=uuid.UUID(source.feature_group_id),
            feature_names=source.feature_names or [],
            feature_aliases=source.feature_aliases or {}
        )
        db.add(fv_source)
    
    await db.commit()
    await db.refresh(feature_view)
    
    return FeatureViewResponse(
        id=str(feature_view.id),
        name=feature_view.name,
        description=feature_view.description,
        view_type=feature_view.view_type,
        entity_type=feature_view.entity_type,
        entity_columns=feature_view.entity_columns,
        online=feature_view.online,
        ttl_seconds=feature_view.ttl_seconds,
        feature_references=feature_view.feature_references,
        on_demand_transformations=feature_view.on_demand_transformations,
        version=feature_view.version,
        is_current=feature_view.is_current,
        status=feature_view.status,
        owner=feature_view.owner,
        team=feature_view.team,
        tags=feature_view.tags,
        metadata=feature_view.metadata,
        request_count=feature_view.request_count,
        last_accessed_at=feature_view.last_accessed_at,
        created_at=feature_view.created_at,
        updated_at=feature_view.updated_at
    )


@router.get("", response_model=List[FeatureViewResponse])
async def list_feature_views(
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    view_type: Optional[str] = Query(None, description="Filter by view type"),
    online: Optional[bool] = Query(None, description="Filter by online status"),
    status: Optional[str] = Query(None, description="Filter by status"),
    search: Optional[str] = Query(None, description="Search in name and description"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List all feature views with optional filters."""
    query = select(FeatureView)
    
    conditions = []
    if entity_type:
        conditions.append(FeatureView.entity_type == entity_type)
    if view_type:
        conditions.append(FeatureView.view_type == view_type)
    if online is not None:
        conditions.append(FeatureView.online == online)
    if status:
        conditions.append(FeatureView.status == status)
    if search:
        conditions.append(
            or_(
                FeatureView.name.ilike(f"%{search}%"),
                FeatureView.description.ilike(f"%{search}%")
            )
        )
    
    if conditions:
        query = query.where(and_(*conditions))
    
    query = query.order_by(FeatureView.name).offset(skip).limit(limit)
    
    result = await db.execute(query)
    feature_views = result.scalars().all()
    
    return [
        FeatureViewResponse(
            id=str(fv.id),
            name=fv.name,
            description=fv.description,
            view_type=fv.view_type,
            entity_type=fv.entity_type,
            entity_columns=fv.entity_columns,
            online=fv.online,
            ttl_seconds=fv.ttl_seconds,
            feature_references=fv.feature_references,
            on_demand_transformations=fv.on_demand_transformations,
            version=fv.version,
            is_current=fv.is_current,
            status=fv.status,
            owner=fv.owner,
            team=fv.team,
            tags=fv.tags,
            metadata=fv.metadata,
            request_count=fv.request_count,
            last_accessed_at=fv.last_accessed_at,
            created_at=fv.created_at,
            updated_at=fv.updated_at
        )
        for fv in feature_views
    ]


@router.get("/types")
async def list_feature_view_types():
    """List all available feature view types."""
    return FEATURE_VIEW_TYPES


@router.get("/{feature_view_id}", response_model=FeatureViewDetailResponse)
async def get_feature_view(
    feature_view_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a feature view by ID with details."""
    try:
        fv_uuid = uuid.UUID(feature_view_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature view ID format")
    
    result = await db.execute(
        select(FeatureView)
        .options(selectinload(FeatureView.sources).selectinload(FeatureViewSource.feature_group))
        .where(FeatureView.id == fv_uuid)
    )
    feature_view = result.scalar_one_or_none()
    
    if not feature_view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    # Build sources list
    sources = [
        {
            "id": str(s.id),
            "feature_group_id": str(s.feature_group_id),
            "feature_group_name": s.feature_group.name if s.feature_group else None,
            "feature_names": s.feature_names,
            "feature_aliases": s.feature_aliases
        }
        for s in feature_view.sources
    ]
    
    return FeatureViewDetailResponse(
        id=str(feature_view.id),
        name=feature_view.name,
        description=feature_view.description,
        view_type=feature_view.view_type,
        entity_type=feature_view.entity_type,
        entity_columns=feature_view.entity_columns,
        online=feature_view.online,
        ttl_seconds=feature_view.ttl_seconds,
        feature_references=feature_view.feature_references,
        on_demand_transformations=feature_view.on_demand_transformations,
        version=feature_view.version,
        is_current=feature_view.is_current,
        status=feature_view.status,
        owner=feature_view.owner,
        team=feature_view.team,
        tags=feature_view.tags,
        metadata=feature_view.metadata,
        request_count=feature_view.request_count,
        last_accessed_at=feature_view.last_accessed_at,
        created_at=feature_view.created_at,
        updated_at=feature_view.updated_at,
        sources=sources
    )


@router.put("/{feature_view_id}", response_model=FeatureViewResponse)
async def update_feature_view(
    feature_view_id: str,
    data: FeatureViewUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a feature view."""
    try:
        fv_uuid = uuid.UUID(feature_view_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature view ID format")
    
    result = await db.execute(
        select(FeatureView).where(FeatureView.id == fv_uuid)
    )
    feature_view = result.scalar_one_or_none()
    
    if not feature_view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    # Update fields
    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(feature_view, field, value)
    
    await db.commit()
    await db.refresh(feature_view)
    
    return FeatureViewResponse(
        id=str(feature_view.id),
        name=feature_view.name,
        description=feature_view.description,
        view_type=feature_view.view_type,
        entity_type=feature_view.entity_type,
        entity_columns=feature_view.entity_columns,
        online=feature_view.online,
        ttl_seconds=feature_view.ttl_seconds,
        feature_references=feature_view.feature_references,
        on_demand_transformations=feature_view.on_demand_transformations,
        version=feature_view.version,
        is_current=feature_view.is_current,
        status=feature_view.status,
        owner=feature_view.owner,
        team=feature_view.team,
        tags=feature_view.tags,
        metadata=feature_view.metadata,
        request_count=feature_view.request_count,
        last_accessed_at=feature_view.last_accessed_at,
        created_at=feature_view.created_at,
        updated_at=feature_view.updated_at
    )


@router.delete("/{feature_view_id}", status_code=204)
async def delete_feature_view(
    feature_view_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a feature view."""
    try:
        fv_uuid = uuid.UUID(feature_view_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature view ID format")
    
    result = await db.execute(
        select(FeatureView).where(FeatureView.id == fv_uuid)
    )
    feature_view = result.scalar_one_or_none()
    
    if not feature_view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    await db.delete(feature_view)
    await db.commit()


@router.post("/{feature_view_id}/activate")
async def activate_feature_view(
    feature_view_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Activate a feature view for serving."""
    try:
        fv_uuid = uuid.UUID(feature_view_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature view ID format")
    
    result = await db.execute(
        select(FeatureView).where(FeatureView.id == fv_uuid)
    )
    feature_view = result.scalar_one_or_none()
    
    if not feature_view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    feature_view.status = "active"
    await db.commit()
    
    return {"message": "Feature view activated", "status": "active"}
