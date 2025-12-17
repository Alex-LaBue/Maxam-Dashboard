"""
IQ-167 V5.0 ULTRA - ML Training Service Features Router
API endpoints for feature store management.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db_session
from models import FeatureType, FeatureStatus
from services.feature_service import get_feature_service

router = APIRouter()


# ============================================================
# Request/Response Models
# ============================================================

class FeatureSetCreate(BaseModel):
    """Request to create a feature set."""
    name: str = Field(..., min_length=1, max_length=200)
    entity_name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    entity_id_column: str = Field("entity_id", max_length=100)
    timestamp_column: str = Field("event_timestamp", max_length=100)
    ttl_days: Optional[int] = Field(None, ge=1, le=3650)
    source_type: str = Field("batch", pattern="^(batch|stream|request)$")
    source_config: Dict[str, Any] = Field(default_factory=dict)
    computation_mode: str = Field("batch", pattern="^(batch|stream|on_demand)$")
    schedule: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class FeatureSetUpdate(BaseModel):
    """Request to update a feature set."""
    description: Optional[str] = None
    ttl_days: Optional[int] = Field(None, ge=1, le=3650)
    source_config: Optional[Dict[str, Any]] = None
    schedule: Optional[str] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class FeatureSetResponse(BaseModel):
    """Feature set response."""
    id: UUID
    name: str
    description: Optional[str]
    entity_name: str
    entity_id_column: str
    timestamp_column: str
    ttl_days: Optional[int]
    source_type: Optional[str]
    computation_mode: Optional[str]
    schedule: Optional[str]
    tags: List[str]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class FeatureCreate(BaseModel):
    """Request to create a feature."""
    name: str = Field(..., min_length=1, max_length=200)
    dtype: FeatureType
    description: Optional[str] = None
    nullable: bool = True
    default_value: Optional[str] = None
    categories: Optional[List[str]] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    embedding_dim: Optional[int] = Field(None, ge=1)
    transformation: Optional[Dict[str, Any]] = None
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class FeatureUpdate(BaseModel):
    """Request to update a feature."""
    description: Optional[str] = None
    status: Optional[FeatureStatus] = None
    transformation: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class FeatureResponse(BaseModel):
    """Feature response."""
    id: UUID
    feature_set_id: UUID
    name: str
    description: Optional[str]
    dtype: str
    status: str
    nullable: bool
    default_value: Optional[str]
    categories: Optional[List[str]]
    min_value: Optional[float]
    max_value: Optional[float]
    embedding_dim: Optional[int]
    transformation: Optional[Dict[str, Any]]
    statistics: Dict[str, Any]
    tags: List[str]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class OnlineFeaturesRequest(BaseModel):
    """Request for online features."""
    entity_ids: List[str]
    feature_names: Optional[List[str]] = None


class OnlineFeaturesWrite(BaseModel):
    """Request to write online features."""
    entity_id: str
    features: Dict[str, Any]
    event_timestamp: Optional[datetime] = None


class OnlineFeaturesBatchWrite(BaseModel):
    """Request to write batch online features."""
    entity_features: List[Dict[str, Any]]


class HistoricalFeaturesRequest(BaseModel):
    """Request for historical features."""
    entity_ids: List[str]
    start_time: datetime
    end_time: Optional[datetime] = None
    feature_names: Optional[List[str]] = None


class TrainingDatasetRequest(BaseModel):
    """Request for training dataset."""
    feature_set_names: List[str]
    entity_df: List[Dict[str, Any]]
    feature_names: Optional[Dict[str, List[str]]] = None


class FeatureSetListResponse(BaseModel):
    """Paginated feature set list."""
    feature_sets: List[FeatureSetResponse]
    total: int
    limit: int
    offset: int


# ============================================================
# Feature Set Endpoints
# ============================================================

@router.post("/sets", response_model=FeatureSetResponse)
async def create_feature_set(
    request: FeatureSetCreate,
    db: AsyncSession = Depends(get_db_session)
):
    """Create a new feature set."""
    service = get_feature_service(db)
    
    try:
        fs = await service.create_feature_set(
            name=request.name,
            entity_name=request.entity_name,
            description=request.description,
            entity_id_column=request.entity_id_column,
            timestamp_column=request.timestamp_column,
            ttl_days=request.ttl_days,
            source_type=request.source_type,
            source_config=request.source_config,
            computation_mode=request.computation_mode,
            schedule=request.schedule,
            tags=request.tags,
            metadata=request.metadata
        )
        
        return FeatureSetResponse(
            id=fs.id,
            name=fs.name,
            description=fs.description,
            entity_name=fs.entity_name,
            entity_id_column=fs.entity_id_column,
            timestamp_column=fs.timestamp_column,
            ttl_days=fs.ttl_days,
            source_type=fs.source_type,
            computation_mode=fs.computation_mode,
            schedule=fs.schedule,
            tags=fs.tags or [],
            metadata=fs.metadata or {},
            created_at=fs.created_at,
            updated_at=fs.updated_at
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sets", response_model=FeatureSetListResponse)
async def list_feature_sets(
    entity_name: Optional[str] = None,
    computation_mode: Optional[str] = None,
    tags: Optional[str] = Query(None, description="Comma-separated tags"),
    search: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session)
):
    """List feature sets."""
    service = get_feature_service(db)
    
    tag_list = tags.split(",") if tags else None
    
    feature_sets, total = await service.list_feature_sets(
        entity_name=entity_name,
        computation_mode=computation_mode,
        tags=tag_list,
        search=search,
        limit=limit,
        offset=offset
    )
    
    return FeatureSetListResponse(
        feature_sets=[
            FeatureSetResponse(
                id=fs.id,
                name=fs.name,
                description=fs.description,
                entity_name=fs.entity_name,
                entity_id_column=fs.entity_id_column,
                timestamp_column=fs.timestamp_column,
                ttl_days=fs.ttl_days,
                source_type=fs.source_type,
                computation_mode=fs.computation_mode,
                schedule=fs.schedule,
                tags=fs.tags or [],
                metadata=fs.metadata or {},
                created_at=fs.created_at,
                updated_at=fs.updated_at
            )
            for fs in feature_sets
        ],
        total=total,
        limit=limit,
        offset=offset
    )


@router.get("/sets/by-name/{name}", response_model=FeatureSetResponse)
async def get_feature_set_by_name(
    name: str,
    db: AsyncSession = Depends(get_db_session)
):
    """Get feature set by name."""
    service = get_feature_service(db)
    fs = await service.get_feature_set_by_name(name)
    
    if not fs:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    return FeatureSetResponse(
        id=fs.id,
        name=fs.name,
        description=fs.description,
        entity_name=fs.entity_name,
        entity_id_column=fs.entity_id_column,
        timestamp_column=fs.timestamp_column,
        ttl_days=fs.ttl_days,
        source_type=fs.source_type,
        computation_mode=fs.computation_mode,
        schedule=fs.schedule,
        tags=fs.tags or [],
        metadata=fs.metadata or {},
        created_at=fs.created_at,
        updated_at=fs.updated_at
    )


@router.get("/sets/{feature_set_id}", response_model=FeatureSetResponse)
async def get_feature_set(
    feature_set_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get feature set by ID."""
    service = get_feature_service(db)
    fs = await service.get_feature_set(feature_set_id)
    
    if not fs:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    return FeatureSetResponse(
        id=fs.id,
        name=fs.name,
        description=fs.description,
        entity_name=fs.entity_name,
        entity_id_column=fs.entity_id_column,
        timestamp_column=fs.timestamp_column,
        ttl_days=fs.ttl_days,
        source_type=fs.source_type,
        computation_mode=fs.computation_mode,
        schedule=fs.schedule,
        tags=fs.tags or [],
        metadata=fs.metadata or {},
        created_at=fs.created_at,
        updated_at=fs.updated_at
    )


@router.patch("/sets/{feature_set_id}", response_model=FeatureSetResponse)
async def update_feature_set(
    feature_set_id: UUID,
    request: FeatureSetUpdate,
    db: AsyncSession = Depends(get_db_session)
):
    """Update a feature set."""
    service = get_feature_service(db)
    
    try:
        fs = await service.update_feature_set(
            feature_set_id=feature_set_id,
            description=request.description,
            ttl_days=request.ttl_days,
            source_config=request.source_config,
            schedule=request.schedule,
            tags=request.tags,
            metadata=request.metadata
        )
        
        return FeatureSetResponse(
            id=fs.id,
            name=fs.name,
            description=fs.description,
            entity_name=fs.entity_name,
            entity_id_column=fs.entity_id_column,
            timestamp_column=fs.timestamp_column,
            ttl_days=fs.ttl_days,
            source_type=fs.source_type,
            computation_mode=fs.computation_mode,
            schedule=fs.schedule,
            tags=fs.tags or [],
            metadata=fs.metadata or {},
            created_at=fs.created_at,
            updated_at=fs.updated_at
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/sets/{feature_set_id}")
async def delete_feature_set(
    feature_set_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Delete a feature set."""
    service = get_feature_service(db)
    
    try:
        await service.delete_feature_set(feature_set_id)
        return {"status": "deleted"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ============================================================
# Feature Endpoints
# ============================================================

@router.post("/sets/{feature_set_id}/features", response_model=FeatureResponse)
async def add_feature(
    feature_set_id: UUID,
    request: FeatureCreate,
    db: AsyncSession = Depends(get_db_session)
):
    """Add a feature to a feature set."""
    service = get_feature_service(db)
    
    try:
        feature = await service.add_feature(
            feature_set_id=feature_set_id,
            name=request.name,
            dtype=request.dtype,
            description=request.description,
            nullable=request.nullable,
            default_value=request.default_value,
            categories=request.categories,
            min_value=request.min_value,
            max_value=request.max_value,
            embedding_dim=request.embedding_dim,
            transformation=request.transformation,
            tags=request.tags,
            metadata=request.metadata
        )
        
        return FeatureResponse(
            id=feature.id,
            feature_set_id=feature.feature_set_id,
            name=feature.name,
            description=feature.description,
            dtype=feature.dtype.value,
            status=feature.status.value,
            nullable=feature.nullable,
            default_value=feature.default_value,
            categories=feature.categories,
            min_value=feature.min_value,
            max_value=feature.max_value,
            embedding_dim=feature.embedding_dim,
            transformation=feature.transformation,
            statistics=feature.statistics or {},
            tags=feature.tags or [],
            created_at=feature.created_at,
            updated_at=feature.updated_at
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sets/{feature_set_id}/features", response_model=List[FeatureResponse])
async def list_features(
    feature_set_id: UUID,
    status: Optional[FeatureStatus] = None,
    dtype: Optional[FeatureType] = None,
    db: AsyncSession = Depends(get_db_session)
):
    """List features in a feature set."""
    service = get_feature_service(db)
    
    features = await service.list_features(
        feature_set_id=feature_set_id,
        status=status,
        dtype=dtype
    )
    
    return [
        FeatureResponse(
            id=f.id,
            feature_set_id=f.feature_set_id,
            name=f.name,
            description=f.description,
            dtype=f.dtype.value,
            status=f.status.value,
            nullable=f.nullable,
            default_value=f.default_value,
            categories=f.categories,
            min_value=f.min_value,
            max_value=f.max_value,
            embedding_dim=f.embedding_dim,
            transformation=f.transformation,
            statistics=f.statistics or {},
            tags=f.tags or [],
            created_at=f.created_at,
            updated_at=f.updated_at
        )
        for f in features
    ]


@router.patch("/features/{feature_id}", response_model=FeatureResponse)
async def update_feature(
    feature_id: UUID,
    request: FeatureUpdate,
    db: AsyncSession = Depends(get_db_session)
):
    """Update a feature."""
    service = get_feature_service(db)
    
    try:
        feature = await service.update_feature(
            feature_id=feature_id,
            description=request.description,
            status=request.status,
            transformation=request.transformation,
            tags=request.tags,
            metadata=request.metadata
        )
        
        return FeatureResponse(
            id=feature.id,
            feature_set_id=feature.feature_set_id,
            name=feature.name,
            description=feature.description,
            dtype=feature.dtype.value,
            status=feature.status.value,
            nullable=feature.nullable,
            default_value=feature.default_value,
            categories=feature.categories,
            min_value=feature.min_value,
            max_value=feature.max_value,
            embedding_dim=feature.embedding_dim,
            transformation=feature.transformation,
            statistics=feature.statistics or {},
            tags=feature.tags or [],
            created_at=feature.created_at,
            updated_at=feature.updated_at
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ============================================================
# Online Feature Serving
# ============================================================

@router.post("/online/{feature_set_name}")
async def get_online_features(
    feature_set_name: str,
    request: OnlineFeaturesRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Get features for entities from online store."""
    service = get_feature_service(db)
    
    features = await service.get_online_features(
        feature_set_name=feature_set_name,
        entity_ids=request.entity_ids,
        feature_names=request.feature_names
    )
    
    return {"features": features}


@router.put("/online/{feature_set_name}")
async def write_online_features(
    feature_set_name: str,
    request: OnlineFeaturesWrite,
    db: AsyncSession = Depends(get_db_session)
):
    """Write features to online store."""
    service = get_feature_service(db)
    
    try:
        await service.write_online_features(
            feature_set_name=feature_set_name,
            entity_id=request.entity_id,
            features=request.features,
            event_timestamp=request.event_timestamp
        )
        return {"status": "written"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/online/{feature_set_name}/batch")
async def write_online_features_batch(
    feature_set_name: str,
    request: OnlineFeaturesBatchWrite,
    db: AsyncSession = Depends(get_db_session)
):
    """Write batch of features to online store."""
    service = get_feature_service(db)
    
    try:
        await service.write_online_features_batch(
            feature_set_name=feature_set_name,
            entity_features=request.entity_features
        )
        return {"status": "written", "count": len(request.entity_features)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ============================================================
# Offline Feature Serving
# ============================================================

@router.post("/historical/{feature_set_name}")
async def get_historical_features(
    feature_set_name: str,
    request: HistoricalFeaturesRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Get historical features for training."""
    service = get_feature_service(db)
    
    try:
        features = await service.get_historical_features(
            feature_set_name=feature_set_name,
            entity_ids=request.entity_ids,
            start_time=request.start_time,
            end_time=request.end_time,
            feature_names=request.feature_names
        )
        return {"features": features}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/training-dataset")
async def get_training_dataset(
    request: TrainingDatasetRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Get training dataset with point-in-time correct features."""
    service = get_feature_service(db)
    
    dataset = await service.get_training_dataset(
        feature_set_names=request.feature_set_names,
        entity_df=request.entity_df,
        feature_names=request.feature_names
    )
    
    return {"dataset": dataset, "rows": len(dataset)}


# ============================================================
# Feature Statistics
# ============================================================

@router.post("/sets/{feature_set_name}/statistics")
async def compute_feature_statistics(
    feature_set_name: str,
    sample_size: int = Query(10000, ge=100, le=100000),
    db: AsyncSession = Depends(get_db_session)
):
    """Compute statistics for features in a feature set."""
    service = get_feature_service(db)
    
    try:
        statistics = await service.compute_feature_statistics(
            feature_set_name=feature_set_name,
            sample_size=sample_size
        )
        return {"statistics": statistics}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
