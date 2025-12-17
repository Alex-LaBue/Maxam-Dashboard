"""
IQ-167 V5.0 ULTRA - Feature Store Service
Feature Views Router - Views with transformations for serving.
"""

from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, and_

from database import get_db
from models import FeatureView, FeatureSet

router = APIRouter()


# ============================================================
# Schemas
# ============================================================

class TransformationConfig(BaseModel):
    """Transformation configuration."""
    name: str
    type: str  # normalize, encode, aggregate, custom
    params: Dict[str, Any] = {}


class FeatureViewCreate(BaseModel):
    """Schema for creating a feature view."""
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    feature_set_id: UUID
    entity_columns: List[str] = Field(..., min_items=1)
    timestamp_column: Optional[str] = None
    selected_features: Optional[List[str]] = None
    transformations: Optional[List[TransformationConfig]] = []
    online_enabled: bool = True
    offline_enabled: bool = True
    batch_source_config: Optional[Dict[str, Any]] = None
    stream_source_config: Optional[Dict[str, Any]] = None
    materialize_online: bool = True
    materialization_interval_seconds: Optional[int] = None
    owner: Optional[str] = None
    tags: Optional[List[str]] = []


class FeatureViewUpdate(BaseModel):
    """Schema for updating a feature view."""
    name: Optional[str] = None
    description: Optional[str] = None
    selected_features: Optional[List[str]] = None
    transformations: Optional[List[TransformationConfig]] = None
    online_enabled: Optional[bool] = None
    offline_enabled: Optional[bool] = None
    materialize_online: Optional[bool] = None
    materialization_interval_seconds: Optional[int] = None
    owner: Optional[str] = None
    tags: Optional[List[str]] = None
    is_active: Optional[bool] = None


class FeatureViewResponse(BaseModel):
    """Feature view response schema."""
    id: UUID
    name: str
    description: Optional[str]
    feature_set_id: UUID
    feature_set_name: Optional[str]
    entity_columns: List[str]
    timestamp_column: Optional[str]
    selected_features: Optional[List[str]]
    transformations: Optional[List[Dict[str, Any]]]
    online_enabled: bool
    offline_enabled: bool
    materialize_online: bool
    materialization_interval_seconds: Optional[int]
    last_materialized_at: Optional[datetime]
    owner: Optional[str]
    tags: List[str]
    is_active: bool
    version: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ============================================================
# Endpoints
# ============================================================

@router.post("", response_model=FeatureViewResponse, status_code=201)
async def create_feature_view(
    data: FeatureViewCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new feature view."""
    # Check feature set exists
    fs_result = await db.execute(select(FeatureSet).where(FeatureSet.id == data.feature_set_id))
    feature_set = fs_result.scalar_one_or_none()
    
    if not feature_set:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    # Check for duplicate name
    existing = await db.execute(select(FeatureView).where(FeatureView.name == data.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"Feature view '{data.name}' already exists")
    
    feature_view = FeatureView(
        id=uuid4(),
        name=data.name,
        description=data.description,
        feature_set_id=data.feature_set_id,
        entity_columns=data.entity_columns,
        timestamp_column=data.timestamp_column,
        selected_features=data.selected_features,
        transformations=[t.model_dump() for t in data.transformations] if data.transformations else [],
        online_enabled=data.online_enabled,
        offline_enabled=data.offline_enabled,
        batch_source_config=data.batch_source_config,
        stream_source_config=data.stream_source_config,
        materialize_online=data.materialize_online,
        materialization_interval_seconds=data.materialization_interval_seconds,
        owner=data.owner,
        tags=data.tags or [],
        version=1,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(feature_view)
    await db.commit()
    await db.refresh(feature_view)
    
    return _feature_view_to_response(feature_view, feature_set.name)


@router.get("", response_model=List[FeatureViewResponse])
async def list_feature_views(
    feature_set_id: Optional[UUID] = None,
    online_enabled: Optional[bool] = None,
    is_active: Optional[bool] = None,
    tags: Optional[List[str]] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List feature views with filtering."""
    query = select(FeatureView)
    
    if feature_set_id:
        query = query.where(FeatureView.feature_set_id == feature_set_id)
    if online_enabled is not None:
        query = query.where(FeatureView.online_enabled == online_enabled)
    if is_active is not None:
        query = query.where(FeatureView.is_active == is_active)
    if tags:
        query = query.where(FeatureView.tags.contains(tags))
    
    query = query.order_by(FeatureView.name).offset(skip).limit(limit)
    
    result = await db.execute(query)
    views = result.scalars().all()
    
    responses = []
    for v in views:
        fs_result = await db.execute(select(FeatureSet).where(FeatureSet.id == v.feature_set_id))
        fs = fs_result.scalar_one_or_none()
        responses.append(_feature_view_to_response(v, fs.name if fs else None))
    
    return responses


@router.get("/{view_id}", response_model=FeatureViewResponse)
async def get_feature_view(
    view_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get feature view by ID."""
    result = await db.execute(select(FeatureView).where(FeatureView.id == view_id))
    view = result.scalar_one_or_none()
    
    if not view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    fs_result = await db.execute(select(FeatureSet).where(FeatureSet.id == view.feature_set_id))
    fs = fs_result.scalar_one_or_none()
    
    return _feature_view_to_response(view, fs.name if fs else None)


@router.get("/by-name/{name}")
async def get_feature_view_by_name(
    name: str,
    db: AsyncSession = Depends(get_db)
):
    """Get feature view by name."""
    result = await db.execute(select(FeatureView).where(FeatureView.name == name))
    view = result.scalar_one_or_none()
    
    if not view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    fs_result = await db.execute(select(FeatureSet).where(FeatureSet.id == view.feature_set_id))
    fs = fs_result.scalar_one_or_none()
    
    return _feature_view_to_response(view, fs.name if fs else None)


@router.put("/{view_id}", response_model=FeatureViewResponse)
async def update_feature_view(
    view_id: UUID,
    data: FeatureViewUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a feature view."""
    result = await db.execute(select(FeatureView).where(FeatureView.id == view_id))
    view = result.scalar_one_or_none()
    
    if not view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    update_data = data.model_dump(exclude_unset=True)
    
    if "transformations" in update_data and update_data["transformations"]:
        update_data["transformations"] = [t.model_dump() if hasattr(t, 'model_dump') else t for t in update_data["transformations"]]
    
    for key, value in update_data.items():
        if hasattr(view, key):
            setattr(view, key, value)
    
    view.updated_at = datetime.utcnow()
    view.version += 1
    
    await db.commit()
    await db.refresh(view)
    
    fs_result = await db.execute(select(FeatureSet).where(FeatureSet.id == view.feature_set_id))
    fs = fs_result.scalar_one_or_none()
    
    return _feature_view_to_response(view, fs.name if fs else None)


@router.delete("/{view_id}", status_code=204)
async def delete_feature_view(
    view_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Delete a feature view."""
    result = await db.execute(select(FeatureView).where(FeatureView.id == view_id))
    view = result.scalar_one_or_none()
    
    if not view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    await db.execute(delete(FeatureView).where(FeatureView.id == view_id))
    await db.commit()


# ============================================================
# Transformation Management
# ============================================================

@router.get("/{view_id}/transformations")
async def get_transformations(
    view_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get transformations for a feature view."""
    result = await db.execute(select(FeatureView).where(FeatureView.id == view_id))
    view = result.scalar_one_or_none()
    
    if not view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    return {
        "view_id": str(view_id),
        "view_name": view.name,
        "transformations": view.transformations or []
    }


@router.put("/{view_id}/transformations")
async def update_transformations(
    view_id: UUID,
    transformations: List[TransformationConfig],
    db: AsyncSession = Depends(get_db)
):
    """Update transformations for a feature view."""
    result = await db.execute(select(FeatureView).where(FeatureView.id == view_id))
    view = result.scalar_one_or_none()
    
    if not view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    view.transformations = [t.model_dump() for t in transformations]
    view.updated_at = datetime.utcnow()
    view.version += 1
    
    await db.commit()
    
    return {
        "message": "Transformations updated",
        "transformation_count": len(transformations)
    }


@router.post("/{view_id}/transformations/add")
async def add_transformation(
    view_id: UUID,
    transformation: TransformationConfig,
    db: AsyncSession = Depends(get_db)
):
    """Add a transformation to a feature view."""
    result = await db.execute(select(FeatureView).where(FeatureView.id == view_id))
    view = result.scalar_one_or_none()
    
    if not view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    transformations = view.transformations or []
    transformations.append(transformation.model_dump())
    view.transformations = transformations
    view.updated_at = datetime.utcnow()
    view.version += 1
    
    await db.commit()
    
    return {
        "message": "Transformation added",
        "total_transformations": len(transformations)
    }


# ============================================================
# Schema & Preview
# ============================================================

@router.get("/{view_id}/schema")
async def get_view_schema(
    view_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get the output schema for a feature view."""
    result = await db.execute(select(FeatureView).where(FeatureView.id == view_id))
    view = result.scalar_one_or_none()
    
    if not view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    # Get feature set
    fs_result = await db.execute(select(FeatureSet).where(FeatureSet.id == view.feature_set_id))
    feature_set = fs_result.scalar_one_or_none()
    
    schema = {
        "entity_columns": view.entity_columns,
        "timestamp_column": view.timestamp_column,
        "features": {}
    }
    
    if feature_set:
        for f in feature_set.features:
            if view.selected_features is None or f.name in view.selected_features:
                schema["features"][f.name] = {
                    "dtype": f.dtype,
                    "nullable": True
                }
    
    return schema


@router.get("/{view_id}/preview")
async def preview_feature_view(
    view_id: UUID,
    entity_keys: List[str] = Query(..., description="Entity keys to preview"),
    db: AsyncSession = Depends(get_db)
):
    """Preview feature values for given entities."""
    result = await db.execute(select(FeatureView).where(FeatureView.id == view_id))
    view = result.scalar_one_or_none()
    
    if not view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    # This would normally fetch from online store
    # For now, return structure
    return {
        "view_id": str(view_id),
        "view_name": view.name,
        "entity_keys": entity_keys,
        "features": {},
        "message": "Preview - actual values would come from online store"
    }


# ============================================================
# Materialization Status
# ============================================================

@router.get("/{view_id}/materialization-status")
async def get_materialization_status(
    view_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get materialization status for a feature view."""
    result = await db.execute(select(FeatureView).where(FeatureView.id == view_id))
    view = result.scalar_one_or_none()
    
    if not view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    return {
        "view_id": str(view_id),
        "view_name": view.name,
        "materialize_online": view.materialize_online,
        "materialization_interval_seconds": view.materialization_interval_seconds,
        "last_materialized_at": view.last_materialized_at,
        "online_enabled": view.online_enabled,
        "offline_enabled": view.offline_enabled
    }


# ============================================================
# Helper Functions
# ============================================================

def _feature_view_to_response(view: FeatureView, feature_set_name: Optional[str] = None) -> FeatureViewResponse:
    """Convert FeatureView model to response."""
    return FeatureViewResponse(
        id=view.id,
        name=view.name,
        description=view.description,
        feature_set_id=view.feature_set_id,
        feature_set_name=feature_set_name,
        entity_columns=view.entity_columns,
        timestamp_column=view.timestamp_column,
        selected_features=view.selected_features,
        transformations=view.transformations,
        online_enabled=view.online_enabled,
        offline_enabled=view.offline_enabled,
        materialize_online=view.materialize_online,
        materialization_interval_seconds=view.materialization_interval_seconds,
        last_materialized_at=view.last_materialized_at,
        owner=view.owner,
        tags=view.tags or [],
        is_active=view.is_active,
        version=view.version,
        created_at=view.created_at,
        updated_at=view.updated_at
    )
