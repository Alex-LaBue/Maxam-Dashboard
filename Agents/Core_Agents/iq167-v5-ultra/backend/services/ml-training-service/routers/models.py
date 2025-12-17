"""
IQ-167 V5.0 ULTRA - ML Training Service Models Router
API endpoints for model registry management.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db_session
from models import ModelStage, ModelFramework, ModelType
from services.model_registry_service import get_model_registry_service

router = APIRouter()


# ============================================================
# Request/Response Models
# ============================================================

class ModelCreate(BaseModel):
    """Request to register a model."""
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    model_type: Optional[ModelType] = None
    framework: Optional[ModelFramework] = None
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ModelUpdate(BaseModel):
    """Request to update a model."""
    description: Optional[str] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class ModelResponse(BaseModel):
    """Model response."""
    id: UUID
    name: str
    description: Optional[str]
    model_type: Optional[str]
    framework: Optional[str]
    tags: List[str]
    metadata: Dict[str, Any]
    owner_id: Optional[UUID]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class VersionCreate(BaseModel):
    """Request to create model version."""
    artifact_path: str = Field(..., min_length=1, max_length=500)
    run_id: Optional[UUID] = None
    input_schema: Optional[Dict[str, Any]] = None
    output_schema: Optional[Dict[str, Any]] = None
    metrics: Dict[str, float] = Field(default_factory=dict)
    requirements: Dict[str, str] = Field(default_factory=dict)
    conda_env: Optional[Dict[str, Any]] = None
    description: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class VersionResponse(BaseModel):
    """Model version response."""
    id: UUID
    model_id: UUID
    version: int
    stage: str
    run_id: Optional[UUID]
    artifact_path: str
    artifact_size_bytes: Optional[int]
    input_schema: Optional[Dict[str, Any]]
    output_schema: Optional[Dict[str, Any]]
    metrics: Dict[str, Any]
    requirements: Dict[str, Any]
    description: Optional[str]
    tags: List[str]
    approved_by: Optional[UUID]
    approved_at: Optional[datetime]
    created_at: datetime
    
    class Config:
        from_attributes = True


class StageTransition(BaseModel):
    """Request to transition version stage."""
    stage: ModelStage
    archive_existing: bool = True


class ModelListResponse(BaseModel):
    """Paginated model list."""
    models: List[ModelResponse]
    total: int
    limit: int
    offset: int


class VersionListResponse(BaseModel):
    """Paginated version list."""
    versions: List[VersionResponse]
    total: int
    limit: int
    offset: int


# ============================================================
# Model Endpoints
# ============================================================

@router.post("", response_model=ModelResponse)
async def register_model(
    request: ModelCreate,
    db: AsyncSession = Depends(get_db_session)
):
    """Register a new model."""
    service = get_model_registry_service(db)
    
    try:
        model = await service.register_model(
            name=request.name,
            description=request.description,
            model_type=request.model_type,
            framework=request.framework,
            tags=request.tags,
            metadata=request.metadata
        )
        
        return ModelResponse(
            id=model.id,
            name=model.name,
            description=model.description,
            model_type=model.model_type.value if model.model_type else None,
            framework=model.framework.value if model.framework else None,
            tags=model.tags or [],
            metadata=model.metadata or {},
            owner_id=model.owner_id,
            created_at=model.created_at,
            updated_at=model.updated_at
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("", response_model=ModelListResponse)
async def list_models(
    model_type: Optional[ModelType] = None,
    framework: Optional[ModelFramework] = None,
    tags: Optional[str] = Query(None, description="Comma-separated tags"),
    search: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session)
):
    """List registered models."""
    service = get_model_registry_service(db)
    
    tag_list = tags.split(",") if tags else None
    
    models, total = await service.list_models(
        model_type=model_type,
        framework=framework,
        tags=tag_list,
        search=search,
        limit=limit,
        offset=offset
    )
    
    return ModelListResponse(
        models=[
            ModelResponse(
                id=m.id,
                name=m.name,
                description=m.description,
                model_type=m.model_type.value if m.model_type else None,
                framework=m.framework.value if m.framework else None,
                tags=m.tags or [],
                metadata=m.metadata or {},
                owner_id=m.owner_id,
                created_at=m.created_at,
                updated_at=m.updated_at
            )
            for m in models
        ],
        total=total,
        limit=limit,
        offset=offset
    )


@router.get("/by-name/{model_name}", response_model=ModelResponse)
async def get_model_by_name(
    model_name: str,
    db: AsyncSession = Depends(get_db_session)
):
    """Get model by name."""
    service = get_model_registry_service(db)
    model = await service.get_model_by_name(model_name)
    
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    
    return ModelResponse(
        id=model.id,
        name=model.name,
        description=model.description,
        model_type=model.model_type.value if model.model_type else None,
        framework=model.framework.value if model.framework else None,
        tags=model.tags or [],
        metadata=model.metadata or {},
        owner_id=model.owner_id,
        created_at=model.created_at,
        updated_at=model.updated_at
    )


@router.get("/{model_id}", response_model=ModelResponse)
async def get_model(
    model_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get model by ID."""
    service = get_model_registry_service(db)
    model = await service.get_model(model_id)
    
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    
    return ModelResponse(
        id=model.id,
        name=model.name,
        description=model.description,
        model_type=model.model_type.value if model.model_type else None,
        framework=model.framework.value if model.framework else None,
        tags=model.tags or [],
        metadata=model.metadata or {},
        owner_id=model.owner_id,
        created_at=model.created_at,
        updated_at=model.updated_at
    )


@router.patch("/{model_id}", response_model=ModelResponse)
async def update_model(
    model_id: UUID,
    request: ModelUpdate,
    db: AsyncSession = Depends(get_db_session)
):
    """Update model metadata."""
    service = get_model_registry_service(db)
    
    try:
        model = await service.update_model(
            model_id=model_id,
            description=request.description,
            tags=request.tags,
            metadata=request.metadata
        )
        
        return ModelResponse(
            id=model.id,
            name=model.name,
            description=model.description,
            model_type=model.model_type.value if model.model_type else None,
            framework=model.framework.value if model.framework else None,
            tags=model.tags or [],
            metadata=model.metadata or {},
            owner_id=model.owner_id,
            created_at=model.created_at,
            updated_at=model.updated_at
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{model_id}")
async def delete_model(
    model_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Delete a model."""
    service = get_model_registry_service(db)
    
    try:
        await service.delete_model(model_id)
        return {"status": "deleted"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ============================================================
# Version Endpoints
# ============================================================

@router.post("/{model_id}/versions", response_model=VersionResponse)
async def create_version(
    model_id: UUID,
    request: VersionCreate,
    db: AsyncSession = Depends(get_db_session)
):
    """Create a new model version."""
    service = get_model_registry_service(db)
    
    try:
        version = await service.create_version(
            model_id=model_id,
            artifact_path=request.artifact_path,
            run_id=request.run_id,
            input_schema=request.input_schema,
            output_schema=request.output_schema,
            metrics=request.metrics,
            requirements=request.requirements,
            conda_env=request.conda_env,
            description=request.description,
            tags=request.tags,
            metadata=request.metadata
        )
        
        return VersionResponse(
            id=version.id,
            model_id=version.model_id,
            version=version.version,
            stage=version.stage.value,
            run_id=version.run_id,
            artifact_path=version.artifact_path,
            artifact_size_bytes=version.artifact_size_bytes,
            input_schema=version.input_schema,
            output_schema=version.output_schema,
            metrics=version.metrics or {},
            requirements=version.requirements or {},
            description=version.description,
            tags=version.tags or [],
            approved_by=version.approved_by,
            approved_at=version.approved_at,
            created_at=version.created_at
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{model_id}/versions", response_model=VersionListResponse)
async def list_versions(
    model_id: UUID,
    stage: Optional[ModelStage] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session)
):
    """List model versions."""
    service = get_model_registry_service(db)
    
    versions, total = await service.list_versions(
        model_id=model_id,
        stage=stage,
        limit=limit,
        offset=offset
    )
    
    return VersionListResponse(
        versions=[
            VersionResponse(
                id=v.id,
                model_id=v.model_id,
                version=v.version,
                stage=v.stage.value,
                run_id=v.run_id,
                artifact_path=v.artifact_path,
                artifact_size_bytes=v.artifact_size_bytes,
                input_schema=v.input_schema,
                output_schema=v.output_schema,
                metrics=v.metrics or {},
                requirements=v.requirements or {},
                description=v.description,
                tags=v.tags or [],
                approved_by=v.approved_by,
                approved_at=v.approved_at,
                created_at=v.created_at
            )
            for v in versions
        ],
        total=total,
        limit=limit,
        offset=offset
    )


@router.get("/versions/{version_id}", response_model=VersionResponse)
async def get_version(
    version_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get version by ID."""
    service = get_model_registry_service(db)
    version = await service.get_version(version_id)
    
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    
    return VersionResponse(
        id=version.id,
        model_id=version.model_id,
        version=version.version,
        stage=version.stage.value,
        run_id=version.run_id,
        artifact_path=version.artifact_path,
        artifact_size_bytes=version.artifact_size_bytes,
        input_schema=version.input_schema,
        output_schema=version.output_schema,
        metrics=version.metrics or {},
        requirements=version.requirements or {},
        description=version.description,
        tags=version.tags or [],
        approved_by=version.approved_by,
        approved_at=version.approved_at,
        created_at=version.created_at
    )


@router.get("/by-name/{model_name}/versions/latest", response_model=VersionResponse)
async def get_latest_version(
    model_name: str,
    stage: Optional[ModelStage] = None,
    db: AsyncSession = Depends(get_db_session)
):
    """Get latest version of a model."""
    service = get_model_registry_service(db)
    version = await service.get_latest_version(model_name, stage)
    
    if not version:
        raise HTTPException(status_code=404, detail="No version found")
    
    return VersionResponse(
        id=version.id,
        model_id=version.model_id,
        version=version.version,
        stage=version.stage.value,
        run_id=version.run_id,
        artifact_path=version.artifact_path,
        artifact_size_bytes=version.artifact_size_bytes,
        input_schema=version.input_schema,
        output_schema=version.output_schema,
        metrics=version.metrics or {},
        requirements=version.requirements or {},
        description=version.description,
        tags=version.tags or [],
        approved_by=version.approved_by,
        approved_at=version.approved_at,
        created_at=version.created_at
    )


@router.post("/versions/{version_id}/stage", response_model=VersionResponse)
async def transition_stage(
    version_id: UUID,
    request: StageTransition,
    db: AsyncSession = Depends(get_db_session)
):
    """Transition version to a new stage."""
    service = get_model_registry_service(db)
    
    try:
        version = await service.transition_version_stage(
            version_id=version_id,
            stage=request.stage,
            archive_existing=request.archive_existing
        )
        
        return VersionResponse(
            id=version.id,
            model_id=version.model_id,
            version=version.version,
            stage=version.stage.value,
            run_id=version.run_id,
            artifact_path=version.artifact_path,
            artifact_size_bytes=version.artifact_size_bytes,
            input_schema=version.input_schema,
            output_schema=version.output_schema,
            metrics=version.metrics or {},
            requirements=version.requirements or {},
            description=version.description,
            tags=version.tags or [],
            approved_by=version.approved_by,
            approved_at=version.approved_at,
            created_at=version.created_at
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/versions/compare")
async def compare_versions(
    version_ids: List[UUID],
    metrics: Optional[List[str]] = None,
    db: AsyncSession = Depends(get_db_session)
):
    """Compare multiple model versions."""
    service = get_model_registry_service(db)
    comparison = await service.compare_versions(version_ids, metrics)
    return comparison


@router.get("/versions/{version_id}/should-promote")
async def check_should_promote(
    version_id: UUID,
    baseline_stage: ModelStage = ModelStage.PRODUCTION,
    db: AsyncSession = Depends(get_db_session)
):
    """Check if version should be promoted."""
    service = get_model_registry_service(db)
    
    try:
        should_promote, details = await service.should_promote(
            version_id=version_id,
            baseline_stage=baseline_stage
        )
        return {"should_promote": should_promote, "details": details}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
