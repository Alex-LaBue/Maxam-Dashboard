"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Experiments Router - Experiment management endpoints.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_, update

from database import get_db
from models import Project, Experiment, Run
from config import settings, EXPERIMENT_TYPES
from redis_client import redis_client

router = APIRouter(prefix="/experiments", tags=["Experiments"])


# ================================================================
# Request/Response Schemas
# ================================================================

class ExperimentCreate(BaseModel):
    """Experiment creation request."""
    project_id: UUID
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    experiment_type: str = Field(default="training")
    hypothesis: Optional[str] = None
    objective_metric: Optional[str] = None
    objective_direction: str = Field(default="minimize")
    owner: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    labels: Dict[str, str] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ExperimentUpdate(BaseModel):
    """Experiment update request."""
    description: Optional[str] = None
    hypothesis: Optional[str] = None
    objective_metric: Optional[str] = None
    objective_direction: Optional[str] = None
    tags: Optional[List[str]] = None
    labels: Optional[Dict[str, str]] = None
    metadata: Optional[Dict[str, Any]] = None


class ExperimentResponse(BaseModel):
    """Experiment response."""
    id: UUID
    project_id: UUID
    name: str
    description: Optional[str]
    experiment_type: str
    hypothesis: Optional[str]
    objective_metric: Optional[str]
    objective_direction: str
    owner: Optional[str]
    tags: List[str]
    labels: Dict[str, str]
    metadata: Dict[str, Any]
    status: str
    is_archived: bool
    run_count: int
    completed_runs: int
    best_run_id: Optional[UUID]
    best_metric_value: Optional[float]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ================================================================
# Endpoints
# ================================================================

@router.post("", response_model=ExperimentResponse, status_code=201)
async def create_experiment(
    data: ExperimentCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new experiment."""
    # Validate experiment type
    if data.experiment_type not in EXPERIMENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid experiment type. Valid: {list(EXPERIMENT_TYPES.keys())}"
        )
    
    # Verify project exists
    project_result = await db.execute(
        select(Project).where(Project.id == data.project_id)
    )
    project = project_result.scalar_one_or_none()
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Check experiment limit
    if project.experiment_count >= settings.MAX_EXPERIMENTS_PER_PROJECT:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum experiments ({settings.MAX_EXPERIMENTS_PER_PROJECT}) reached"
        )
    
    # Check for duplicate name within project
    existing = await db.execute(
        select(Experiment).where(
            Experiment.project_id == data.project_id,
            Experiment.name == data.name
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=400,
            detail=f"Experiment '{data.name}' already exists in this project"
        )
    
    experiment = Experiment(
        id=uuid4(),
        project_id=data.project_id,
        name=data.name,
        description=data.description,
        experiment_type=data.experiment_type,
        hypothesis=data.hypothesis,
        objective_metric=data.objective_metric,
        objective_direction=data.objective_direction,
        owner=data.owner,
        tags=data.tags,
        labels=data.labels,
        metadata=data.metadata,
        status="active",
        is_archived=False,
        run_count=0,
        completed_runs=0,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(experiment)
    
    # Update project count
    project.experiment_count += 1
    project.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(experiment)
    
    return ExperimentResponse(
        id=experiment.id,
        project_id=experiment.project_id,
        name=experiment.name,
        description=experiment.description,
        experiment_type=experiment.experiment_type,
        hypothesis=experiment.hypothesis,
        objective_metric=experiment.objective_metric,
        objective_direction=experiment.objective_direction,
        owner=experiment.owner,
        tags=experiment.tags or [],
        labels=experiment.labels or {},
        metadata=experiment.metadata or {},
        status=experiment.status,
        is_archived=experiment.is_archived,
        run_count=experiment.run_count,
        completed_runs=experiment.completed_runs,
        best_run_id=experiment.best_run_id,
        best_metric_value=experiment.best_metric_value,
        created_at=experiment.created_at,
        updated_at=experiment.updated_at
    )


@router.get("", response_model=List[ExperimentResponse])
async def list_experiments(
    project_id: Optional[UUID] = Query(None),
    experiment_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    owner: Optional[str] = Query(None),
    is_archived: Optional[bool] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List experiments with filters."""
    query = select(Experiment)
    
    if project_id:
        query = query.where(Experiment.project_id == project_id)
    if experiment_type:
        query = query.where(Experiment.experiment_type == experiment_type)
    if status:
        query = query.where(Experiment.status == status)
    if owner:
        query = query.where(Experiment.owner == owner)
    if is_archived is not None:
        query = query.where(Experiment.is_archived == is_archived)
    if search:
        query = query.where(
            or_(
                Experiment.name.ilike(f"%{search}%"),
                Experiment.description.ilike(f"%{search}%")
            )
        )
    
    query = query.order_by(Experiment.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    experiments = result.scalars().all()
    
    return [
        ExperimentResponse(
            id=e.id,
            project_id=e.project_id,
            name=e.name,
            description=e.description,
            experiment_type=e.experiment_type,
            hypothesis=e.hypothesis,
            objective_metric=e.objective_metric,
            objective_direction=e.objective_direction,
            owner=e.owner,
            tags=e.tags or [],
            labels=e.labels or {},
            metadata=e.metadata or {},
            status=e.status,
            is_archived=e.is_archived,
            run_count=e.run_count,
            completed_runs=e.completed_runs,
            best_run_id=e.best_run_id,
            best_metric_value=e.best_metric_value,
            created_at=e.created_at,
            updated_at=e.updated_at
        )
        for e in experiments
    ]


@router.get("/types")
async def list_experiment_types():
    """List available experiment types."""
    return {
        "experiment_types": EXPERIMENT_TYPES,
        "directions": ["minimize", "maximize"]
    }


@router.get("/{experiment_id}", response_model=ExperimentResponse)
async def get_experiment(
    experiment_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get experiment by ID."""
    # Check cache
    cached = await redis_client.get_cached_experiment(experiment_id)
    if cached:
        return ExperimentResponse(**cached)
    
    result = await db.execute(
        select(Experiment).where(Experiment.id == experiment_id)
    )
    experiment = result.scalar_one_or_none()
    
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")
    
    response = ExperimentResponse(
        id=experiment.id,
        project_id=experiment.project_id,
        name=experiment.name,
        description=experiment.description,
        experiment_type=experiment.experiment_type,
        hypothesis=experiment.hypothesis,
        objective_metric=experiment.objective_metric,
        objective_direction=experiment.objective_direction,
        owner=experiment.owner,
        tags=experiment.tags or [],
        labels=experiment.labels or {},
        metadata=experiment.metadata or {},
        status=experiment.status,
        is_archived=experiment.is_archived,
        run_count=experiment.run_count,
        completed_runs=experiment.completed_runs,
        best_run_id=experiment.best_run_id,
        best_metric_value=experiment.best_metric_value,
        created_at=experiment.created_at,
        updated_at=experiment.updated_at
    )
    
    # Cache response
    await redis_client.cache_experiment(experiment_id, response.model_dump(mode="json"))
    
    return response


@router.put("/{experiment_id}", response_model=ExperimentResponse)
async def update_experiment(
    experiment_id: UUID = Path(...),
    data: ExperimentUpdate = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Update experiment."""
    result = await db.execute(
        select(Experiment).where(Experiment.id == experiment_id)
    )
    experiment = result.scalar_one_or_none()
    
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")
    
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(experiment, key, value)
    
    experiment.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(experiment)
    
    # Invalidate cache
    await redis_client.invalidate_experiment(experiment_id)
    
    return ExperimentResponse(
        id=experiment.id,
        project_id=experiment.project_id,
        name=experiment.name,
        description=experiment.description,
        experiment_type=experiment.experiment_type,
        hypothesis=experiment.hypothesis,
        objective_metric=experiment.objective_metric,
        objective_direction=experiment.objective_direction,
        owner=experiment.owner,
        tags=experiment.tags or [],
        labels=experiment.labels or {},
        metadata=experiment.metadata or {},
        status=experiment.status,
        is_archived=experiment.is_archived,
        run_count=experiment.run_count,
        completed_runs=experiment.completed_runs,
        best_run_id=experiment.best_run_id,
        best_metric_value=experiment.best_metric_value,
        created_at=experiment.created_at,
        updated_at=experiment.updated_at
    )


@router.delete("/{experiment_id}")
async def delete_experiment(
    experiment_id: UUID = Path(...),
    force: bool = Query(False),
    db: AsyncSession = Depends(get_db)
):
    """Delete experiment."""
    result = await db.execute(
        select(Experiment).where(Experiment.id == experiment_id)
    )
    experiment = result.scalar_one_or_none()
    
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")
    
    if experiment.run_count > 0 and not force:
        raise HTTPException(
            status_code=400,
            detail=f"Experiment has {experiment.run_count} runs. Use force=true to delete."
        )
    
    # Update project count
    await db.execute(
        update(Project)
        .where(Project.id == experiment.project_id)
        .values(
            experiment_count=Project.experiment_count - 1,
            updated_at=datetime.utcnow()
        )
    )
    
    await db.delete(experiment)
    await db.commit()
    
    # Invalidate cache
    await redis_client.invalidate_experiment(experiment_id)
    
    return {"message": f"Experiment {experiment_id} deleted"}


@router.post("/{experiment_id}/archive")
async def archive_experiment(
    experiment_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Archive an experiment."""
    result = await db.execute(
        select(Experiment).where(Experiment.id == experiment_id)
    )
    experiment = result.scalar_one_or_none()
    
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")
    
    experiment.is_archived = True
    experiment.status = "archived"
    experiment.updated_at = datetime.utcnow()
    
    await db.commit()
    await redis_client.invalidate_experiment(experiment_id)
    
    return {"experiment_id": str(experiment_id), "is_archived": True}


@router.post("/{experiment_id}/restore")
async def restore_experiment(
    experiment_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Restore an archived experiment."""
    result = await db.execute(
        select(Experiment).where(Experiment.id == experiment_id)
    )
    experiment = result.scalar_one_or_none()
    
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")
    
    experiment.is_archived = False
    experiment.status = "active"
    experiment.updated_at = datetime.utcnow()
    
    await db.commit()
    await redis_client.invalidate_experiment(experiment_id)
    
    return {"experiment_id": str(experiment_id), "is_archived": False}


@router.get("/{experiment_id}/leaderboard")
async def get_leaderboard(
    experiment_id: UUID = Path(...),
    metric: Optional[str] = Query(None),
    ascending: bool = Query(True),
    limit: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """Get experiment leaderboard."""
    result = await db.execute(
        select(Experiment).where(Experiment.id == experiment_id)
    )
    experiment = result.scalar_one_or_none()
    
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")
    
    metric_name = metric or experiment.objective_metric or "loss"
    
    # Get from Redis leaderboard
    leaderboard = await redis_client.get_leaderboard(
        experiment_id, metric_name, ascending, limit
    )
    
    return {
        "experiment_id": str(experiment_id),
        "metric": metric_name,
        "ascending": ascending,
        "leaderboard": leaderboard
    }


@router.get("/{experiment_id}/stats")
async def get_experiment_stats(
    experiment_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get experiment statistics."""
    result = await db.execute(
        select(Experiment).where(Experiment.id == experiment_id)
    )
    experiment = result.scalar_one_or_none()
    
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")
    
    # Count runs by status
    status_result = await db.execute(
        select(Run.status, func.count(Run.id))
        .where(Run.experiment_id == experiment_id)
        .group_by(Run.status)
    )
    by_status = dict(status_result.all())
    
    # Get active runs
    active_runs = await redis_client.get_active_runs()
    experiment_active = [
        rid for rid, data in active_runs.items()
        if data.get("experiment_id") == str(experiment_id)
    ]
    
    return {
        "experiment_id": str(experiment_id),
        "total_runs": experiment.run_count,
        "completed_runs": experiment.completed_runs,
        "runs_by_status": by_status,
        "active_runs": len(experiment_active),
        "best_run_id": str(experiment.best_run_id) if experiment.best_run_id else None,
        "best_metric_value": experiment.best_metric_value
    }
