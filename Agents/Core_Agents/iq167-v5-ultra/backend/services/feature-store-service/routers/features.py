"""
IQ-167 V5.0 ULTRA - Feature Store Service
Features Router - Feature definition and management.
"""

from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, func, and_, or_

from database import get_db
from models import Feature, FeatureVersion
from config import FEATURE_TYPES, AGENT_FEATURE_PREFIXES

router = APIRouter()


# ============================================================
# Schemas
# ============================================================

class FeatureCreate(BaseModel):
    """Schema for creating a feature."""
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    dtype: str = Field(..., description="Data type")
    entity_type: str = Field(..., description="Entity type (asset, user, protocol)")
    owner: Optional[str] = None
    agent_type: Optional[str] = None
    source: Optional[str] = None
    default_value: Optional[str] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    allowed_values: Optional[List[str]] = None
    tags: Optional[List[str]] = []
    labels: Optional[Dict[str, str]] = {}
    documentation_url: Optional[str] = None


class FeatureUpdate(BaseModel):
    """Schema for updating a feature."""
    description: Optional[str] = None
    owner: Optional[str] = None
    tags: Optional[List[str]] = None
    labels: Optional[Dict[str, str]] = None
    documentation_url: Optional[str] = None
    is_active: Optional[bool] = None


class FeatureDeprecate(BaseModel):
    """Schema for deprecating a feature."""
    replacement_feature_id: Optional[UUID] = None
    deprecation_reason: Optional[str] = None


class FeatureResponse(BaseModel):
    """Feature response schema."""
    id: UUID
    name: str
    description: Optional[str]
    dtype: str
    entity_type: str
    owner: Optional[str]
    agent_type: Optional[str]
    source: Optional[str]
    default_value: Optional[str]
    min_value: Optional[float]
    max_value: Optional[float]
    allowed_values: Optional[List[str]]
    tags: List[str]
    labels: Dict[str, str]
    is_active: bool
    is_deprecated: bool
    current_version: Optional[int]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class FeatureVersionResponse(BaseModel):
    """Feature version response."""
    id: UUID
    feature_id: UUID
    version: int
    description: Optional[str]
    dtype: str
    is_current: bool
    created_by: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


# ============================================================
# Endpoints
# ============================================================

@router.post("", response_model=FeatureResponse, status_code=201)
async def create_feature(
    data: FeatureCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new feature definition."""
    # Validate dtype
    if data.dtype not in FEATURE_TYPES.values():
        raise HTTPException(status_code=400, detail=f"Invalid dtype. Must be one of: {list(FEATURE_TYPES.values())}")
    
    # Check for duplicate name
    existing = await db.execute(select(Feature).where(Feature.name == data.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"Feature '{data.name}' already exists")
    
    # Validate agent prefix if agent_type specified
    if data.agent_type and data.agent_type in AGENT_FEATURE_PREFIXES:
        expected_prefix = AGENT_FEATURE_PREFIXES[data.agent_type]
        if not data.name.startswith(expected_prefix):
            # Just a warning, don't enforce
            pass
    
    feature = Feature(
        id=uuid4(),
        name=data.name,
        description=data.description,
        dtype=data.dtype,
        entity_type=data.entity_type,
        owner=data.owner,
        agent_type=data.agent_type,
        source=data.source,
        default_value=data.default_value,
        min_value=data.min_value,
        max_value=data.max_value,
        allowed_values=data.allowed_values,
        tags=data.tags or [],
        labels=data.labels or {},
        documentation_url=data.documentation_url,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(feature)
    
    # Create initial version
    version = FeatureVersion(
        id=uuid4(),
        feature_id=feature.id,
        version=1,
        description="Initial version",
        dtype=data.dtype,
        is_current=True,
        created_at=datetime.utcnow()
    )
    db.add(version)
    
    await db.commit()
    await db.refresh(feature)
    
    return _feature_to_response(feature, 1)


@router.get("", response_model=List[FeatureResponse])
async def list_features(
    entity_type: Optional[str] = None,
    agent_type: Optional[str] = None,
    dtype: Optional[str] = None,
    tags: Optional[List[str]] = Query(None),
    is_active: Optional[bool] = None,
    is_deprecated: Optional[bool] = None,
    search: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List features with filtering."""
    query = select(Feature)
    
    if entity_type:
        query = query.where(Feature.entity_type == entity_type)
    if agent_type:
        query = query.where(Feature.agent_type == agent_type)
    if dtype:
        query = query.where(Feature.dtype == dtype)
    if is_active is not None:
        query = query.where(Feature.is_active == is_active)
    if is_deprecated is not None:
        query = query.where(Feature.is_deprecated == is_deprecated)
    if search:
        query = query.where(or_(
            Feature.name.ilike(f"%{search}%"),
            Feature.description.ilike(f"%{search}%")
        ))
    if tags:
        query = query.where(Feature.tags.contains(tags))
    
    query = query.order_by(Feature.name).offset(skip).limit(limit)
    
    result = await db.execute(query)
    features = result.scalars().all()
    
    return [_feature_to_response(f) for f in features]


@router.get("/types")
async def get_feature_types():
    """Get available feature types."""
    return {
        "types": FEATURE_TYPES,
        "agent_prefixes": AGENT_FEATURE_PREFIXES
    }


@router.get("/search")
async def search_features(
    q: str = Query(..., min_length=1),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """Search features by name or description."""
    query = select(Feature).where(
        or_(
            Feature.name.ilike(f"%{q}%"),
            Feature.description.ilike(f"%{q}%")
        )
    ).limit(limit)
    
    result = await db.execute(query)
    features = result.scalars().all()
    
    return [{"id": f.id, "name": f.name, "description": f.description, "dtype": f.dtype} for f in features]


@router.get("/{feature_id}", response_model=FeatureResponse)
async def get_feature(
    feature_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get feature by ID."""
    result = await db.execute(select(Feature).where(Feature.id == feature_id))
    feature = result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    # Get current version
    version_result = await db.execute(
        select(FeatureVersion)
        .where(and_(FeatureVersion.feature_id == feature_id, FeatureVersion.is_current == True))
    )
    version = version_result.scalar_one_or_none()
    
    return _feature_to_response(feature, version.version if version else None)


@router.get("/by-name/{name}")
async def get_feature_by_name(
    name: str,
    db: AsyncSession = Depends(get_db)
):
    """Get feature by name."""
    result = await db.execute(select(Feature).where(Feature.name == name))
    feature = result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    return _feature_to_response(feature)


@router.put("/{feature_id}", response_model=FeatureResponse)
async def update_feature(
    feature_id: UUID,
    data: FeatureUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a feature."""
    result = await db.execute(select(Feature).where(Feature.id == feature_id))
    feature = result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    if data.description is not None:
        feature.description = data.description
    if data.owner is not None:
        feature.owner = data.owner
    if data.tags is not None:
        feature.tags = data.tags
    if data.labels is not None:
        feature.labels = data.labels
    if data.documentation_url is not None:
        feature.documentation_url = data.documentation_url
    if data.is_active is not None:
        feature.is_active = data.is_active
    
    feature.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(feature)
    
    return _feature_to_response(feature)


@router.delete("/{feature_id}", status_code=204)
async def delete_feature(
    feature_id: UUID,
    force: bool = Query(False, description="Force delete even if in use"),
    db: AsyncSession = Depends(get_db)
):
    """Delete a feature."""
    result = await db.execute(select(Feature).where(Feature.id == feature_id))
    feature = result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    # TODO: Check if feature is in use by any feature sets
    
    await db.execute(delete(Feature).where(Feature.id == feature_id))
    await db.commit()


@router.post("/{feature_id}/deprecate")
async def deprecate_feature(
    feature_id: UUID,
    data: FeatureDeprecate,
    db: AsyncSession = Depends(get_db)
):
    """Deprecate a feature."""
    result = await db.execute(select(Feature).where(Feature.id == feature_id))
    feature = result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    feature.is_deprecated = True
    feature.deprecation_date = datetime.utcnow()
    feature.replacement_feature_id = data.replacement_feature_id
    feature.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {
        "message": f"Feature '{feature.name}' has been deprecated",
        "replacement_feature_id": str(data.replacement_feature_id) if data.replacement_feature_id else None
    }


@router.post("/{feature_id}/activate")
async def activate_feature(
    feature_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Activate a deprecated or inactive feature."""
    result = await db.execute(select(Feature).where(Feature.id == feature_id))
    feature = result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    feature.is_active = True
    feature.is_deprecated = False
    feature.deprecation_date = None
    feature.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"message": f"Feature '{feature.name}' has been activated"}


# ============================================================
# Version Management
# ============================================================

@router.get("/{feature_id}/versions", response_model=List[FeatureVersionResponse])
async def list_feature_versions(
    feature_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """List all versions of a feature."""
    result = await db.execute(
        select(FeatureVersion)
        .where(FeatureVersion.feature_id == feature_id)
        .order_by(FeatureVersion.version.desc())
    )
    versions = result.scalars().all()
    
    return [FeatureVersionResponse.model_validate(v) for v in versions]


@router.post("/{feature_id}/versions")
async def create_feature_version(
    feature_id: UUID,
    description: Optional[str] = None,
    changelog: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """Create a new version of a feature."""
    result = await db.execute(select(Feature).where(Feature.id == feature_id))
    feature = result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    # Get latest version
    latest_result = await db.execute(
        select(FeatureVersion)
        .where(FeatureVersion.feature_id == feature_id)
        .order_by(FeatureVersion.version.desc())
        .limit(1)
    )
    latest = latest_result.scalar_one_or_none()
    new_version_num = (latest.version + 1) if latest else 1
    
    # Unset current on previous version
    if latest:
        latest.is_current = False
    
    # Create new version
    new_version = FeatureVersion(
        id=uuid4(),
        feature_id=feature_id,
        version=new_version_num,
        description=description,
        changelog=changelog,
        dtype=feature.dtype,
        is_current=True,
        created_at=datetime.utcnow()
    )
    db.add(new_version)
    
    await db.commit()
    
    return {"version": new_version_num, "id": new_version.id}


# ============================================================
# Bulk Operations
# ============================================================

@router.post("/bulk/create")
async def bulk_create_features(
    features: List[FeatureCreate],
    db: AsyncSession = Depends(get_db)
):
    """Bulk create features."""
    if len(features) > 100:
        raise HTTPException(status_code=400, detail="Maximum 100 features per request")
    
    created = []
    errors = []
    
    for i, feat_data in enumerate(features):
        try:
            # Check duplicate
            existing = await db.execute(select(Feature).where(Feature.name == feat_data.name))
            if existing.scalar_one_or_none():
                errors.append({"index": i, "name": feat_data.name, "error": "Already exists"})
                continue
            
            feature = Feature(
                id=uuid4(),
                name=feat_data.name,
                description=feat_data.description,
                dtype=feat_data.dtype,
                entity_type=feat_data.entity_type,
                owner=feat_data.owner,
                agent_type=feat_data.agent_type,
                source=feat_data.source,
                tags=feat_data.tags or [],
                labels=feat_data.labels or {},
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            db.add(feature)
            
            # Create initial version
            version = FeatureVersion(
                id=uuid4(),
                feature_id=feature.id,
                version=1,
                dtype=feat_data.dtype,
                is_current=True,
                created_at=datetime.utcnow()
            )
            db.add(version)
            
            created.append({"name": feat_data.name, "id": str(feature.id)})
            
        except Exception as e:
            errors.append({"index": i, "name": feat_data.name, "error": str(e)})
    
    await db.commit()
    
    return {
        "created": len(created),
        "failed": len(errors),
        "results": created,
        "errors": errors
    }


@router.post("/bulk/delete")
async def bulk_delete_features(
    feature_ids: List[UUID],
    db: AsyncSession = Depends(get_db)
):
    """Bulk delete features."""
    if len(feature_ids) > 100:
        raise HTTPException(status_code=400, detail="Maximum 100 features per request")
    
    result = await db.execute(delete(Feature).where(Feature.id.in_(feature_ids)))
    await db.commit()
    
    return {"deleted": result.rowcount}


# ============================================================
# Agent-specific Features
# ============================================================

@router.get("/agents/{agent_type}")
async def get_agent_features(
    agent_type: str,
    include_deprecated: bool = False,
    db: AsyncSession = Depends(get_db)
):
    """Get all features for a specific agent type."""
    if agent_type not in AGENT_FEATURE_PREFIXES:
        raise HTTPException(status_code=400, detail=f"Unknown agent type: {agent_type}")
    
    query = select(Feature).where(Feature.agent_type == agent_type)
    if not include_deprecated:
        query = query.where(Feature.is_deprecated == False)
    
    query = query.order_by(Feature.name)
    
    result = await db.execute(query)
    features = result.scalars().all()
    
    return {
        "agent_type": agent_type,
        "prefix": AGENT_FEATURE_PREFIXES[agent_type],
        "feature_count": len(features),
        "features": [_feature_to_response(f) for f in features]
    }


# ============================================================
# Helper Functions
# ============================================================

def _feature_to_response(feature: Feature, current_version: Optional[int] = None) -> FeatureResponse:
    """Convert Feature model to response."""
    return FeatureResponse(
        id=feature.id,
        name=feature.name,
        description=feature.description,
        dtype=feature.dtype,
        entity_type=feature.entity_type,
        owner=feature.owner,
        agent_type=feature.agent_type,
        source=feature.source,
        default_value=feature.default_value,
        min_value=feature.min_value,
        max_value=feature.max_value,
        allowed_values=feature.allowed_values,
        tags=feature.tags or [],
        labels=feature.labels or {},
        is_active=feature.is_active,
        is_deprecated=feature.is_deprecated,
        current_version=current_version,
        created_at=feature.created_at,
        updated_at=feature.updated_at
    )
