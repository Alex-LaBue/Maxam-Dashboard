"""
IQ-167 V5.0 ULTRA - Model Registry Service
Models Router - Core model management endpoints.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func, delete

from database import get_db
from models import Model, ModelVersion, ModelTag
from config import settings

router = APIRouter(prefix="/models", tags=["Models"])


# ================================================================
# Request/Response Schemas
# ================================================================

class ModelCreate(BaseModel):
    """Model creation request."""
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    framework: str = Field(..., description="ML framework (pytorch, tensorflow, etc.)")
    model_type: str = Field(..., description="Model type (classifier, regressor, etc.)")
    agent_type: Optional[str] = Field(None, description="Associated agent type")
    owner: Optional[str] = None
    team: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    labels: Dict[str, str] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ModelUpdate(BaseModel):
    """Model update request."""
    description: Optional[str] = None
    owner: Optional[str] = None
    team: Optional[str] = None
    tags: Optional[List[str]] = None
    labels: Optional[Dict[str, str]] = None
    metadata: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class ModelResponse(BaseModel):
    """Model response."""
    id: UUID
    name: str
    description: Optional[str]
    framework: str
    model_type: str
    agent_type: Optional[str]
    owner: Optional[str]
    team: Optional[str]
    tags: List[str]
    labels: Dict[str, str]
    metadata: Dict[str, Any]
    version_count: int
    latest_version: Optional[str]
    production_version: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ModelDetailResponse(ModelResponse):
    """Detailed model response with versions."""
    versions: List[Dict[str, Any]]
    deployment_count: int


class ModelSearchResponse(BaseModel):
    """Model search response."""
    models: List[ModelResponse]
    total: int
    page: int
    page_size: int


# ================================================================
# Endpoints
# ================================================================

@router.post("", response_model=ModelResponse, status_code=201)
async def create_model(
    data: ModelCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new model."""
    # Validate framework
    if data.framework not in settings.SUPPORTED_FRAMEWORKS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported framework: {data.framework}. Supported: {settings.SUPPORTED_FRAMEWORKS}"
        )
    
    # Validate agent type
    if data.agent_type and data.agent_type not in settings.AGENT_MODEL_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid agent type: {data.agent_type}"
        )
    
    # Check for duplicate name
    existing = await db.execute(
        select(Model).where(Model.name == data.name)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"Model '{data.name}' already exists")
    
    model = Model(
        id=uuid4(),
        name=data.name,
        description=data.description,
        framework=data.framework,
        model_type=data.model_type,
        agent_type=data.agent_type,
        owner=data.owner,
        team=data.team,
        tags=data.tags,
        labels=data.labels,
        metadata=data.metadata,
        version_count=0,
        is_active=True,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(model)
    await db.commit()
    await db.refresh(model)
    
    return ModelResponse(
        id=model.id,
        name=model.name,
        description=model.description,
        framework=model.framework,
        model_type=model.model_type,
        agent_type=model.agent_type,
        owner=model.owner,
        team=model.team,
        tags=model.tags or [],
        labels=model.labels or {},
        metadata=model.metadata or {},
        version_count=model.version_count,
        latest_version=model.latest_version,
        production_version=model.production_version,
        is_active=model.is_active,
        created_at=model.created_at,
        updated_at=model.updated_at
    )


@router.get("", response_model=List[ModelResponse])
async def list_models(
    framework: Optional[str] = Query(None),
    model_type: Optional[str] = Query(None),
    agent_type: Optional[str] = Query(None),
    owner: Optional[str] = Query(None),
    team: Optional[str] = Query(None),
    tags: Optional[List[str]] = Query(None),
    is_active: Optional[bool] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List models with filters."""
    query = select(Model)
    
    if framework:
        query = query.where(Model.framework == framework)
    if model_type:
        query = query.where(Model.model_type == model_type)
    if agent_type:
        query = query.where(Model.agent_type == agent_type)
    if owner:
        query = query.where(Model.owner == owner)
    if team:
        query = query.where(Model.team == team)
    if tags:
        query = query.where(Model.tags.contains(tags))
    if is_active is not None:
        query = query.where(Model.is_active == is_active)
    if search:
        query = query.where(
            or_(
                Model.name.ilike(f"%{search}%"),
                Model.description.ilike(f"%{search}%")
            )
        )
    
    query = query.order_by(Model.name)
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    models = result.scalars().all()
    
    return [
        ModelResponse(
            id=m.id,
            name=m.name,
            description=m.description,
            framework=m.framework,
            model_type=m.model_type,
            agent_type=m.agent_type,
            owner=m.owner,
            team=m.team,
            tags=m.tags or [],
            labels=m.labels or {},
            metadata=m.metadata or {},
            version_count=m.version_count,
            latest_version=m.latest_version,
            production_version=m.production_version,
            is_active=m.is_active,
            created_at=m.created_at,
            updated_at=m.updated_at
        )
        for m in models
    ]


@router.get("/search", response_model=ModelSearchResponse)
async def search_models(
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """Search models by name or description."""
    # Count total
    count_query = select(func.count(Model.id)).where(
        or_(
            Model.name.ilike(f"%{q}%"),
            Model.description.ilike(f"%{q}%")
        )
    )
    total_result = await db.execute(count_query)
    total = total_result.scalar()
    
    # Get results
    query = select(Model).where(
        or_(
            Model.name.ilike(f"%{q}%"),
            Model.description.ilike(f"%{q}%")
        )
    ).order_by(Model.name)
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    models = result.scalars().all()
    
    return ModelSearchResponse(
        models=[
            ModelResponse(
                id=m.id,
                name=m.name,
                description=m.description,
                framework=m.framework,
                model_type=m.model_type,
                agent_type=m.agent_type,
                owner=m.owner,
                team=m.team,
                tags=m.tags or [],
                labels=m.labels or {},
                metadata=m.metadata or {},
                version_count=m.version_count,
                latest_version=m.latest_version,
                production_version=m.production_version,
                is_active=m.is_active,
                created_at=m.created_at,
                updated_at=m.updated_at
            )
            for m in models
        ],
        total=total,
        page=page,
        page_size=page_size
    )


@router.get("/frameworks")
async def list_frameworks():
    """List supported ML frameworks."""
    from config import FRAMEWORK_CONFIGS
    return {
        "frameworks": settings.SUPPORTED_FRAMEWORKS,
        "configs": FRAMEWORK_CONFIGS
    }


@router.get("/types")
async def list_model_types():
    """List model types by agent."""
    return {
        "agent_model_types": settings.AGENT_MODEL_TYPES,
        "stages": settings.MODEL_STAGES
    }


@router.get("/{model_id}", response_model=ModelDetailResponse)
async def get_model(
    model_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get model by ID with details."""
    result = await db.execute(
        select(Model).where(Model.id == model_id)
    )
    model = result.scalar_one_or_none()
    
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    
    # Get versions
    versions_result = await db.execute(
        select(ModelVersion).where(ModelVersion.model_id == model_id)
        .order_by(ModelVersion.version_number.desc())
        .limit(10)
    )
    versions = versions_result.scalars().all()
    
    return ModelDetailResponse(
        id=model.id,
        name=model.name,
        description=model.description,
        framework=model.framework,
        model_type=model.model_type,
        agent_type=model.agent_type,
        owner=model.owner,
        team=model.team,
        tags=model.tags or [],
        labels=model.labels or {},
        metadata=model.metadata or {},
        version_count=model.version_count,
        latest_version=model.latest_version,
        production_version=model.production_version,
        is_active=model.is_active,
        created_at=model.created_at,
        updated_at=model.updated_at,
        versions=[
            {
                "id": str(v.id),
                "version": v.version,
                "version_number": v.version_number,
                "stage": v.stage,
                "created_at": v.created_at.isoformat()
            }
            for v in versions
        ],
        deployment_count=0  # TODO: Count deployments
    )


@router.get("/by-name/{name}", response_model=ModelResponse)
async def get_model_by_name(
    name: str = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get model by name."""
    result = await db.execute(
        select(Model).where(Model.name == name)
    )
    model = result.scalar_one_or_none()
    
    if not model:
        raise HTTPException(status_code=404, detail=f"Model '{name}' not found")
    
    return ModelResponse(
        id=model.id,
        name=model.name,
        description=model.description,
        framework=model.framework,
        model_type=model.model_type,
        agent_type=model.agent_type,
        owner=model.owner,
        team=model.team,
        tags=model.tags or [],
        labels=model.labels or {},
        metadata=model.metadata or {},
        version_count=model.version_count,
        latest_version=model.latest_version,
        production_version=model.production_version,
        is_active=model.is_active,
        created_at=model.created_at,
        updated_at=model.updated_at
    )


@router.put("/{model_id}", response_model=ModelResponse)
async def update_model(
    model_id: UUID = Path(...),
    data: ModelUpdate = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Update model metadata."""
    result = await db.execute(
        select(Model).where(Model.id == model_id)
    )
    model = result.scalar_one_or_none()
    
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(model, key, value)
    
    model.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(model)
    
    return ModelResponse(
        id=model.id,
        name=model.name,
        description=model.description,
        framework=model.framework,
        model_type=model.model_type,
        agent_type=model.agent_type,
        owner=model.owner,
        team=model.team,
        tags=model.tags or [],
        labels=model.labels or {},
        metadata=model.metadata or {},
        version_count=model.version_count,
        latest_version=model.latest_version,
        production_version=model.production_version,
        is_active=model.is_active,
        created_at=model.created_at,
        updated_at=model.updated_at
    )


@router.delete("/{model_id}")
async def delete_model(
    model_id: UUID = Path(...),
    force: bool = Query(False, description="Force delete including all versions"),
    db: AsyncSession = Depends(get_db)
):
    """Delete a model."""
    result = await db.execute(
        select(Model).where(Model.id == model_id)
    )
    model = result.scalar_one_or_none()
    
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    
    if model.version_count > 0 and not force:
        raise HTTPException(
            status_code=400,
            detail=f"Model has {model.version_count} versions. Use force=true to delete."
        )
    
    if force:
        # Delete all versions first
        await db.execute(
            delete(ModelVersion).where(ModelVersion.model_id == model_id)
        )
    
    await db.delete(model)
    await db.commit()
    
    return {"message": f"Model {model_id} deleted successfully"}


@router.post("/{model_id}/archive")
async def archive_model(
    model_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Archive a model."""
    result = await db.execute(
        select(Model).where(Model.id == model_id)
    )
    model = result.scalar_one_or_none()
    
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    
    model.is_active = False
    model.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"message": f"Model {model_id} archived"}


@router.post("/{model_id}/restore")
async def restore_model(
    model_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Restore an archived model."""
    result = await db.execute(
        select(Model).where(Model.id == model_id)
    )
    model = result.scalar_one_or_none()
    
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    
    model.is_active = True
    model.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"message": f"Model {model_id} restored"}


# ================================================================
# Agent-specific Endpoints
# ================================================================

@router.get("/agents/{agent_type}", response_model=List[ModelResponse])
async def get_models_by_agent(
    agent_type: str = Path(...),
    include_archived: bool = Query(False),
    db: AsyncSession = Depends(get_db)
):
    """Get all models for a specific agent type."""
    if agent_type not in settings.AGENT_MODEL_TYPES:
        raise HTTPException(status_code=400, detail=f"Invalid agent type: {agent_type}")
    
    query = select(Model).where(Model.agent_type == agent_type)
    
    if not include_archived:
        query = query.where(Model.is_active == True)
    
    query = query.order_by(Model.name)
    
    result = await db.execute(query)
    models = result.scalars().all()
    
    return [
        ModelResponse(
            id=m.id,
            name=m.name,
            description=m.description,
            framework=m.framework,
            model_type=m.model_type,
            agent_type=m.agent_type,
            owner=m.owner,
            team=m.team,
            tags=m.tags or [],
            labels=m.labels or {},
            metadata=m.metadata or {},
            version_count=m.version_count,
            latest_version=m.latest_version,
            production_version=m.production_version,
            is_active=m.is_active,
            created_at=m.created_at,
            updated_at=m.updated_at
        )
        for m in models
    ]


@router.get("/agents/{agent_type}/production")
async def get_production_models_by_agent(
    agent_type: str = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get production models for an agent type."""
    if agent_type not in settings.AGENT_MODEL_TYPES:
        raise HTTPException(status_code=400, detail=f"Invalid agent type: {agent_type}")
    
    query = select(Model).where(
        and_(
            Model.agent_type == agent_type,
            Model.is_active == True,
            Model.production_version.isnot(None)
        )
    )
    
    result = await db.execute(query)
    models = result.scalars().all()
    
    return {
        "agent_type": agent_type,
        "production_models": [
            {
                "model_id": str(m.id),
                "name": m.name,
                "production_version": m.production_version,
                "model_type": m.model_type,
                "framework": m.framework
            }
            for m in models
        ],
        "count": len(models)
    }
