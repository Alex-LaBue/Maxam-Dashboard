"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Comparisons Router - Run comparison functionality.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from database import get_db
from models import Comparison, Run, RunParameter, RunMetric, Experiment
from redis_client import redis_client

router = APIRouter(prefix="/comparisons", tags=["Comparisons"])


# ================================================================
# Schemas
# ================================================================

class ComparisonCreate(BaseModel):
    """Comparison creation request."""
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    experiment_id: Optional[UUID] = None
    run_ids: List[UUID] = Field(..., min_length=2, max_length=20)
    metrics_to_compare: List[str] = Field(default_factory=list)
    params_to_compare: List[str] = Field(default_factory=list)
    created_by: Optional[str] = None


class ComparisonResponse(BaseModel):
    """Comparison response."""
    id: UUID
    name: str
    description: Optional[str]
    experiment_id: Optional[UUID]
    run_ids: List[UUID]
    metrics_to_compare: List[str]
    params_to_compare: List[str]
    created_by: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class RunComparisonData(BaseModel):
    """Data for a single run in comparison."""
    run_id: UUID
    run_name: Optional[str]
    status: str
    parameters: Dict[str, Any]
    metrics: Dict[str, float]


class ComparisonResult(BaseModel):
    """Full comparison result."""
    comparison_id: Optional[UUID]
    runs: List[RunComparisonData]
    parameter_diff: Dict[str, Dict[str, Any]]
    metric_diff: Dict[str, Dict[str, float]]
    best_by_metric: Dict[str, UUID]


# ================================================================
# Endpoints
# ================================================================

@router.post("", response_model=ComparisonResponse, status_code=201)
async def create_comparison(
    data: ComparisonCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a saved comparison."""
    # Verify runs exist
    for run_id in data.run_ids:
        result = await db.execute(select(Run).where(Run.id == run_id))
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    comparison = Comparison(
        id=uuid4(),
        name=data.name,
        description=data.description,
        experiment_id=data.experiment_id,
        run_ids=data.run_ids,
        metrics_to_compare=data.metrics_to_compare,
        params_to_compare=data.params_to_compare,
        created_by=data.created_by,
        created_at=datetime.utcnow()
    )
    
    db.add(comparison)
    await db.commit()
    await db.refresh(comparison)
    
    return ComparisonResponse(
        id=comparison.id,
        name=comparison.name,
        description=comparison.description,
        experiment_id=comparison.experiment_id,
        run_ids=comparison.run_ids or [],
        metrics_to_compare=comparison.metrics_to_compare or [],
        params_to_compare=comparison.params_to_compare or [],
        created_by=comparison.created_by,
        created_at=comparison.created_at
    )


@router.get("", response_model=List[ComparisonResponse])
async def list_comparisons(
    experiment_id: Optional[UUID] = Query(None),
    created_by: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List saved comparisons."""
    query = select(Comparison)
    
    if experiment_id:
        query = query.where(Comparison.experiment_id == experiment_id)
    if created_by:
        query = query.where(Comparison.created_by == created_by)
    
    query = query.order_by(Comparison.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    comparisons = result.scalars().all()
    
    return [
        ComparisonResponse(
            id=c.id,
            name=c.name,
            description=c.description,
            experiment_id=c.experiment_id,
            run_ids=c.run_ids or [],
            metrics_to_compare=c.metrics_to_compare or [],
            params_to_compare=c.params_to_compare or [],
            created_by=c.created_by,
            created_at=c.created_at
        )
        for c in comparisons
    ]


@router.get("/{comparison_id}", response_model=ComparisonResponse)
async def get_comparison(
    comparison_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get comparison by ID."""
    result = await db.execute(
        select(Comparison).where(Comparison.id == comparison_id)
    )
    comparison = result.scalar_one_or_none()
    
    if not comparison:
        raise HTTPException(status_code=404, detail="Comparison not found")
    
    return ComparisonResponse(
        id=comparison.id,
        name=comparison.name,
        description=comparison.description,
        experiment_id=comparison.experiment_id,
        run_ids=comparison.run_ids or [],
        metrics_to_compare=comparison.metrics_to_compare or [],
        params_to_compare=comparison.params_to_compare or [],
        created_by=comparison.created_by,
        created_at=comparison.created_at
    )


@router.get("/{comparison_id}/results", response_model=ComparisonResult)
async def get_comparison_results(
    comparison_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get full comparison results."""
    result = await db.execute(
        select(Comparison).where(Comparison.id == comparison_id)
    )
    comparison = result.scalar_one_or_none()
    
    if not comparison:
        raise HTTPException(status_code=404, detail="Comparison not found")
    
    return await _compute_comparison(
        db, comparison.run_ids, comparison.id,
        comparison.metrics_to_compare, comparison.params_to_compare
    )


@router.delete("/{comparison_id}")
async def delete_comparison(
    comparison_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Delete a comparison."""
    result = await db.execute(
        select(Comparison).where(Comparison.id == comparison_id)
    )
    comparison = result.scalar_one_or_none()
    
    if not comparison:
        raise HTTPException(status_code=404, detail="Comparison not found")
    
    await db.delete(comparison)
    await db.commit()
    
    return {"message": f"Comparison {comparison_id} deleted"}


@router.post("/compare", response_model=ComparisonResult)
async def compare_runs(
    run_ids: List[UUID] = Query(..., min_length=2, max_length=20),
    metrics: List[str] = Query(default=[]),
    params: List[str] = Query(default=[]),
    db: AsyncSession = Depends(get_db)
):
    """Compare runs without saving."""
    return await _compute_comparison(db, run_ids, None, metrics, params)


@router.get("/experiment/{experiment_id}/best")
async def compare_best_runs(
    experiment_id: UUID = Path(...),
    metric: Optional[str] = Query(None),
    limit: int = Query(5, ge=2, le=20),
    db: AsyncSession = Depends(get_db)
):
    """Compare best runs in an experiment."""
    # Get experiment
    exp_result = await db.execute(
        select(Experiment).where(Experiment.id == experiment_id)
    )
    experiment = exp_result.scalar_one_or_none()
    
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")
    
    metric_name = metric or experiment.objective_metric or "loss"
    ascending = experiment.objective_direction == "minimize"
    
    # Get leaderboard
    leaderboard = await redis_client.get_leaderboard(
        experiment_id, metric_name, ascending, limit
    )
    
    if len(leaderboard) < 2:
        raise HTTPException(status_code=400, detail="Not enough runs to compare")
    
    run_ids = [UUID(entry["run_id"]) for entry in leaderboard]
    
    return await _compute_comparison(db, run_ids, None, [metric_name], [])


# ================================================================
# Helper Functions
# ================================================================

async def _compute_comparison(
    db: AsyncSession,
    run_ids: List[UUID],
    comparison_id: Optional[UUID],
    metrics_filter: List[str],
    params_filter: List[str]
) -> ComparisonResult:
    """Compute comparison data."""
    runs_data = []
    all_params = {}
    all_metrics = {}
    
    for run_id in run_ids:
        # Get run
        run_result = await db.execute(select(Run).where(Run.id == run_id))
        run = run_result.scalar_one_or_none()
        
        if not run:
            continue
        
        # Get parameters
        params_result = await db.execute(
            select(RunParameter).where(RunParameter.run_id == run_id)
        )
        params = {p.key: p.value for p in params_result.scalars().all()}
        
        # Filter params if specified
        if params_filter:
            params = {k: v for k, v in params.items() if k in params_filter}
        
        # Get latest metrics
        metrics = await redis_client.get_latest_metrics(run_id)
        
        # Filter metrics if specified
        if metrics_filter:
            metrics = {k: v for k, v in metrics.items() if k in metrics_filter}
        
        runs_data.append(RunComparisonData(
            run_id=run_id,
            run_name=run.run_name,
            status=run.status,
            parameters=params,
            metrics=metrics
        ))
        
        # Collect all params and metrics
        for k, v in params.items():
            if k not in all_params:
                all_params[k] = {}
            all_params[k][str(run_id)] = v
        
        for k, v in metrics.items():
            if k not in all_metrics:
                all_metrics[k] = {}
            all_metrics[k][str(run_id)] = v
    
    # Compute param differences
    param_diff = {}
    for param_name, values in all_params.items():
        unique_values = set(str(v) for v in values.values())
        if len(unique_values) > 1:
            param_diff[param_name] = values
    
    # Compute metric differences
    metric_diff = {}
    for metric_name, values in all_metrics.items():
        if len(values) > 1:
            metric_diff[metric_name] = values
    
    # Find best by each metric
    best_by_metric = {}
    for metric_name, values in all_metrics.items():
        if values:
            # Assume lower is better for loss, higher for others
            if "loss" in metric_name.lower() or "error" in metric_name.lower():
                best_run = min(values.items(), key=lambda x: x[1])
            else:
                best_run = max(values.items(), key=lambda x: x[1])
            best_by_metric[metric_name] = UUID(best_run[0])
    
    return ComparisonResult(
        comparison_id=comparison_id,
        runs=runs_data,
        parameter_diff=param_diff,
        metric_diff=metric_diff,
        best_by_metric=best_by_metric
    )
