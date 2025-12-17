"""
IQ-167 V5.0 ULTRA - Workflow Orchestration Service Metrics Router

Workflow and task metrics endpoints.
"""

import uuid
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings
from models import WorkflowMetric, WorkflowRun, TaskRun, WorkflowDefinition

router = APIRouter(prefix="/metrics", tags=["Metrics"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class MetricCreate(BaseModel):
    """Create a metric."""
    workflow_definition_id: Optional[str] = None
    workflow_run_id: Optional[str] = None
    metric_name: str = Field(..., min_length=1, max_length=255)
    metric_type: str = Field(default="gauge")
    value: float
    unit: Optional[str] = None
    labels: Dict[str, str] = Field(default_factory=dict)


class MetricResponse(BaseModel):
    """Metric response."""
    id: str
    workflow_definition_id: Optional[str]
    workflow_run_id: Optional[str]
    metric_name: str
    metric_type: str
    value: float
    unit: Optional[str]
    labels: Dict[str, str]
    recorded_at: datetime

    class Config:
        from_attributes = True


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=MetricResponse, status_code=201)
async def record_metric(
    metric: MetricCreate,
    db: AsyncSession = Depends(get_db)
):
    """Record a metric."""
    db_metric = WorkflowMetric(
        id=str(uuid.uuid4()),
        workflow_definition_id=metric.workflow_definition_id,
        workflow_run_id=metric.workflow_run_id,
        metric_name=metric.metric_name,
        metric_type=metric.metric_type,
        value=metric.value,
        unit=metric.unit,
        labels=metric.labels
    )
    
    db.add(db_metric)
    await db.commit()
    await db.refresh(db_metric)
    
    return MetricResponse.model_validate(db_metric)


@router.get("", response_model=List[MetricResponse])
async def list_metrics(
    workflow_definition_id: Optional[str] = None,
    workflow_run_id: Optional[str] = None,
    metric_name: Optional[str] = None,
    metric_type: Optional[str] = None,
    hours: int = Query(24, ge=1, le=168),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db)
):
    """List metrics."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    query = select(WorkflowMetric).where(WorkflowMetric.recorded_at >= cutoff)
    
    filters = []
    
    if workflow_definition_id:
        filters.append(WorkflowMetric.workflow_definition_id == workflow_definition_id)
    
    if workflow_run_id:
        filters.append(WorkflowMetric.workflow_run_id == workflow_run_id)
    
    if metric_name:
        filters.append(WorkflowMetric.metric_name == metric_name)
    
    if metric_type:
        filters.append(WorkflowMetric.metric_type == metric_type)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(WorkflowMetric.recorded_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    metrics = result.scalars().all()
    
    return [MetricResponse.model_validate(m) for m in metrics]


@router.get("/names")
async def list_metric_names(
    db: AsyncSession = Depends(get_db)
):
    """List all metric names."""
    query = select(WorkflowMetric.metric_name).distinct()
    result = await db.execute(query)
    names = [row[0] for row in result.all()]
    
    return {"metric_names": names}


@router.get("/summary")
async def get_metrics_summary(
    workflow_definition_id: Optional[str] = None,
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
):
    """Get metrics summary with aggregations."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    base_filter = WorkflowMetric.recorded_at >= cutoff
    if workflow_definition_id:
        base_filter = and_(base_filter, WorkflowMetric.workflow_definition_id == workflow_definition_id)
    
    # Aggregate by metric name
    query = select(
        WorkflowMetric.metric_name,
        func.count(WorkflowMetric.id).label("count"),
        func.avg(WorkflowMetric.value).label("avg"),
        func.min(WorkflowMetric.value).label("min"),
        func.max(WorkflowMetric.value).label("max"),
        func.sum(WorkflowMetric.value).label("sum")
    ).where(base_filter).group_by(WorkflowMetric.metric_name)
    
    result = await db.execute(query)
    
    summary = []
    for row in result.all():
        summary.append({
            "metric_name": row[0],
            "count": row[1],
            "avg": round(row[2], 4) if row[2] else None,
            "min": row[3],
            "max": row[4],
            "sum": row[5]
        })
    
    return {
        "period_hours": hours,
        "metrics": summary
    }


@router.get("/timeseries")
async def get_metric_timeseries(
    metric_name: str,
    workflow_definition_id: Optional[str] = None,
    hours: int = Query(24, ge=1, le=168),
    interval_minutes: int = Query(60, ge=5, le=360),
    db: AsyncSession = Depends(get_db)
):
    """Get metric timeseries data."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    filters = [
        WorkflowMetric.metric_name == metric_name,
        WorkflowMetric.recorded_at >= cutoff
    ]
    
    if workflow_definition_id:
        filters.append(WorkflowMetric.workflow_definition_id == workflow_definition_id)
    
    query = select(WorkflowMetric).where(and_(*filters)).order_by(WorkflowMetric.recorded_at)
    
    result = await db.execute(query)
    metrics = result.scalars().all()
    
    # Bucket the data
    buckets = {}
    for m in metrics:
        bucket_time = m.recorded_at.replace(
            minute=(m.recorded_at.minute // interval_minutes) * interval_minutes,
            second=0,
            microsecond=0
        )
        bucket_key = bucket_time.isoformat()
        
        if bucket_key not in buckets:
            buckets[bucket_key] = []
        buckets[bucket_key].append(m.value)
    
    # Calculate aggregates per bucket
    timeseries = []
    for timestamp, values in sorted(buckets.items()):
        timeseries.append({
            "timestamp": timestamp,
            "count": len(values),
            "avg": round(sum(values) / len(values), 4),
            "min": min(values),
            "max": max(values)
        })
    
    return {
        "metric_name": metric_name,
        "period_hours": hours,
        "interval_minutes": interval_minutes,
        "data": timeseries
    }


@router.get("/workflow/{workflow_id}")
async def get_workflow_metrics(
    workflow_id: str,
    days: int = Query(7, ge=1, le=90),
    db: AsyncSession = Depends(get_db)
):
    """Get comprehensive metrics for a workflow."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    # Verify workflow exists
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.id == workflow_id)
    )
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    # Get run statistics
    run_query = select(
        func.count(WorkflowRun.id).label("total"),
        func.sum(func.cast(WorkflowRun.status == "completed", Integer)).label("completed"),
        func.sum(func.cast(WorkflowRun.status == "failed", Integer)).label("failed"),
        func.avg(WorkflowRun.duration_seconds).label("avg_duration"),
        func.min(WorkflowRun.duration_seconds).label("min_duration"),
        func.max(WorkflowRun.duration_seconds).label("max_duration")
    ).where(
        and_(
            WorkflowRun.definition_id == workflow_id,
            WorkflowRun.created_at >= cutoff
        )
    )
    
    result = await db.execute(run_query)
    run_stats = result.one()
    
    # Success rate calculation
    total = run_stats[0] or 0
    completed = run_stats[1] or 0
    failed = run_stats[2] or 0
    success_rate = round(completed / (completed + failed) * 100, 2) if (completed + failed) > 0 else 0
    
    # Runs by day
    daily_query = select(
        func.date_trunc('day', WorkflowRun.created_at).label("day"),
        func.count(WorkflowRun.id)
    ).where(
        and_(
            WorkflowRun.definition_id == workflow_id,
            WorkflowRun.created_at >= cutoff
        )
    ).group_by(func.date_trunc('day', WorkflowRun.created_at)).order_by("day")
    
    result = await db.execute(daily_query)
    daily_runs = [{"date": row[0].isoformat(), "count": row[1]} for row in result.all()]
    
    return {
        "workflow_id": workflow_id,
        "workflow_name": workflow.name,
        "period_days": days,
        "run_statistics": {
            "total_runs": total,
            "completed": completed,
            "failed": failed,
            "success_rate": success_rate,
            "avg_duration_seconds": round(run_stats[3], 2) if run_stats[3] else None,
            "min_duration_seconds": run_stats[4],
            "max_duration_seconds": run_stats[5]
        },
        "daily_runs": daily_runs
    }


@router.get("/run/{run_id}")
async def get_run_metrics(
    run_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get metrics for a specific workflow run."""
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    # Get task metrics
    task_query = select(
        TaskRun.task_type,
        func.count(TaskRun.id),
        func.avg(TaskRun.duration_seconds),
        func.sum(func.cast(TaskRun.status == "completed", Integer)),
        func.sum(func.cast(TaskRun.status == "failed", Integer))
    ).where(TaskRun.workflow_run_id == run_id).group_by(TaskRun.task_type)
    
    result = await db.execute(task_query)
    task_stats = [
        {
            "task_type": row[0],
            "count": row[1],
            "avg_duration": round(row[2], 2) if row[2] else None,
            "completed": row[3] or 0,
            "failed": row[4] or 0
        }
        for row in result.all()
    ]
    
    # Get recorded metrics
    metric_query = select(WorkflowMetric).where(
        WorkflowMetric.workflow_run_id == run_id
    )
    
    result = await db.execute(metric_query)
    custom_metrics = [
        {
            "name": m.metric_name,
            "type": m.metric_type,
            "value": m.value,
            "unit": m.unit,
            "labels": m.labels
        }
        for m in result.scalars().all()
    ]
    
    return {
        "run_id": run_id,
        "workflow_name": run.workflow_name,
        "status": run.status,
        "duration_seconds": run.duration_seconds,
        "task_statistics": task_stats,
        "custom_metrics": custom_metrics,
        "progress": {
            "total": run.total_tasks,
            "completed": run.completed_tasks,
            "failed": run.failed_tasks,
            "skipped": run.skipped_tasks
        }
    }


@router.get("/system")
async def get_system_metrics(
    db: AsyncSession = Depends(get_db)
):
    """Get system-wide metrics."""
    now = datetime.utcnow()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    this_hour = now.replace(minute=0, second=0, microsecond=0)
    
    # Active workflows
    active_query = select(func.count(WorkflowRun.id)).where(
        WorkflowRun.status.in_(["pending", "running", "paused"])
    )
    result = await db.execute(active_query)
    active_workflows = result.scalar() or 0
    
    # Runs today
    today_query = select(func.count(WorkflowRun.id)).where(
        WorkflowRun.created_at >= today
    )
    result = await db.execute(today_query)
    runs_today = result.scalar() or 0
    
    # Runs this hour
    hour_query = select(func.count(WorkflowRun.id)).where(
        WorkflowRun.created_at >= this_hour
    )
    result = await db.execute(hour_query)
    runs_this_hour = result.scalar() or 0
    
    # Success rate today
    success_query = select(
        func.sum(func.cast(WorkflowRun.status == "completed", Integer)),
        func.sum(func.cast(WorkflowRun.status == "failed", Integer))
    ).where(
        and_(
            WorkflowRun.created_at >= today,
            WorkflowRun.status.in_(["completed", "failed"])
        )
    )
    result = await db.execute(success_query)
    row = result.one()
    completed = row[0] or 0
    failed = row[1] or 0
    success_rate = round(completed / (completed + failed) * 100, 2) if (completed + failed) > 0 else 0
    
    # Total workflows
    total_workflows_query = select(func.count(WorkflowDefinition.id))
    result = await db.execute(total_workflows_query)
    total_workflows = result.scalar() or 0
    
    return {
        "timestamp": now.isoformat(),
        "active_workflows": active_workflows,
        "runs_today": runs_today,
        "runs_this_hour": runs_this_hour,
        "success_rate_today": success_rate,
        "total_workflow_definitions": total_workflows
    }


# Need to import Integer for casting
from sqlalchemy import Integer
