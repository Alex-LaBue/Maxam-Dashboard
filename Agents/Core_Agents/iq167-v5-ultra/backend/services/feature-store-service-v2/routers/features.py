"""
IQ-167 V5.0 ULTRA - Feature Store Service Features Router

Endpoints for managing individual feature definitions.
"""

import uuid
import json
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field

from database import get_db
from models import Feature, FeatureGroup, Transformation
from config import get_settings, FEATURE_VALUE_TYPES, AGGREGATION_TYPES, TIME_WINDOWS, DRIFT_DETECTION_METHODS

router = APIRouter()
settings = get_settings()


# =============================================================================
# SCHEMAS
# =============================================================================

class FeatureCreate(BaseModel):
    """Schema for creating a feature."""
    feature_group_id: str = Field(..., description="ID of the feature group")
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    value_type: str = Field(..., description="Data type of the feature")
    default_value: Optional[Any] = None
    source_column: Optional[str] = None
    expression: Optional[str] = None
    transformation_id: Optional[str] = None
    transformation_params: Optional[Dict[str, Any]] = None
    aggregation_type: Optional[str] = None
    aggregation_window: Optional[str] = None
    validation_rules: Optional[Dict[str, Any]] = None
    is_nullable: bool = True
    enable_statistics: bool = True
    drift_detection_enabled: bool = False
    drift_threshold: Optional[float] = None
    drift_method: Optional[str] = None
    tags: Optional[List[str]] = None
    labels: Optional[Dict[str, str]] = None
    metadata: Optional[Dict[str, Any]] = None


class FeatureUpdate(BaseModel):
    """Schema for updating a feature."""
    description: Optional[str] = None
    default_value: Optional[Any] = None
    expression: Optional[str] = None
    transformation_id: Optional[str] = None
    transformation_params: Optional[Dict[str, Any]] = None
    aggregation_type: Optional[str] = None
    aggregation_window: Optional[str] = None
    validation_rules: Optional[Dict[str, Any]] = None
    is_nullable: Optional[bool] = None
    enable_statistics: Optional[bool] = None
    drift_detection_enabled: Optional[bool] = None
    drift_threshold: Optional[float] = None
    drift_method: Optional[str] = None
    tags: Optional[List[str]] = None
    labels: Optional[Dict[str, str]] = None
    metadata: Optional[Dict[str, Any]] = None


class FeatureResponse(BaseModel):
    """Schema for feature response."""
    id: str
    feature_group_id: str
    name: str
    description: Optional[str]
    value_type: str
    default_value: Optional[str]
    source_column: Optional[str]
    expression: Optional[str]
    transformation_id: Optional[str]
    transformation_params: Dict[str, Any]
    aggregation_type: Optional[str]
    aggregation_window: Optional[str]
    validation_rules: Dict[str, Any]
    is_nullable: bool
    enable_statistics: bool
    statistics: Dict[str, Any]
    drift_detection_enabled: bool
    drift_threshold: Optional[float]
    drift_method: Optional[str]
    version: int
    is_current: bool
    deprecated_at: Optional[datetime]
    tags: List[str]
    labels: Dict[str, str]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class FeatureBatchCreate(BaseModel):
    """Schema for creating multiple features at once."""
    feature_group_id: str
    features: List[FeatureCreate]


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.post("", response_model=FeatureResponse, status_code=201)
async def create_feature(
    data: FeatureCreate,
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new feature in a feature group.
    """
    # Validate value type
    if data.value_type not in FEATURE_VALUE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid value type. Must be one of: {list(FEATURE_VALUE_TYPES.keys())}"
        )
    
    # Validate aggregation type if provided
    if data.aggregation_type and data.aggregation_type not in AGGREGATION_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid aggregation type. Must be one of: {list(AGGREGATION_TYPES.keys())}"
        )
    
    # Validate aggregation window if provided
    if data.aggregation_window and data.aggregation_window not in TIME_WINDOWS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid aggregation window. Must be one of: {list(TIME_WINDOWS.keys())}"
        )
    
    # Validate drift method if provided
    if data.drift_method and data.drift_method not in DRIFT_DETECTION_METHODS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid drift method. Must be one of: {list(DRIFT_DETECTION_METHODS.keys())}"
        )
    
    # Validate feature group
    try:
        fg_uuid = uuid.UUID(data.feature_group_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature group ID format")
    
    result = await db.execute(
        select(FeatureGroup).where(FeatureGroup.id == fg_uuid)
    )
    feature_group = result.scalar_one_or_none()
    
    if not feature_group:
        raise HTTPException(status_code=404, detail="Feature group not found")
    
    # Check for duplicate name in group
    result = await db.execute(
        select(Feature).where(
            and_(Feature.feature_group_id == fg_uuid, Feature.name == data.name)
        )
    )
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=409,
            detail="Feature with this name already exists in the feature group"
        )
    
    # Check feature limit per group
    result = await db.execute(
        select(func.count(Feature.id)).where(Feature.feature_group_id == fg_uuid)
    )
    count = result.scalar()
    if count >= settings.MAX_FEATURES_PER_GROUP:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum features per group ({settings.MAX_FEATURES_PER_GROUP}) reached"
        )
    
    # Validate transformation if provided
    transformation_uuid = None
    if data.transformation_id:
        try:
            transformation_uuid = uuid.UUID(data.transformation_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid transformation ID format")
        
        result = await db.execute(
            select(Transformation).where(Transformation.id == transformation_uuid)
        )
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Transformation not found")
    
    # Serialize default value
    default_value_str = None
    if data.default_value is not None:
        default_value_str = json.dumps(data.default_value)
    
    # Create feature
    feature = Feature(
        feature_group_id=fg_uuid,
        name=data.name,
        description=data.description,
        value_type=data.value_type,
        default_value=default_value_str,
        source_column=data.source_column,
        expression=data.expression,
        transformation_id=transformation_uuid,
        transformation_params=data.transformation_params or {},
        aggregation_type=data.aggregation_type,
        aggregation_window=data.aggregation_window,
        validation_rules=data.validation_rules or {},
        is_nullable=data.is_nullable,
        enable_statistics=data.enable_statistics,
        drift_detection_enabled=data.drift_detection_enabled,
        drift_threshold=data.drift_threshold,
        drift_method=data.drift_method,
        tags=data.tags or [],
        labels=data.labels or {},
        metadata=data.metadata or {}
    )
    
    db.add(feature)
    
    # Update feature group count
    feature_group.feature_count += 1
    
    await db.commit()
    await db.refresh(feature)
    
    return FeatureResponse(
        id=str(feature.id),
        feature_group_id=str(feature.feature_group_id),
        name=feature.name,
        description=feature.description,
        value_type=feature.value_type,
        default_value=feature.default_value,
        source_column=feature.source_column,
        expression=feature.expression,
        transformation_id=str(feature.transformation_id) if feature.transformation_id else None,
        transformation_params=feature.transformation_params,
        aggregation_type=feature.aggregation_type,
        aggregation_window=feature.aggregation_window,
        validation_rules=feature.validation_rules,
        is_nullable=feature.is_nullable,
        enable_statistics=feature.enable_statistics,
        statistics=feature.statistics,
        drift_detection_enabled=feature.drift_detection_enabled,
        drift_threshold=feature.drift_threshold,
        drift_method=feature.drift_method,
        version=feature.version,
        is_current=feature.is_current,
        deprecated_at=feature.deprecated_at,
        tags=feature.tags,
        labels=feature.labels,
        metadata=feature.metadata,
        created_at=feature.created_at,
        updated_at=feature.updated_at
    )


@router.post("/batch", response_model=List[FeatureResponse], status_code=201)
async def create_features_batch(
    data: FeatureBatchCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create multiple features in a feature group at once."""
    # Validate feature group
    try:
        fg_uuid = uuid.UUID(data.feature_group_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature group ID format")
    
    result = await db.execute(
        select(FeatureGroup).where(FeatureGroup.id == fg_uuid)
    )
    feature_group = result.scalar_one_or_none()
    
    if not feature_group:
        raise HTTPException(status_code=404, detail="Feature group not found")
    
    # Check limit
    result = await db.execute(
        select(func.count(Feature.id)).where(Feature.feature_group_id == fg_uuid)
    )
    current_count = result.scalar()
    if current_count + len(data.features) > settings.MAX_FEATURES_PER_GROUP:
        raise HTTPException(
            status_code=400,
            detail=f"Would exceed maximum features per group ({settings.MAX_FEATURES_PER_GROUP})"
        )
    
    created_features = []
    for feat_data in data.features:
        # Override feature_group_id
        feat_data.feature_group_id = data.feature_group_id
        
        # Validate value type
        if feat_data.value_type not in FEATURE_VALUE_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid value type for feature {feat_data.name}: {feat_data.value_type}"
            )
        
        # Serialize default value
        default_value_str = None
        if feat_data.default_value is not None:
            default_value_str = json.dumps(feat_data.default_value)
        
        feature = Feature(
            feature_group_id=fg_uuid,
            name=feat_data.name,
            description=feat_data.description,
            value_type=feat_data.value_type,
            default_value=default_value_str,
            source_column=feat_data.source_column,
            expression=feat_data.expression,
            transformation_params=feat_data.transformation_params or {},
            aggregation_type=feat_data.aggregation_type,
            aggregation_window=feat_data.aggregation_window,
            validation_rules=feat_data.validation_rules or {},
            is_nullable=feat_data.is_nullable,
            enable_statistics=feat_data.enable_statistics,
            drift_detection_enabled=feat_data.drift_detection_enabled,
            drift_threshold=feat_data.drift_threshold,
            drift_method=feat_data.drift_method,
            tags=feat_data.tags or [],
            labels=feat_data.labels or {},
            metadata=feat_data.metadata or {}
        )
        db.add(feature)
        created_features.append(feature)
    
    # Update feature group count
    feature_group.feature_count += len(created_features)
    
    await db.commit()
    
    # Refresh all features
    for feature in created_features:
        await db.refresh(feature)
    
    return [
        FeatureResponse(
            id=str(f.id),
            feature_group_id=str(f.feature_group_id),
            name=f.name,
            description=f.description,
            value_type=f.value_type,
            default_value=f.default_value,
            source_column=f.source_column,
            expression=f.expression,
            transformation_id=str(f.transformation_id) if f.transformation_id else None,
            transformation_params=f.transformation_params,
            aggregation_type=f.aggregation_type,
            aggregation_window=f.aggregation_window,
            validation_rules=f.validation_rules,
            is_nullable=f.is_nullable,
            enable_statistics=f.enable_statistics,
            statistics=f.statistics,
            drift_detection_enabled=f.drift_detection_enabled,
            drift_threshold=f.drift_threshold,
            drift_method=f.drift_method,
            version=f.version,
            is_current=f.is_current,
            deprecated_at=f.deprecated_at,
            tags=f.tags,
            labels=f.labels,
            metadata=f.metadata,
            created_at=f.created_at,
            updated_at=f.updated_at
        )
        for f in created_features
    ]


@router.get("", response_model=List[FeatureResponse])
async def list_features(
    feature_group_id: Optional[str] = Query(None, description="Filter by feature group"),
    value_type: Optional[str] = Query(None, description="Filter by value type"),
    is_current: Optional[bool] = Query(None, description="Filter by current version"),
    drift_detection_enabled: Optional[bool] = Query(None, description="Filter by drift detection"),
    search: Optional[str] = Query(None, description="Search in name and description"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List all features with optional filters."""
    query = select(Feature)
    
    conditions = []
    if feature_group_id:
        try:
            fg_uuid = uuid.UUID(feature_group_id)
            conditions.append(Feature.feature_group_id == fg_uuid)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid feature group ID format")
    if value_type:
        conditions.append(Feature.value_type == value_type)
    if is_current is not None:
        conditions.append(Feature.is_current == is_current)
    if drift_detection_enabled is not None:
        conditions.append(Feature.drift_detection_enabled == drift_detection_enabled)
    if search:
        conditions.append(
            or_(
                Feature.name.ilike(f"%{search}%"),
                Feature.description.ilike(f"%{search}%")
            )
        )
    
    if conditions:
        query = query.where(and_(*conditions))
    
    query = query.order_by(Feature.name).offset(skip).limit(limit)
    
    result = await db.execute(query)
    features = result.scalars().all()
    
    return [
        FeatureResponse(
            id=str(f.id),
            feature_group_id=str(f.feature_group_id),
            name=f.name,
            description=f.description,
            value_type=f.value_type,
            default_value=f.default_value,
            source_column=f.source_column,
            expression=f.expression,
            transformation_id=str(f.transformation_id) if f.transformation_id else None,
            transformation_params=f.transformation_params,
            aggregation_type=f.aggregation_type,
            aggregation_window=f.aggregation_window,
            validation_rules=f.validation_rules,
            is_nullable=f.is_nullable,
            enable_statistics=f.enable_statistics,
            statistics=f.statistics,
            drift_detection_enabled=f.drift_detection_enabled,
            drift_threshold=f.drift_threshold,
            drift_method=f.drift_method,
            version=f.version,
            is_current=f.is_current,
            deprecated_at=f.deprecated_at,
            tags=f.tags,
            labels=f.labels,
            metadata=f.metadata,
            created_at=f.created_at,
            updated_at=f.updated_at
        )
        for f in features
    ]


@router.get("/types")
async def list_feature_types():
    """List all available feature value types."""
    return FEATURE_VALUE_TYPES


@router.get("/aggregations")
async def list_aggregation_types():
    """List all available aggregation types."""
    return AGGREGATION_TYPES


@router.get("/time-windows")
async def list_time_windows():
    """List all available time windows for aggregations."""
    return TIME_WINDOWS


@router.get("/drift-methods")
async def list_drift_methods():
    """List all available drift detection methods."""
    return DRIFT_DETECTION_METHODS


@router.get("/{feature_id}", response_model=FeatureResponse)
async def get_feature(
    feature_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a feature by ID."""
    try:
        f_uuid = uuid.UUID(feature_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature ID format")
    
    result = await db.execute(
        select(Feature).where(Feature.id == f_uuid)
    )
    feature = result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    return FeatureResponse(
        id=str(feature.id),
        feature_group_id=str(feature.feature_group_id),
        name=feature.name,
        description=feature.description,
        value_type=feature.value_type,
        default_value=feature.default_value,
        source_column=feature.source_column,
        expression=feature.expression,
        transformation_id=str(feature.transformation_id) if feature.transformation_id else None,
        transformation_params=feature.transformation_params,
        aggregation_type=feature.aggregation_type,
        aggregation_window=feature.aggregation_window,
        validation_rules=feature.validation_rules,
        is_nullable=feature.is_nullable,
        enable_statistics=feature.enable_statistics,
        statistics=feature.statistics,
        drift_detection_enabled=feature.drift_detection_enabled,
        drift_threshold=feature.drift_threshold,
        drift_method=feature.drift_method,
        version=feature.version,
        is_current=feature.is_current,
        deprecated_at=feature.deprecated_at,
        tags=feature.tags,
        labels=feature.labels,
        metadata=feature.metadata,
        created_at=feature.created_at,
        updated_at=feature.updated_at
    )


@router.put("/{feature_id}", response_model=FeatureResponse)
async def update_feature(
    feature_id: str,
    data: FeatureUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a feature."""
    try:
        f_uuid = uuid.UUID(feature_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature ID format")
    
    result = await db.execute(
        select(Feature).where(Feature.id == f_uuid)
    )
    feature = result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    # Update fields
    update_data = data.model_dump(exclude_unset=True)
    
    # Handle default value serialization
    if "default_value" in update_data and update_data["default_value"] is not None:
        update_data["default_value"] = json.dumps(update_data["default_value"])
    
    for field, value in update_data.items():
        setattr(feature, field, value)
    
    await db.commit()
    await db.refresh(feature)
    
    return FeatureResponse(
        id=str(feature.id),
        feature_group_id=str(feature.feature_group_id),
        name=feature.name,
        description=feature.description,
        value_type=feature.value_type,
        default_value=feature.default_value,
        source_column=feature.source_column,
        expression=feature.expression,
        transformation_id=str(feature.transformation_id) if feature.transformation_id else None,
        transformation_params=feature.transformation_params,
        aggregation_type=feature.aggregation_type,
        aggregation_window=feature.aggregation_window,
        validation_rules=feature.validation_rules,
        is_nullable=feature.is_nullable,
        enable_statistics=feature.enable_statistics,
        statistics=feature.statistics,
        drift_detection_enabled=feature.drift_detection_enabled,
        drift_threshold=feature.drift_threshold,
        drift_method=feature.drift_method,
        version=feature.version,
        is_current=feature.is_current,
        deprecated_at=feature.deprecated_at,
        tags=feature.tags,
        labels=feature.labels,
        metadata=feature.metadata,
        created_at=feature.created_at,
        updated_at=feature.updated_at
    )


@router.delete("/{feature_id}", status_code=204)
async def delete_feature(
    feature_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a feature."""
    try:
        f_uuid = uuid.UUID(feature_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature ID format")
    
    result = await db.execute(
        select(Feature).where(Feature.id == f_uuid)
    )
    feature = result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    # Update feature group count
    result = await db.execute(
        select(FeatureGroup).where(FeatureGroup.id == feature.feature_group_id)
    )
    feature_group = result.scalar_one_or_none()
    if feature_group:
        feature_group.feature_count = max(0, feature_group.feature_count - 1)
    
    await db.delete(feature)
    await db.commit()


@router.post("/{feature_id}/deprecate")
async def deprecate_feature(
    feature_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Deprecate a feature."""
    try:
        f_uuid = uuid.UUID(feature_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature ID format")
    
    result = await db.execute(
        select(Feature).where(Feature.id == f_uuid)
    )
    feature = result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    feature.deprecated_at = datetime.utcnow()
    feature.is_current = False
    await db.commit()
    
    return {"message": "Feature deprecated", "deprecated_at": feature.deprecated_at.isoformat()}
