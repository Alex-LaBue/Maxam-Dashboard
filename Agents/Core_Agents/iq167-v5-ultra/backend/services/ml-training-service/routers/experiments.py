"""
IQ-167 V5.0 ULTRA - ML Training Service Experiments Router
API endpoints for experiment tracking and management.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db_session
from models import ExperimentStatus, RunStatus
from services.experiment_service import get_experiment_service

router = APIRouter()


# ============================================================
# Request/Response Models
# ============================================================

class ExperimentCreate(BaseModel):
    """Request to create an experiment."""
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    objective: str = Field("minimize", pattern="^(minimize|maximize)$")
    primary_metric: str = Field("val_loss", min_length=1, max_length=100)
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ExperimentUpdate(BaseModel):
    """Request to update an experiment."""
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    status: Optional[ExperimentStatus] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class ExperimentResponse(BaseModel):
    """Experiment response."""
    id: UUID
    name: str
    description: Optional[str]
    status: str
    objective: Optional[str]
    primary_metric: Optional[str]
    tags: List[str]
    metadata: Dict[str, Any]
    owner_id: Optional[UUID]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class RunCreate(BaseModel):
    """Request to create a run."""
    run_name: Optional[str] = Field(None, max_length=200)
    hyperparameters: Dict[str, Any] = Field(default_factory=dict)
    config: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)
    source_type: Optional[str] = None
    source_name: Optional[str] = None
    source_version: Optional[str] = None
    parent_run_id: Optional[UUID] = None


class RunResponse(BaseModel):
    """Experiment run response."""
    id: UUID
    experiment_id: UUID
    run_name: Optional[str]
    run_number: Optional[int]
    status: str
    hyperparameters: Dict[str, Any]
    config: Dict[str, Any]
    metrics: Dict[str, Any]
    artifacts: Dict[str, Any]
    tags: List[str]
    error_message: Optional[str]
    created_at: datetime
    started_at: Optional[datetime]
    ended_at: Optional[datetime]
    
    class Config:
        from_attributes = True


class MetricsLog(BaseModel):
    """Metrics to log."""
    metrics: Dict[str, float]
    step: Optional[int] = None


class ArtifactLog(BaseModel):
    """Artifact to log."""
    artifact_name: str
    artifact_path: str
    artifact_type: str = "file"


class ExperimentListResponse(BaseModel):
    """Paginated experiment list."""
    experiments: List[ExperimentResponse]
    total: int
    limit: int
    offset: int


class RunListResponse(BaseModel):
    """Paginated run list."""
    runs: List[RunResponse]
    total: int
    limit: int
    offset: int


# ============================================================
# Experiment Endpoints
# ============================================================

@router.post("", response_model=ExperimentResponse)
async def create_experiment(
    request: ExperimentCreate,
    db: AsyncSession = Depends(get_db_session)
):
    """Create a new experiment."""
    service = get_experiment_service(db)
    
    try:
        experiment = await service.create_experiment(
            name=request.name,
            description=request.description,
            objective=request.objective,
            primary_metric=request.primary_metric,
            tags=request.tags,
            metadata=request.metadata
        )
        
        return ExperimentResponse(
            id=experiment.id,
            name=experiment.name,
            description=experiment.description,
            status=experiment.status.value,
            objective=experiment.objective,
            primary_metric=experiment.primary_metric,
            tags=experiment.tags or [],
            metadata=experiment.metadata or {},
            owner_id=experiment.owner_id,
            created_at=experiment.created_at,
            updated_at=experiment.updated_at
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("", response_model=ExperimentListResponse)
async def list_experiments(
    status: Optional[ExperimentStatus] = None,
    tags: Optional[str] = Query(None, description="Comma-separated tags"),
    search: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session)
):
    """List experiments with filters."""
    service = get_experiment_service(db)
    
    tag_list = tags.split(",") if tags else None
    
    experiments, total = await service.list_experiments(
        status=status,
        tags=tag_list,
        search=search,
        limit=limit,
        offset=offset
    )
    
    return ExperimentListResponse(
        experiments=[
            ExperimentResponse(
                id=exp.id,
                name=exp.name,
                description=exp.description,
                status=exp.status.value,
                objective=exp.objective,
                primary_metric=exp.primary_metric,
                tags=exp.tags or [],
                metadata=exp.metadata or {},
                owner_id=exp.owner_id,
                created_at=exp.created_at,
                updated_at=exp.updated_at
            )
            for exp in experiments
        ],
        total=total,
        limit=limit,
        offset=offset
    )


@router.get("/{experiment_id}", response_model=ExperimentResponse)
async def get_experiment(
    experiment_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get experiment by ID."""
    service = get_experiment_service(db)
    experiment = await service.get_experiment(experiment_id)
    
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")
    
    return ExperimentResponse(
        id=experiment.id,
        name=experiment.name,
        description=experiment.description,
        status=experiment.status.value,
        objective=experiment.objective,
        primary_metric=experiment.primary_metric,
        tags=experiment.tags or [],
        metadata=experiment.metadata or {},
        owner_id=experiment.owner_id,
        created_at=experiment.created_at,
        updated_at=experiment.updated_at
    )


@router.patch("/{experiment_id}", response_model=ExperimentResponse)
async def update_experiment(
    experiment_id: UUID,
    request: ExperimentUpdate,
    db: AsyncSession = Depends(get_db_session)
):
    """Update an experiment."""
    service = get_experiment_service(db)
    
    try:
        experiment = await service.update_experiment(
            experiment_id=experiment_id,
            name=request.name,
            description=request.description,
            status=request.status,
            tags=request.tags,
            metadata=request.metadata
        )
        
        return ExperimentResponse(
            id=experiment.id,
            name=experiment.name,
            description=experiment.description,
            status=experiment.status.value,
            objective=experiment.objective,
            primary_metric=experiment.primary_metric,
            tags=experiment.tags or [],
            metadata=experiment.metadata or {},
            owner_id=experiment.owner_id,
            created_at=experiment.created_at,
            updated_at=experiment.updated_at
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{experiment_id}")
async def delete_experiment(
    experiment_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Delete an experiment."""
    service = get_experiment_service(db)
    
    try:
        await service.delete_experiment(experiment_id)
        return {"status": "deleted"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{experiment_id}/stats")
async def get_experiment_stats(
    experiment_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get experiment statistics."""
    service = get_experiment_service(db)
    stats = await service.get_experiment_stats(experiment_id)
    return stats


@router.get("/{experiment_id}/best-run", response_model=RunResponse)
async def get_best_run(
    experiment_id: UUID,
    metric: Optional[str] = None,
    db: AsyncSession = Depends(get_db_session)
):
    """Get best run for experiment."""
    service = get_experiment_service(db)
    run = await service.get_best_run(experiment_id, metric)
    
    if not run:
        raise HTTPException(status_code=404, detail="No completed runs found")
    
    return RunResponse(
        id=run.id,
        experiment_id=run.experiment_id,
        run_name=run.run_name,
        run_number=run.run_number,
        status=run.status.value,
        hyperparameters=run.hyperparameters or {},
        config=run.config or {},
        metrics=run.metrics or {},
        artifacts=run.artifacts or {},
        tags=run.tags or [],
        error_message=run.error_message,
        created_at=run.created_at,
        started_at=run.started_at,
        ended_at=run.ended_at
    )


# ============================================================
# Run Endpoints
# ============================================================

@router.post("/{experiment_id}/runs", response_model=RunResponse)
async def create_run(
    experiment_id: UUID,
    request: RunCreate,
    db: AsyncSession = Depends(get_db_session)
):
    """Create a new run in an experiment."""
    service = get_experiment_service(db)
    
    try:
        run = await service.create_run(
            experiment_id=experiment_id,
            run_name=request.run_name,
            hyperparameters=request.hyperparameters,
            config=request.config,
            tags=request.tags,
            source_type=request.source_type,
            source_name=request.source_name,
            source_version=request.source_version,
            parent_run_id=request.parent_run_id
        )
        
        return RunResponse(
            id=run.id,
            experiment_id=run.experiment_id,
            run_name=run.run_name,
            run_number=run.run_number,
            status=run.status.value,
            hyperparameters=run.hyperparameters or {},
            config=run.config or {},
            metrics=run.metrics or {},
            artifacts=run.artifacts or {},
            tags=run.tags or [],
            error_message=run.error_message,
            created_at=run.created_at,
            started_at=run.started_at,
            ended_at=run.ended_at
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{experiment_id}/runs", response_model=RunListResponse)
async def list_runs(
    experiment_id: UUID,
    status: Optional[RunStatus] = None,
    tags: Optional[str] = Query(None, description="Comma-separated tags"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session)
):
    """List runs for an experiment."""
    service = get_experiment_service(db)
    
    tag_list = tags.split(",") if tags else None
    
    runs, total = await service.list_runs(
        experiment_id=experiment_id,
        status=status,
        tags=tag_list,
        limit=limit,
        offset=offset
    )
    
    return RunListResponse(
        runs=[
            RunResponse(
                id=run.id,
                experiment_id=run.experiment_id,
                run_name=run.run_name,
                run_number=run.run_number,
                status=run.status.value,
                hyperparameters=run.hyperparameters or {},
                config=run.config or {},
                metrics=run.metrics or {},
                artifacts=run.artifacts or {},
                tags=run.tags or [],
                error_message=run.error_message,
                created_at=run.created_at,
                started_at=run.started_at,
                ended_at=run.ended_at
            )
            for run in runs
        ],
        total=total,
        limit=limit,
        offset=offset
    )


@router.get("/runs/{run_id}", response_model=RunResponse)
async def get_run(
    run_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get run by ID."""
    service = get_experiment_service(db)
    run = await service.get_run(run_id)
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    return RunResponse(
        id=run.id,
        experiment_id=run.experiment_id,
        run_name=run.run_name,
        run_number=run.run_number,
        status=run.status.value,
        hyperparameters=run.hyperparameters or {},
        config=run.config or {},
        metrics=run.metrics or {},
        artifacts=run.artifacts or {},
        tags=run.tags or [],
        error_message=run.error_message,
        created_at=run.created_at,
        started_at=run.started_at,
        ended_at=run.ended_at
    )


@router.post("/runs/{run_id}/metrics")
async def log_metrics(
    run_id: UUID,
    request: MetricsLog,
    db: AsyncSession = Depends(get_db_session)
):
    """Log metrics for a run."""
    service = get_experiment_service(db)
    
    try:
        await service.log_metrics(
            run_id=run_id,
            metrics=request.metrics,
            step=request.step
        )
        return {"status": "logged"}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/runs/{run_id}/metrics")
async def get_run_metrics(
    run_id: UUID,
    metrics: Optional[str] = Query(None, description="Comma-separated metric names"),
    db: AsyncSession = Depends(get_db_session)
):
    """Get metrics for a run."""
    service = get_experiment_service(db)
    
    metric_list = metrics.split(",") if metrics else None
    result = await service.get_run_metrics(run_id, metric_list)
    
    if result is None:
        raise HTTPException(status_code=404, detail="Run not found")
    
    return result


@router.get("/runs/{run_id}/metrics/{metric_name}/history")
async def get_metric_history(
    run_id: UUID,
    metric_name: str,
    db: AsyncSession = Depends(get_db_session)
):
    """Get metric history for a run."""
    service = get_experiment_service(db)
    history = await service.get_metric_history(run_id, metric_name)
    return {"metric_name": metric_name, "history": history}


@router.post("/runs/{run_id}/artifacts")
async def log_artifact(
    run_id: UUID,
    request: ArtifactLog,
    db: AsyncSession = Depends(get_db_session)
):
    """Log an artifact for a run."""
    service = get_experiment_service(db)
    
    try:
        await service.log_artifact(
            run_id=run_id,
            artifact_name=request.artifact_name,
            artifact_path=request.artifact_path,
            artifact_type=request.artifact_type
        )
        return {"status": "logged"}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/compare")
async def compare_runs(
    run_ids: List[UUID],
    metrics: Optional[List[str]] = None,
    db: AsyncSession = Depends(get_db_session)
):
    """Compare multiple runs."""
    service = get_experiment_service(db)
    comparison = await service.compare_runs(run_ids, metrics)
    return comparison
