"""
IQ-167 V5.0 ULTRA - Feature Store Service
Materialization Router - Feature materialization job management.
"""

from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, and_, func

from database import get_db
from models import MaterializationJob, FeatureView, FeatureSet
from redis_client import redis_manager

router = APIRouter()


# ============================================================
# Schemas
# ============================================================

class MaterializationJobCreate(BaseModel):
    """Schema for creating a materialization job."""
    feature_view_id: UUID
    target_store: str = Field(..., description="online, offline, or both")
    start_time: datetime
    end_time: datetime
    config: Optional[Dict[str, Any]] = {}


class MaterializationScheduleCreate(BaseModel):
    """Schema for creating a materialization schedule."""
    feature_view_id: UUID
    target_store: str = "both"
    schedule_type: str = Field(..., description="interval, cron, or trigger")
    interval_seconds: Optional[int] = None
    cron_expression: Optional[str] = None
    lookback_seconds: Optional[int] = 3600
    is_active: bool = True


class MaterializationJobResponse(BaseModel):
    """Materialization job response."""
    id: UUID
    feature_view_id: UUID
    feature_view_name: Optional[str]
    target_store: str
    start_time: datetime
    end_time: datetime
    status: str
    progress_percentage: float
    rows_processed: int
    rows_written: int
    bytes_written: int
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_seconds: Optional[float]
    error_message: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


# ============================================================
# Job Management Endpoints
# ============================================================

@router.post("/jobs", response_model=MaterializationJobResponse, status_code=201)
async def create_materialization_job(
    data: MaterializationJobCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Create and submit a materialization job."""
    # Validate target store
    if data.target_store not in ["online", "offline", "both"]:
        raise HTTPException(status_code=400, detail="target_store must be 'online', 'offline', or 'both'")
    
    # Validate feature view exists
    fv_result = await db.execute(select(FeatureView).where(FeatureView.id == data.feature_view_id))
    feature_view = fv_result.scalar_one_or_none()
    
    if not feature_view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    # Create job
    job = MaterializationJob(
        id=uuid4(),
        feature_view_id=data.feature_view_id,
        target_store=data.target_store,
        start_time=data.start_time,
        end_time=data.end_time,
        status="pending",
        progress_percentage=0.0,
        rows_processed=0,
        rows_written=0,
        bytes_written=0,
        config=data.config or {},
        created_at=datetime.utcnow()
    )
    
    db.add(job)
    await db.commit()
    await db.refresh(job)
    
    # Queue background task
    background_tasks.add_task(run_materialization_job, str(job.id))
    
    return _job_to_response(job, feature_view.name)


@router.get("/jobs", response_model=List[MaterializationJobResponse])
async def list_materialization_jobs(
    feature_view_id: Optional[UUID] = None,
    status: Optional[str] = None,
    target_store: Optional[str] = None,
    created_after: Optional[datetime] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List materialization jobs with filtering."""
    query = select(MaterializationJob)
    
    if feature_view_id:
        query = query.where(MaterializationJob.feature_view_id == feature_view_id)
    if status:
        query = query.where(MaterializationJob.status == status)
    if target_store:
        query = query.where(MaterializationJob.target_store == target_store)
    if created_after:
        query = query.where(MaterializationJob.created_at >= created_after)
    
    query = query.order_by(MaterializationJob.created_at.desc()).offset(skip).limit(limit)
    
    result = await db.execute(query)
    jobs = result.scalars().all()
    
    # Get feature view names
    responses = []
    for job in jobs:
        fv_result = await db.execute(select(FeatureView).where(FeatureView.id == job.feature_view_id))
        fv = fv_result.scalar_one_or_none()
        responses.append(_job_to_response(job, fv.name if fv else None))
    
    return responses


@router.get("/jobs/{job_id}", response_model=MaterializationJobResponse)
async def get_materialization_job(
    job_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get materialization job by ID."""
    result = await db.execute(select(MaterializationJob).where(MaterializationJob.id == job_id))
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Materialization job not found")
    
    fv_result = await db.execute(select(FeatureView).where(FeatureView.id == job.feature_view_id))
    fv = fv_result.scalar_one_or_none()
    
    return _job_to_response(job, fv.name if fv else None)


@router.post("/jobs/{job_id}/cancel")
async def cancel_materialization_job(
    job_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Cancel a running materialization job."""
    result = await db.execute(select(MaterializationJob).where(MaterializationJob.id == job_id))
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Materialization job not found")
    
    if job.status not in ["pending", "running"]:
        raise HTTPException(status_code=400, detail=f"Cannot cancel job with status: {job.status}")
    
    job.status = "cancelled"
    job.completed_at = datetime.utcnow()
    if job.started_at:
        job.duration_seconds = (datetime.utcnow() - job.started_at).total_seconds()
    
    await db.commit()
    
    return {"message": "Job cancelled", "job_id": str(job_id)}


@router.post("/jobs/{job_id}/retry")
async def retry_materialization_job(
    job_id: UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Retry a failed materialization job."""
    result = await db.execute(select(MaterializationJob).where(MaterializationJob.id == job_id))
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Materialization job not found")
    
    if job.status not in ["failed", "cancelled"]:
        raise HTTPException(status_code=400, detail=f"Cannot retry job with status: {job.status}")
    
    # Create new job
    new_job = MaterializationJob(
        id=uuid4(),
        feature_view_id=job.feature_view_id,
        target_store=job.target_store,
        start_time=job.start_time,
        end_time=job.end_time,
        status="pending",
        progress_percentage=0.0,
        rows_processed=0,
        rows_written=0,
        bytes_written=0,
        config=job.config,
        created_at=datetime.utcnow()
    )
    
    db.add(new_job)
    await db.commit()
    
    background_tasks.add_task(run_materialization_job, str(new_job.id))
    
    return {"message": "Retry job created", "new_job_id": str(new_job.id), "original_job_id": str(job_id)}


@router.delete("/jobs/{job_id}", status_code=204)
async def delete_materialization_job(
    job_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Delete a materialization job record."""
    result = await db.execute(select(MaterializationJob).where(MaterializationJob.id == job_id))
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Materialization job not found")
    
    if job.status == "running":
        raise HTTPException(status_code=400, detail="Cannot delete a running job")
    
    await db.execute(delete(MaterializationJob).where(MaterializationJob.id == job_id))
    await db.commit()


# ============================================================
# Quick Materialization
# ============================================================

@router.post("/materialize/{feature_view_name}")
async def materialize_feature_view(
    feature_view_name: str,
    target_store: str = "both",
    lookback_hours: int = Query(24, ge=1, le=720),
    background_tasks: BackgroundTasks = None,
    db: AsyncSession = Depends(get_db)
):
    """Quick materialize a feature view for recent data."""
    # Get feature view
    result = await db.execute(select(FeatureView).where(FeatureView.name == feature_view_name))
    feature_view = result.scalar_one_or_none()
    
    if not feature_view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    end_time = datetime.utcnow()
    start_time = end_time - timedelta(hours=lookback_hours)
    
    # Create job
    job = MaterializationJob(
        id=uuid4(),
        feature_view_id=feature_view.id,
        target_store=target_store,
        start_time=start_time,
        end_time=end_time,
        status="pending",
        progress_percentage=0.0,
        rows_processed=0,
        rows_written=0,
        bytes_written=0,
        config={"quick_materialize": True},
        created_at=datetime.utcnow()
    )
    
    db.add(job)
    await db.commit()
    
    if background_tasks:
        background_tasks.add_task(run_materialization_job, str(job.id))
    
    return {
        "job_id": str(job.id),
        "feature_view": feature_view_name,
        "target_store": target_store,
        "time_range": {
            "start": start_time.isoformat(),
            "end": end_time.isoformat()
        },
        "status": "submitted"
    }


@router.post("/materialize-incremental/{feature_view_name}")
async def materialize_incremental(
    feature_view_name: str,
    target_store: str = "both",
    background_tasks: BackgroundTasks = None,
    db: AsyncSession = Depends(get_db)
):
    """Incrementally materialize since last materialization."""
    result = await db.execute(select(FeatureView).where(FeatureView.name == feature_view_name))
    feature_view = result.scalar_one_or_none()
    
    if not feature_view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    # Determine start time
    start_time = feature_view.last_materialized_at or (datetime.utcnow() - timedelta(hours=24))
    end_time = datetime.utcnow()
    
    # Create job
    job = MaterializationJob(
        id=uuid4(),
        feature_view_id=feature_view.id,
        target_store=target_store,
        start_time=start_time,
        end_time=end_time,
        status="pending",
        progress_percentage=0.0,
        rows_processed=0,
        rows_written=0,
        bytes_written=0,
        config={"incremental": True},
        created_at=datetime.utcnow()
    )
    
    db.add(job)
    await db.commit()
    
    if background_tasks:
        background_tasks.add_task(run_materialization_job, str(job.id))
    
    return {
        "job_id": str(job.id),
        "feature_view": feature_view_name,
        "incremental_from": start_time.isoformat(),
        "status": "submitted"
    }


# ============================================================
# Scheduling
# ============================================================

@router.post("/schedules")
async def create_schedule(
    data: MaterializationScheduleCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a materialization schedule."""
    # Validate feature view
    fv_result = await db.execute(select(FeatureView).where(FeatureView.id == data.feature_view_id))
    feature_view = fv_result.scalar_one_or_none()
    
    if not feature_view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    # In production, this would create a scheduler entry
    schedule_id = str(uuid4())
    
    return {
        "schedule_id": schedule_id,
        "feature_view_id": str(data.feature_view_id),
        "feature_view_name": feature_view.name,
        "schedule_type": data.schedule_type,
        "interval_seconds": data.interval_seconds,
        "cron_expression": data.cron_expression,
        "is_active": data.is_active,
        "created_at": datetime.utcnow().isoformat()
    }


@router.get("/schedules")
async def list_schedules(
    feature_view_id: Optional[UUID] = None,
    is_active: Optional[bool] = None
):
    """List materialization schedules."""
    # In production, this would query the scheduler
    return {
        "schedules": [],
        "total": 0,
        "filters": {
            "feature_view_id": str(feature_view_id) if feature_view_id else None,
            "is_active": is_active
        }
    }


@router.delete("/schedules/{schedule_id}")
async def delete_schedule(schedule_id: str):
    """Delete a materialization schedule."""
    return {"message": "Schedule deleted", "schedule_id": schedule_id}


@router.post("/schedules/{schedule_id}/pause")
async def pause_schedule(schedule_id: str):
    """Pause a materialization schedule."""
    return {"message": "Schedule paused", "schedule_id": schedule_id}


@router.post("/schedules/{schedule_id}/resume")
async def resume_schedule(schedule_id: str):
    """Resume a paused schedule."""
    return {"message": "Schedule resumed", "schedule_id": schedule_id}


# ============================================================
# Statistics
# ============================================================

@router.get("/stats")
async def get_materialization_stats(
    db: AsyncSession = Depends(get_db)
):
    """Get overall materialization statistics."""
    # Count by status
    status_counts = {}
    for status in ["pending", "running", "completed", "failed", "cancelled"]:
        count_result = await db.execute(
            select(func.count(MaterializationJob.id)).where(MaterializationJob.status == status)
        )
        status_counts[status] = count_result.scalar() or 0
    
    # Recent jobs
    recent_result = await db.execute(
        select(MaterializationJob)
        .where(MaterializationJob.created_at >= datetime.utcnow() - timedelta(hours=24))
    )
    recent_jobs = recent_result.scalars().all()
    
    total_rows = sum(j.rows_written for j in recent_jobs)
    total_bytes = sum(j.bytes_written for j in recent_jobs)
    
    return {
        "status_counts": status_counts,
        "last_24h": {
            "job_count": len(recent_jobs),
            "rows_written": total_rows,
            "bytes_written": total_bytes,
            "success_rate": len([j for j in recent_jobs if j.status == "completed"]) / max(len(recent_jobs), 1)
        }
    }


@router.get("/stats/{feature_view_id}")
async def get_feature_view_materialization_stats(
    feature_view_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get materialization statistics for a specific feature view."""
    # Get recent jobs for this feature view
    result = await db.execute(
        select(MaterializationJob)
        .where(and_(
            MaterializationJob.feature_view_id == feature_view_id,
            MaterializationJob.created_at >= datetime.utcnow() - timedelta(days=7)
        ))
        .order_by(MaterializationJob.created_at.desc())
    )
    jobs = result.scalars().all()
    
    completed_jobs = [j for j in jobs if j.status == "completed"]
    
    return {
        "feature_view_id": str(feature_view_id),
        "last_7_days": {
            "total_jobs": len(jobs),
            "completed_jobs": len(completed_jobs),
            "failed_jobs": len([j for j in jobs if j.status == "failed"]),
            "total_rows_written": sum(j.rows_written for j in completed_jobs),
            "avg_duration_seconds": sum(j.duration_seconds or 0 for j in completed_jobs) / max(len(completed_jobs), 1)
        },
        "last_materialization": jobs[0].completed_at.isoformat() if jobs and jobs[0].completed_at else None
    }


# ============================================================
# Background Job Runner
# ============================================================

async def run_materialization_job(job_id: str):
    """Background task to run materialization job."""
    # This would be the actual materialization logic
    # In production, this would:
    # 1. Read from data source
    # 2. Apply transformations
    # 3. Write to online/offline store
    pass


# ============================================================
# Helper Functions
# ============================================================

def _job_to_response(job: MaterializationJob, feature_view_name: Optional[str] = None) -> MaterializationJobResponse:
    """Convert MaterializationJob model to response."""
    return MaterializationJobResponse(
        id=job.id,
        feature_view_id=job.feature_view_id,
        feature_view_name=feature_view_name,
        target_store=job.target_store,
        start_time=job.start_time,
        end_time=job.end_time,
        status=job.status,
        progress_percentage=job.progress_percentage,
        rows_processed=job.rows_processed,
        rows_written=job.rows_written,
        bytes_written=job.bytes_written,
        started_at=job.started_at,
        completed_at=job.completed_at,
        duration_seconds=job.duration_seconds,
        error_message=job.error_message,
        created_at=job.created_at
    )
