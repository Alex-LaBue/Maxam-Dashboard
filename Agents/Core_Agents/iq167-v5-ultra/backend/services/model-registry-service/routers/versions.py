"""
IQ-167 V5.0 ULTRA - Model Registry Service
Versions Router - Model version management.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body, UploadFile, File
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func, delete, update

from database import get_db
from models import Model, ModelVersion, ModelMetric
from config import settings

router = APIRouter(prefix="/versions", tags=["Model Versions"])


# ================================================================
# Request/Response Schemas
# ================================================================

class VersionCreate(BaseModel):
    """Model version creation request."""
    model_id: UUID
    description: Optional[str] = None
    run_id: Optional[str] = Field(None, description="MLflow/W&B run ID")
    experiment_id: Optional[str] = None
    source_uri: Optional[str] = Field(None, description="Source artifact URI")
    input_schema: Optional[Dict[str, Any]] = Field(None, description="Input feature schema")
    output_schema: Optional[Dict[str, Any]] = Field(None, description="Output schema")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Model hyperparameters")
    metrics: Dict[str, float] = Field(default_factory=dict, description="Training metrics")
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class VersionUpdate(BaseModel):
    """Model version update request."""
    description: Optional[str] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class VersionResponse(BaseModel):
    """Model version response."""
    id: UUID
    model_id: UUID
    version: str
    version_number: int
    description: Optional[str]
    stage: str
    run_id: Optional[str]
    experiment_id: Optional[str]
    source_uri: Optional[str]
    artifact_uri: Optional[str]
    artifact_size_bytes: Optional[int]
    input_schema: Optional[Dict[str, Any]]
    output_schema: Optional[Dict[str, Any]]
    parameters: Dict[str, Any]
    metrics: Dict[str, float]
    tags: List[str]
    metadata: Dict[str, Any]
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class StageTransitionRequest(BaseModel):
    """Stage transition request."""
    target_stage: str = Field(..., description="Target stage (staging, production, archived)")
    archive_existing: bool = Field(True, description="Archive existing version in target stage")
    comment: Optional[str] = None


class MetricAddRequest(BaseModel):
    """Add metrics to version."""
    metrics: Dict[str, float]
    timestamp: Optional[datetime] = None
    step: Optional[int] = None


# ================================================================
# Endpoints
# ================================================================

@router.post("", response_model=VersionResponse, status_code=201)
async def create_version(
    data: VersionCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new model version."""
    # Verify model exists
    model_result = await db.execute(
        select(Model).where(Model.id == data.model_id)
    )
    model = model_result.scalar_one_or_none()
    
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    
    # Check version limit
    if model.version_count >= settings.MAX_VERSIONS_PER_MODEL:
        raise HTTPException(
            status_code=400,
            detail=f"Model has reached maximum versions ({settings.MAX_VERSIONS_PER_MODEL})"
        )
    
    # Generate version number
    version_number = model.version_count + 1
    version_string = f"v{version_number}"
    
    version = ModelVersion(
        id=uuid4(),
        model_id=data.model_id,
        version=version_string,
        version_number=version_number,
        description=data.description,
        stage="development",
        run_id=data.run_id,
        experiment_id=data.experiment_id,
        source_uri=data.source_uri,
        input_schema=data.input_schema,
        output_schema=data.output_schema,
        parameters=data.parameters,
        metrics=data.metrics,
        tags=data.tags,
        metadata=data.metadata,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(version)
    
    # Update model
    model.version_count = version_number
    model.latest_version = version_string
    model.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(version)
    
    return VersionResponse(
        id=version.id,
        model_id=version.model_id,
        version=version.version,
        version_number=version.version_number,
        description=version.description,
        stage=version.stage,
        run_id=version.run_id,
        experiment_id=version.experiment_id,
        source_uri=version.source_uri,
        artifact_uri=version.artifact_uri,
        artifact_size_bytes=version.artifact_size_bytes,
        input_schema=version.input_schema,
        output_schema=version.output_schema,
        parameters=version.parameters or {},
        metrics=version.metrics or {},
        tags=version.tags or [],
        metadata=version.metadata or {},
        created_by=version.created_by,
        created_at=version.created_at,
        updated_at=version.updated_at
    )


@router.get("", response_model=List[VersionResponse])
async def list_versions(
    model_id: Optional[UUID] = Query(None),
    stage: Optional[str] = Query(None),
    run_id: Optional[str] = Query(None),
    tags: Optional[List[str]] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List model versions with filters."""
    query = select(ModelVersion)
    
    if model_id:
        query = query.where(ModelVersion.model_id == model_id)
    if stage:
        query = query.where(ModelVersion.stage == stage)
    if run_id:
        query = query.where(ModelVersion.run_id == run_id)
    if tags:
        query = query.where(ModelVersion.tags.contains(tags))
    
    query = query.order_by(ModelVersion.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    versions = result.scalars().all()
    
    return [
        VersionResponse(
            id=v.id,
            model_id=v.model_id,
            version=v.version,
            version_number=v.version_number,
            description=v.description,
            stage=v.stage,
            run_id=v.run_id,
            experiment_id=v.experiment_id,
            source_uri=v.source_uri,
            artifact_uri=v.artifact_uri,
            artifact_size_bytes=v.artifact_size_bytes,
            input_schema=v.input_schema,
            output_schema=v.output_schema,
            parameters=v.parameters or {},
            metrics=v.metrics or {},
            tags=v.tags or [],
            metadata=v.metadata or {},
            created_by=v.created_by,
            created_at=v.created_at,
            updated_at=v.updated_at
        )
        for v in versions
    ]


@router.get("/{version_id}", response_model=VersionResponse)
async def get_version(
    version_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get model version by ID."""
    result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == version_id)
    )
    version = result.scalar_one_or_none()
    
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    
    return VersionResponse(
        id=version.id,
        model_id=version.model_id,
        version=version.version,
        version_number=version.version_number,
        description=version.description,
        stage=version.stage,
        run_id=version.run_id,
        experiment_id=version.experiment_id,
        source_uri=version.source_uri,
        artifact_uri=version.artifact_uri,
        artifact_size_bytes=version.artifact_size_bytes,
        input_schema=version.input_schema,
        output_schema=version.output_schema,
        parameters=version.parameters or {},
        metrics=version.metrics or {},
        tags=version.tags or [],
        metadata=version.metadata or {},
        created_by=version.created_by,
        created_at=version.created_at,
        updated_at=version.updated_at
    )


@router.get("/model/{model_id}/latest", response_model=VersionResponse)
async def get_latest_version(
    model_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get latest version of a model."""
    result = await db.execute(
        select(ModelVersion)
        .where(ModelVersion.model_id == model_id)
        .order_by(ModelVersion.version_number.desc())
        .limit(1)
    )
    version = result.scalar_one_or_none()
    
    if not version:
        raise HTTPException(status_code=404, detail="No versions found for model")
    
    return VersionResponse(
        id=version.id,
        model_id=version.model_id,
        version=version.version,
        version_number=version.version_number,
        description=version.description,
        stage=version.stage,
        run_id=version.run_id,
        experiment_id=version.experiment_id,
        source_uri=version.source_uri,
        artifact_uri=version.artifact_uri,
        artifact_size_bytes=version.artifact_size_bytes,
        input_schema=version.input_schema,
        output_schema=version.output_schema,
        parameters=version.parameters or {},
        metrics=version.metrics or {},
        tags=version.tags or [],
        metadata=version.metadata or {},
        created_by=version.created_by,
        created_at=version.created_at,
        updated_at=version.updated_at
    )


@router.get("/model/{model_id}/production", response_model=VersionResponse)
async def get_production_version(
    model_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get production version of a model."""
    result = await db.execute(
        select(ModelVersion)
        .where(and_(
            ModelVersion.model_id == model_id,
            ModelVersion.stage == "production"
        ))
    )
    version = result.scalar_one_or_none()
    
    if not version:
        raise HTTPException(status_code=404, detail="No production version found")
    
    return VersionResponse(
        id=version.id,
        model_id=version.model_id,
        version=version.version,
        version_number=version.version_number,
        description=version.description,
        stage=version.stage,
        run_id=version.run_id,
        experiment_id=version.experiment_id,
        source_uri=version.source_uri,
        artifact_uri=version.artifact_uri,
        artifact_size_bytes=version.artifact_size_bytes,
        input_schema=version.input_schema,
        output_schema=version.output_schema,
        parameters=version.parameters or {},
        metrics=version.metrics or {},
        tags=version.tags or [],
        metadata=version.metadata or {},
        created_by=version.created_by,
        created_at=version.created_at,
        updated_at=version.updated_at
    )


@router.put("/{version_id}", response_model=VersionResponse)
async def update_version(
    version_id: UUID = Path(...),
    data: VersionUpdate = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Update model version metadata."""
    result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == version_id)
    )
    version = result.scalar_one_or_none()
    
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(version, key, value)
    
    version.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(version)
    
    return VersionResponse(
        id=version.id,
        model_id=version.model_id,
        version=version.version,
        version_number=version.version_number,
        description=version.description,
        stage=version.stage,
        run_id=version.run_id,
        experiment_id=version.experiment_id,
        source_uri=version.source_uri,
        artifact_uri=version.artifact_uri,
        artifact_size_bytes=version.artifact_size_bytes,
        input_schema=version.input_schema,
        output_schema=version.output_schema,
        parameters=version.parameters or {},
        metrics=version.metrics or {},
        tags=version.tags or [],
        metadata=version.metadata or {},
        created_by=version.created_by,
        created_at=version.created_at,
        updated_at=version.updated_at
    )


@router.delete("/{version_id}")
async def delete_version(
    version_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Delete a model version."""
    result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == version_id)
    )
    version = result.scalar_one_or_none()
    
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    
    if version.stage == "production":
        raise HTTPException(
            status_code=400,
            detail="Cannot delete production version. Transition to archived first."
        )
    
    # Update model version count
    await db.execute(
        update(Model)
        .where(Model.id == version.model_id)
        .values(updated_at=datetime.utcnow())
    )
    
    await db.delete(version)
    await db.commit()
    
    return {"message": f"Version {version_id} deleted"}


# ================================================================
# Stage Transitions
# ================================================================

@router.post("/{version_id}/stage", response_model=VersionResponse)
async def transition_stage(
    version_id: UUID = Path(...),
    data: StageTransitionRequest = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Transition model version to a new stage."""
    if data.target_stage not in settings.MODEL_STAGES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid stage: {data.target_stage}. Valid: {settings.MODEL_STAGES}"
        )
    
    result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == version_id)
    )
    version = result.scalar_one_or_none()
    
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    
    # Check approval for production
    if data.target_stage == "production" and settings.REQUIRE_APPROVAL_FOR_PRODUCTION:
        # In real implementation, check approvals
        pass
    
    # Archive existing version in target stage
    if data.archive_existing and data.target_stage in ["staging", "production"]:
        await db.execute(
            update(ModelVersion)
            .where(and_(
                ModelVersion.model_id == version.model_id,
                ModelVersion.stage == data.target_stage,
                ModelVersion.id != version_id
            ))
            .values(stage="archived", updated_at=datetime.utcnow())
        )
    
    # Update version stage
    old_stage = version.stage
    version.stage = data.target_stage
    version.updated_at = datetime.utcnow()
    
    # Update model's production version
    if data.target_stage == "production":
        await db.execute(
            update(Model)
            .where(Model.id == version.model_id)
            .values(production_version=version.version, updated_at=datetime.utcnow())
        )
    elif old_stage == "production":
        await db.execute(
            update(Model)
            .where(Model.id == version.model_id)
            .values(production_version=None, updated_at=datetime.utcnow())
        )
    
    await db.commit()
    await db.refresh(version)
    
    return VersionResponse(
        id=version.id,
        model_id=version.model_id,
        version=version.version,
        version_number=version.version_number,
        description=version.description,
        stage=version.stage,
        run_id=version.run_id,
        experiment_id=version.experiment_id,
        source_uri=version.source_uri,
        artifact_uri=version.artifact_uri,
        artifact_size_bytes=version.artifact_size_bytes,
        input_schema=version.input_schema,
        output_schema=version.output_schema,
        parameters=version.parameters or {},
        metrics=version.metrics or {},
        tags=version.tags or [],
        metadata=version.metadata or {},
        created_by=version.created_by,
        created_at=version.created_at,
        updated_at=version.updated_at
    )


# ================================================================
# Metrics
# ================================================================

@router.get("/{version_id}/metrics")
async def get_version_metrics(
    version_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get all metrics for a model version."""
    result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == version_id)
    )
    version = result.scalar_one_or_none()
    
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    
    # Get metric history
    metrics_result = await db.execute(
        select(ModelMetric)
        .where(ModelMetric.version_id == version_id)
        .order_by(ModelMetric.timestamp.desc())
        .limit(1000)
    )
    metric_history = metrics_result.scalars().all()
    
    return {
        "version_id": str(version_id),
        "training_metrics": version.metrics or {},
        "metric_history": [
            {
                "name": m.name,
                "value": m.value,
                "step": m.step,
                "timestamp": m.timestamp.isoformat()
            }
            for m in metric_history
        ]
    }


@router.post("/{version_id}/metrics")
async def add_version_metrics(
    version_id: UUID = Path(...),
    data: MetricAddRequest = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Add metrics to a model version."""
    result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == version_id)
    )
    version = result.scalar_one_or_none()
    
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    
    timestamp = data.timestamp or datetime.utcnow()
    
    # Add metrics to history
    for name, value in data.metrics.items():
        metric = ModelMetric(
            id=uuid4(),
            version_id=version_id,
            name=name,
            value=value,
            step=data.step,
            timestamp=timestamp
        )
        db.add(metric)
    
    # Update version metrics
    current_metrics = version.metrics or {}
    current_metrics.update(data.metrics)
    version.metrics = current_metrics
    version.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"message": f"Added {len(data.metrics)} metrics"}


# ================================================================
# Comparison
# ================================================================

@router.get("/compare")
async def compare_versions(
    version_ids: List[UUID] = Query(..., min_length=2, max_length=5),
    db: AsyncSession = Depends(get_db)
):
    """Compare multiple model versions."""
    result = await db.execute(
        select(ModelVersion).where(ModelVersion.id.in_(version_ids))
    )
    versions = result.scalars().all()
    
    if len(versions) != len(version_ids):
        raise HTTPException(status_code=404, detail="Some versions not found")
    
    # Build comparison
    comparison = {
        "versions": [],
        "metrics_comparison": {},
        "parameters_comparison": {}
    }
    
    all_metric_keys = set()
    all_param_keys = set()
    
    for v in versions:
        comparison["versions"].append({
            "id": str(v.id),
            "version": v.version,
            "stage": v.stage,
            "created_at": v.created_at.isoformat()
        })
        
        all_metric_keys.update((v.metrics or {}).keys())
        all_param_keys.update((v.parameters or {}).keys())
    
    # Compare metrics
    for key in all_metric_keys:
        comparison["metrics_comparison"][key] = {
            str(v.id): (v.metrics or {}).get(key)
            for v in versions
        }
    
    # Compare parameters
    for key in all_param_keys:
        comparison["parameters_comparison"][key] = {
            str(v.id): (v.parameters or {}).get(key)
            for v in versions
        }
    
    return comparison
