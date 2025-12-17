"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Metrics Router - Run metrics logging and retrieval.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from database import get_db
from models import Run, RunMetric, Experiment
from config import settings, METRIC_AGGREGATIONS
from redis_client import redis_client

router = APIRouter(prefix="/metrics", tags=["Metrics"])


# ================================================================
# Request/Response Schemas
# ================================================================

class MetricLog(BaseModel):
    """Single metric to log."""
    key: str = Field(..., max_length=256)
    value: float
    step: Optional[int] = None
    timestamp: Optional[datetime] = None


class MetricsLogRequest(BaseModel):
    """Log multiple metrics."""
    run_id: UUID
    metrics: List[MetricLog]


class MetricsBatchLog(BaseModel):
    """Batch log metrics."""
    run_id: UUID
    key: str
    values: List[float]
    steps: Optional[List[int]] = None


class MetricResponse(BaseModel):
    """Metric response."""
    key: str
    value: float
    step: Optional[int]
    timestamp: datetime
    
    class Config:
        from_attributes = True


class MetricSummary(BaseModel):
    """Metric summary."""
    key: str
    count: int
    min: float
    max: float
    avg: float
    last: float
    last_step: Optional[int]


# ================================================================
# Endpoints
# ================================================================

@router.post("/log", status_code=201)
async def log_metrics(
    data: MetricsLogRequest,
    db: AsyncSession = Depends(get_db)
):
    """Log metrics for a run."""
    # Verify run exists
    run_result = await db.execute(
        select(Run).where(Run.id == data.run_id)
    )
    run = run_result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    logged = []
    for m in data.metrics:
        # Store in database
        metric = RunMetric(
            id=uuid4(),
            run_id=data.run_id,
            key=m.key,
            value=m.value,
            step=m.step,
            timestamp=m.timestamp or datetime.utcnow()
        )
        db.add(metric)
        
        # Store in Redis for live streaming
        await redis_client.log_metric(
            data.run_id,
            m.key,
            m.value,
            m.step,
            m.timestamp
        )
        
        logged.append(m.key)
    
    await db.commit()
    
    # Update leaderboard if objective metric
    exp_result = await db.execute(
        select(Experiment).where(Experiment.id == run.experiment_id)
    )
    experiment = exp_result.scalar_one_or_none()
    
    if experiment and experiment.objective_metric:
        for m in data.metrics:
            if m.key == experiment.objective_metric:
                await redis_client.update_leaderboard(
                    experiment.id, data.run_id, m.key, m.value
                )
    
    return {"logged": len(logged), "metrics": logged}


@router.post("/log/single", status_code=201)
async def log_single_metric(
    run_id: UUID = Query(...),
    key: str = Query(..., max_length=256),
    value: float = Query(...),
    step: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Log a single metric."""
    # Verify run exists
    run_result = await db.execute(
        select(Run).where(Run.id == run_id)
    )
    if not run_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Run not found")
    
    timestamp = datetime.utcnow()
    
    metric = RunMetric(
        id=uuid4(),
        run_id=run_id,
        key=key,
        value=value,
        step=step,
        timestamp=timestamp
    )
    db.add(metric)
    await db.commit()
    
    # Log to Redis
    await redis_client.log_metric(run_id, key, value, step, timestamp)
    
    return {
        "key": key,
        "value": value,
        "step": step,
        "timestamp": timestamp.isoformat()
    }


@router.post("/log/batch", status_code=201)
async def log_metrics_batch(
    data: MetricsBatchLog,
    db: AsyncSession = Depends(get_db)
):
    """Log batch of metric values."""
    # Verify run exists
    run_result = await db.execute(
        select(Run).where(Run.id == data.run_id)
    )
    if not run_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Run not found")
    
    steps = data.steps or list(range(len(data.values)))
    
    for i, value in enumerate(data.values):
        step = steps[i] if i < len(steps) else i
        metric = RunMetric(
            id=uuid4(),
            run_id=data.run_id,
            key=data.key,
            value=value,
            step=step,
            timestamp=datetime.utcnow()
        )
        db.add(metric)
        
        await redis_client.log_metric(data.run_id, data.key, value, step)
    
    await db.commit()
    
    return {"logged": len(data.values), "key": data.key}


@router.get("/run/{run_id}", response_model=List[MetricResponse])
async def get_run_metrics(
    run_id: UUID = Path(...),
    key: Optional[str] = Query(None),
    limit: int = Query(1000, ge=1, le=10000),
    db: AsyncSession = Depends(get_db)
):
    """Get metrics for a run."""
    query = select(RunMetric).where(RunMetric.run_id == run_id)
    
    if key:
        query = query.where(RunMetric.key == key)
    
    query = query.order_by(RunMetric.step.asc().nullsfirst(), RunMetric.timestamp)
    query = query.limit(limit)
    
    result = await db.execute(query)
    metrics = result.scalars().all()
    
    return [
        MetricResponse(
            key=m.key,
            value=m.value,
            step=m.step,
            timestamp=m.timestamp
        )
        for m in metrics
    ]


@router.get("/run/{run_id}/history/{key}")
async def get_metric_history(
    run_id: UUID = Path(...),
    key: str = Path(...),
    from_redis: bool = Query(False),
    db: AsyncSession = Depends(get_db)
):
    """Get metric history for a specific key."""
    if from_redis:
        history = await redis_client.get_metric_history(run_id, key)
        return {"key": key, "history": history}
    
    result = await db.execute(
        select(RunMetric)
        .where(and_(RunMetric.run_id == run_id, RunMetric.key == key))
        .order_by(RunMetric.step.asc().nullsfirst(), RunMetric.timestamp)
    )
    metrics = result.scalars().all()
    
    return {
        "key": key,
        "history": [
            {"value": m.value, "step": m.step, "timestamp": m.timestamp.isoformat()}
            for m in metrics
        ]
    }


@router.get("/run/{run_id}/latest")
async def get_latest_metrics(
    run_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get latest value for each metric."""
    # Try Redis first
    latest = await redis_client.get_latest_metrics(run_id)
    
    if latest:
        return {"run_id": str(run_id), "metrics": latest}
    
    # Fall back to database
    subq = (
        select(RunMetric.key, func.max(RunMetric.timestamp).label("max_ts"))
        .where(RunMetric.run_id == run_id)
        .group_by(RunMetric.key)
        .subquery()
    )
    
    result = await db.execute(
        select(RunMetric)
        .join(subq, and_(
            RunMetric.key == subq.c.key,
            RunMetric.timestamp == subq.c.max_ts
        ))
        .where(RunMetric.run_id == run_id)
    )
    metrics = result.scalars().all()
    
    return {
        "run_id": str(run_id),
        "metrics": {m.key: m.value for m in metrics}
    }


@router.get("/run/{run_id}/summary")
async def get_metrics_summary(
    run_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get summary statistics for each metric."""
    result = await db.execute(
        select(
            RunMetric.key,
            func.count(RunMetric.id),
            func.min(RunMetric.value),
            func.max(RunMetric.value),
            func.avg(RunMetric.value)
        )
        .where(RunMetric.run_id == run_id)
        .group_by(RunMetric.key)
    )
    summaries = result.all()
    
    return {
        "run_id": str(run_id),
        "summaries": [
            {
                "key": key,
                "count": count,
                "min": round(min_val, 6) if min_val else None,
                "max": round(max_val, 6) if max_val else None,
                "avg": round(avg_val, 6) if avg_val else None
            }
            for key, count, min_val, max_val, avg_val in summaries
        ]
    }


@router.get("/run/{run_id}/keys")
async def get_metric_keys(
    run_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get all metric keys for a run."""
    result = await db.execute(
        select(RunMetric.key)
        .where(RunMetric.run_id == run_id)
        .distinct()
    )
    keys = [row[0] for row in result.all()]
    
    return {"run_id": str(run_id), "keys": keys}


@router.get("/compare")
async def compare_metrics(
    run_ids: List[UUID] = Query(..., min_length=2, max_length=10),
    keys: List[str] = Query(..., min_length=1),
    aggregation: str = Query("last"),
    db: AsyncSession = Depends(get_db)
):
    """Compare metrics across runs."""
    if aggregation not in METRIC_AGGREGATIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid aggregation. Valid: {METRIC_AGGREGATIONS}"
        )
    
    comparison = {}
    
    for run_id in run_ids:
        run_metrics = {}
        
        for key in keys:
            if aggregation == "last":
                result = await db.execute(
                    select(RunMetric)
                    .where(and_(RunMetric.run_id == run_id, RunMetric.key == key))
                    .order_by(RunMetric.timestamp.desc())
                    .limit(1)
                )
                metric = result.scalar_one_or_none()
                run_metrics[key] = metric.value if metric else None
            else:
                agg_func = {
                    "min": func.min,
                    "max": func.max,
                    "mean": func.avg,
                    "first": func.min,  # Simplified
                }.get(aggregation, func.avg)
                
                result = await db.execute(
                    select(agg_func(RunMetric.value))
                    .where(and_(RunMetric.run_id == run_id, RunMetric.key == key))
                )
                value = result.scalar()
                run_metrics[key] = round(value, 6) if value else None
        
        comparison[str(run_id)] = run_metrics
    
    return {
        "runs": [str(r) for r in run_ids],
        "keys": keys,
        "aggregation": aggregation,
        "comparison": comparison
    }


@router.get("/aggregations")
async def list_aggregations():
    """List available aggregation methods."""
    return {"aggregations": METRIC_AGGREGATIONS}
