"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Studies Router - Hyperparameter optimization studies.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update

from database import get_db
from models import Experiment, HyperparameterStudy, Trial
from config import settings, SEARCH_ALGORITHMS, PARAMETER_TYPES, DEFAULT_HYPERPARAMETER_SPACES
from redis_client import redis_client

router = APIRouter(prefix="/studies", tags=["Hyperparameter Studies"])


# ================================================================
# Schemas
# ================================================================

class ParameterSpace(BaseModel):
    """Parameter space definition."""
    type: str = Field(..., description="float, int, categorical, bool")
    low: Optional[float] = None
    high: Optional[float] = None
    choices: Optional[List[Any]] = None
    log_scale: bool = False


class StudyCreate(BaseModel):
    """Study creation request."""
    experiment_id: UUID
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    objective_metric: str
    direction: str = Field(default="minimize")
    search_algorithm: str = Field(default="bayesian")
    search_space: Dict[str, ParameterSpace]
    max_trials: int = Field(default=100, ge=1, le=10000)
    max_concurrent_trials: int = Field(default=5, ge=1, le=50)
    timeout_hours: Optional[float] = None
    pruning_enabled: bool = True
    pruning_strategy: str = "median"
    pruning_warmup_steps: int = 10


class StudyResponse(BaseModel):
    """Study response."""
    id: UUID
    experiment_id: UUID
    name: str
    description: Optional[str]
    objective_metric: str
    direction: str
    search_algorithm: str
    search_space: Dict[str, Any]
    max_trials: int
    max_concurrent_trials: int
    timeout_hours: Optional[float]
    pruning_enabled: bool
    status: str
    trial_count: int
    completed_trials: int
    best_trial_id: Optional[UUID]
    best_value: Optional[float]
    best_params: Optional[Dict[str, Any]]
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]

    class Config:
        from_attributes = True


# ================================================================
# Endpoints
# ================================================================

@router.post("", response_model=StudyResponse, status_code=201)
async def create_study(
    data: StudyCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a hyperparameter study."""
    # Validate search algorithm
    if data.search_algorithm not in SEARCH_ALGORITHMS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid search algorithm. Valid: {list(SEARCH_ALGORITHMS.keys())}"
        )
    
    # Validate parameter types
    for param_name, param_config in data.search_space.items():
        if param_config.type not in PARAMETER_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid parameter type '{param_config.type}' for {param_name}"
            )
    
    # Verify experiment exists
    exp_result = await db.execute(
        select(Experiment).where(Experiment.id == data.experiment_id)
    )
    if not exp_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Experiment not found")
    
    study = HyperparameterStudy(
        id=uuid4(),
        experiment_id=data.experiment_id,
        name=data.name,
        description=data.description,
        objective_metric=data.objective_metric,
        direction=data.direction,
        search_algorithm=data.search_algorithm,
        search_space={k: v.model_dump() for k, v in data.search_space.items()},
        max_trials=data.max_trials,
        max_concurrent_trials=data.max_concurrent_trials,
        timeout_hours=data.timeout_hours,
        pruning_enabled=data.pruning_enabled,
        pruning_strategy=data.pruning_strategy,
        pruning_warmup_steps=data.pruning_warmup_steps,
        status="created",
        trial_count=0,
        completed_trials=0,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(study)
    await db.commit()
    await db.refresh(study)
    
    return StudyResponse(
        id=study.id,
        experiment_id=study.experiment_id,
        name=study.name,
        description=study.description,
        objective_metric=study.objective_metric,
        direction=study.direction,
        search_algorithm=study.search_algorithm,
        search_space=study.search_space,
        max_trials=study.max_trials,
        max_concurrent_trials=study.max_concurrent_trials,
        timeout_hours=study.timeout_hours,
        pruning_enabled=study.pruning_enabled,
        status=study.status,
        trial_count=study.trial_count,
        completed_trials=study.completed_trials,
        best_trial_id=study.best_trial_id,
        best_value=study.best_value,
        best_params=study.best_params,
        created_at=study.created_at,
        started_at=study.started_at,
        completed_at=study.completed_at
    )


@router.get("", response_model=List[StudyResponse])
async def list_studies(
    experiment_id: Optional[UUID] = Query(None),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List studies."""
    query = select(HyperparameterStudy)
    
    if experiment_id:
        query = query.where(HyperparameterStudy.experiment_id == experiment_id)
    if status:
        query = query.where(HyperparameterStudy.status == status)
    
    query = query.order_by(HyperparameterStudy.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    studies = result.scalars().all()
    
    return [
        StudyResponse(
            id=s.id,
            experiment_id=s.experiment_id,
            name=s.name,
            description=s.description,
            objective_metric=s.objective_metric,
            direction=s.direction,
            search_algorithm=s.search_algorithm,
            search_space=s.search_space or {},
            max_trials=s.max_trials,
            max_concurrent_trials=s.max_concurrent_trials,
            timeout_hours=s.timeout_hours,
            pruning_enabled=s.pruning_enabled,
            status=s.status,
            trial_count=s.trial_count,
            completed_trials=s.completed_trials,
            best_trial_id=s.best_trial_id,
            best_value=s.best_value,
            best_params=s.best_params,
            created_at=s.created_at,
            started_at=s.started_at,
            completed_at=s.completed_at
        )
        for s in studies
    ]


@router.get("/algorithms")
async def list_algorithms():
    """List available search algorithms."""
    return {"algorithms": SEARCH_ALGORITHMS}


@router.get("/parameter-types")
async def list_parameter_types():
    """List parameter types."""
    return {"parameter_types": PARAMETER_TYPES}


@router.get("/default-spaces")
async def get_default_spaces():
    """Get default hyperparameter spaces."""
    return {"default_spaces": DEFAULT_HYPERPARAMETER_SPACES}


@router.get("/{study_id}", response_model=StudyResponse)
async def get_study(
    study_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get study by ID."""
    result = await db.execute(
        select(HyperparameterStudy).where(HyperparameterStudy.id == study_id)
    )
    study = result.scalar_one_or_none()
    
    if not study:
        raise HTTPException(status_code=404, detail="Study not found")
    
    return StudyResponse(
        id=study.id,
        experiment_id=study.experiment_id,
        name=study.name,
        description=study.description,
        objective_metric=study.objective_metric,
        direction=study.direction,
        search_algorithm=study.search_algorithm,
        search_space=study.search_space or {},
        max_trials=study.max_trials,
        max_concurrent_trials=study.max_concurrent_trials,
        timeout_hours=study.timeout_hours,
        pruning_enabled=study.pruning_enabled,
        status=study.status,
        trial_count=study.trial_count,
        completed_trials=study.completed_trials,
        best_trial_id=study.best_trial_id,
        best_value=study.best_value,
        best_params=study.best_params,
        created_at=study.created_at,
        started_at=study.started_at,
        completed_at=study.completed_at
    )


@router.post("/{study_id}/start")
async def start_study(
    study_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Start a study."""
    result = await db.execute(
        select(HyperparameterStudy).where(HyperparameterStudy.id == study_id)
    )
    study = result.scalar_one_or_none()
    
    if not study:
        raise HTTPException(status_code=404, detail="Study not found")
    
    if study.status not in ["created", "paused"]:
        raise HTTPException(status_code=400, detail=f"Cannot start study in status: {study.status}")
    
    study.status = "running"
    study.started_at = datetime.utcnow()
    study.updated_at = datetime.utcnow()
    
    await db.commit()
    
    await redis_client.set_study_status(study_id, "running")
    
    return {"study_id": str(study_id), "status": "running"}


@router.post("/{study_id}/pause")
async def pause_study(
    study_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Pause a study."""
    result = await db.execute(
        select(HyperparameterStudy).where(HyperparameterStudy.id == study_id)
    )
    study = result.scalar_one_or_none()
    
    if not study:
        raise HTTPException(status_code=404, detail="Study not found")
    
    if study.status != "running":
        raise HTTPException(status_code=400, detail="Study is not running")
    
    study.status = "paused"
    study.updated_at = datetime.utcnow()
    
    await db.commit()
    
    await redis_client.set_study_status(study_id, "paused")
    
    return {"study_id": str(study_id), "status": "paused"}


@router.post("/{study_id}/complete")
async def complete_study(
    study_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Mark study as completed."""
    result = await db.execute(
        select(HyperparameterStudy).where(HyperparameterStudy.id == study_id)
    )
    study = result.scalar_one_or_none()
    
    if not study:
        raise HTTPException(status_code=404, detail="Study not found")
    
    study.status = "completed"
    study.completed_at = datetime.utcnow()
    study.updated_at = datetime.utcnow()
    
    await db.commit()
    
    await redis_client.set_study_status(
        study_id, "completed", study.best_value, study.best_params
    )
    
    return {
        "study_id": str(study_id),
        "status": "completed",
        "best_value": study.best_value,
        "best_params": study.best_params
    }


@router.delete("/{study_id}")
async def delete_study(
    study_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Delete a study."""
    result = await db.execute(
        select(HyperparameterStudy).where(HyperparameterStudy.id == study_id)
    )
    study = result.scalar_one_or_none()
    
    if not study:
        raise HTTPException(status_code=404, detail="Study not found")
    
    if study.status == "running":
        raise HTTPException(status_code=400, detail="Cannot delete running study")
    
    await db.delete(study)
    await db.commit()
    
    return {"message": f"Study {study_id} deleted"}
