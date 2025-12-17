"""
IQ-167 V5.0 ULTRA - Feature Store Service Materialization Router

Endpoints for managing feature materialization from offline to online store.
"""

import uuid
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field

from database import get_db
from redis_client import get_redis, FeatureStoreRedisClient
from models import MaterializationJob, FeatureGroup
from config import get_settings, MATERIALIZATION_STATUSES

router = APIRouter()
settings = get_settings()


# =============================================================================
# SCHEMAS
# =============================================================================

class MaterializationJobCreate(BaseModel):
    """Schema for creating a materialization job."""
    feature_group_id: str = Field(..., description="Feature group to materialize")
    job_type: str = Field(default="full", description="Type of materialization")
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    config: Optional[Dict[str, Any]] = None
    triggered_by: Optional[str] = None


class MaterializationJobResponse(BaseModel):
    """Schema for materialization job response."""
    id: str
    feature_group_id: str
    feature_group_name: Optional[str]
    job_type: str
    start_time: Optional[datetime]
    end_time: Optional[datetime]
    status: str
    progress: float
    scheduled_at: Optional[datetime]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_seconds: Optional[float]
    rows_processed: int
    rows_written: int
    entities_updated: int
    error_message: Optional[str]
    retry_count: int
    max_retries: int
    config: Dict[str, Any]
    triggered_by: Optional[str]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


# =============================================================================
# BACKGROUND TASKS
# =============================================================================

async def run_materialization_job(job_id: str, db: AsyncSession, redis: FeatureStoreRedisClient):
    """
    Background task to run materialization job.
    
    This is a simplified version - in production, this would:
    1. Query the offline store (database/data warehouse)
    2. Transform the data
    3. Write to the online store (Redis)
    """
    try:
        # Get job
        result = await db.execute(
            select(MaterializationJob)
            .options(selectinload(MaterializationJob.feature_group))
            .where(MaterializationJob.id == uuid.UUID(job_id))
        )
        job = result.scalar_one_or_none()
        
        if not job:
            return
        
        # Update status to running
        job.status = "running"
        job.started_at = datetime.utcnow()
        await db.commit()
        
        # Update Redis status
        await redis.set_materialization_status(job_id, "running", progress=0.0)
        
        # Simulate materialization process
        # In production, this would query the feature group's source query
        # and write results to the online store
        
        import asyncio
        
        # Simulate processing
        total_rows = 1000  # Would come from actual data
        batch_size = 100
        
        for i in range(0, total_rows, batch_size):
            # Simulate batch processing
            await asyncio.sleep(0.1)  # Simulate work
            
            progress = min((i + batch_size) / total_rows, 1.0)
            job.progress = progress
            job.rows_processed = min(i + batch_size, total_rows)
            
            await redis.set_materialization_status(job_id, "running", progress=progress)
        
        # Complete job
        job.status = "completed"
        job.completed_at = datetime.utcnow()
        job.duration_seconds = (job.completed_at - job.started_at).total_seconds()
        job.progress = 1.0
        job.rows_written = total_rows
        job.entities_updated = total_rows // 10  # Simulated
        
        # Update feature group
        if job.feature_group:
            job.feature_group.last_materialized_at = datetime.utcnow()
            job.feature_group.materialization_count += 1
        
        await db.commit()
        await redis.set_materialization_status(job_id, "completed", progress=1.0)
        
    except Exception as e:
        # Handle failure
        job.status = "failed"
        job.error_message = str(e)
        job.completed_at = datetime.utcnow()
        if job.started_at:
            job.duration_seconds = (job.completed_at - job.started_at).total_seconds()
        
        await db.commit()
        await redis.set_materialization_status(job_id, "failed", error=str(e))


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.post("/jobs", response_model=MaterializationJobResponse, status_code=201)
async def create_materialization_job(
    data: MaterializationJobCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    redis: FeatureStoreRedisClient = Depends(get_redis)
):
    """
    Create a new materialization job.
    
    This starts the process of materializing features from offline to online store.
    """
    # Validate job type
    valid_job_types = ["full", "incremental", "backfill"]
    if data.job_type not in valid_job_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid job type. Must be one of: {valid_job_types}"
        )
    
    # Validate feature group
    try:
        fg_uuid = uuid.UUID(data.feature_group_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature group ID format")
    
    result = await db.execute(
        select(FeatureGroup).where(FeatureGroup.id == fg_uuid)
    )
    feature_group = result.scalar_one_or_none()
    
    if not feature_group:
        raise HTTPException(status_code=404, detail="Feature group not found")
    
    # Check for running jobs on this feature group
    result = await db.execute(
        select(MaterializationJob).where(
            and_(
                MaterializationJob.feature_group_id == fg_uuid,
                MaterializationJob.status == "running"
            )
        )
    )
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=400,
            detail="A materialization job is already running for this feature group"
        )
    
    # Check limits
    result = await db.execute(
        select(func.count(MaterializationJob.id)).where(
            MaterializationJob.status.in_(["pending", "running"])
        )
    )
    active_count = result.scalar()
    if active_count >= settings.MAX_MATERIALIZATION_JOBS:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum concurrent materialization jobs ({settings.MAX_MATERIALIZATION_JOBS}) reached"
        )
    
    # Create job
    job = MaterializationJob(
        feature_group_id=fg_uuid,
        job_type=data.job_type,
        start_time=data.start_time,
        end_time=data.end_time,
        status="pending",
        scheduled_at=datetime.utcnow(),
        config=data.config or {},
        triggered_by=data.triggered_by or "api",
        max_retries=settings.COMPUTATION_MAX_RETRIES
    )
    
    db.add(job)
    await db.commit()
    await db.refresh(job)
    
    # Start background task
    background_tasks.add_task(run_materialization_job, str(job.id), db, redis)
    
    return MaterializationJobResponse(
        id=str(job.id),
        feature_group_id=str(job.feature_group_id),
        feature_group_name=feature_group.name,
        job_type=job.job_type,
        start_time=job.start_time,
        end_time=job.end_time,
        status=job.status,
        progress=job.progress,
        scheduled_at=job.scheduled_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
        duration_seconds=job.duration_seconds,
        rows_processed=job.rows_processed,
        rows_written=job.rows_written,
        entities_updated=job.entities_updated,
        error_message=job.error_message,
        retry_count=job.retry_count,
        max_retries=job.max_retries,
        config=job.config,
        triggered_by=job.triggered_by,
        metadata=job.metadata,
        created_at=job.created_at,
        updated_at=job.updated_at
    )


@router.get("/jobs", response_model=List[MaterializationJobResponse])
async def list_materialization_jobs(
    feature_group_id: Optional[str] = Query(None, description="Filter by feature group"),
    status: Optional[str] = Query(None, description="Filter by status"),
    job_type: Optional[str] = Query(None, description="Filter by job type"),
    triggered_by: Optional[str] = Query(None, description="Filter by trigger source"),
    hours: Optional[int] = Query(None, description="Filter jobs from last N hours"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List all materialization jobs with optional filters."""
    query = select(MaterializationJob).options(selectinload(MaterializationJob.feature_group))
    
    conditions = []
    if feature_group_id:
        try:
            fg_uuid = uuid.UUID(feature_group_id)
            conditions.append(MaterializationJob.feature_group_id == fg_uuid)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid feature group ID format")
    if status:
        if status not in MATERIALIZATION_STATUSES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid status. Must be one of: {MATERIALIZATION_STATUSES}"
            )
        conditions.append(MaterializationJob.status == status)
    if job_type:
        conditions.append(MaterializationJob.job_type == job_type)
    if triggered_by:
        conditions.append(MaterializationJob.triggered_by == triggered_by)
    if hours:
        cutoff = datetime.utcnow() - timedelta(hours=hours)
        conditions.append(MaterializationJob.created_at >= cutoff)
    
    if conditions:
        query = query.where(and_(*conditions))
    
    query = query.order_by(MaterializationJob.created_at.desc()).offset(skip).limit(limit)
    
    result = await db.execute(query)
    jobs = result.scalars().all()
    
    return [
        MaterializationJobResponse(
            id=str(j.id),
            feature_group_id=str(j.feature_group_id),
            feature_group_name=j.feature_group.name if j.feature_group else None,
            job_type=j.job_type,
            start_time=j.start_time,
            end_time=j.end_time,
            status=j.status,
            progress=j.progress,
            scheduled_at=j.scheduled_at,
            started_at=j.started_at,
            completed_at=j.completed_at,
            duration_seconds=j.duration_seconds,
            rows_processed=j.rows_processed,
            rows_written=j.rows_written,
            entities_updated=j.entities_updated,
            error_message=j.error_message,
            retry_count=j.retry_count,
            max_retries=j.max_retries,
            config=j.config,
            triggered_by=j.triggered_by,
            metadata=j.metadata,
            created_at=j.created_at,
            updated_at=j.updated_at
        )
        for j in jobs
    ]


@router.get("/jobs/statuses")
async def list_job_statuses():
    """List all valid job statuses."""
    return MATERIALIZATION_STATUSES


@router.get("/jobs/{job_id}", response_model=MaterializationJobResponse)
async def get_materialization_job(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    redis: FeatureStoreRedisClient = Depends(get_redis)
):
    """Get a materialization job by ID."""
    try:
        j_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid job ID format")
    
    # Check Redis for live status first
    redis_status = await redis.get_materialization_status(job_id)
    
    result = await db.execute(
        select(MaterializationJob)
        .options(selectinload(MaterializationJob.feature_group))
        .where(MaterializationJob.id == j_uuid)
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    # Use Redis status if available and more recent
    if redis_status and job.status == "running":
        job.progress = float(redis_status.get("progress", job.progress))
    
    return MaterializationJobResponse(
        id=str(job.id),
        feature_group_id=str(job.feature_group_id),
        feature_group_name=job.feature_group.name if job.feature_group else None,
        job_type=job.job_type,
        start_time=job.start_time,
        end_time=job.end_time,
        status=job.status,
        progress=job.progress,
        scheduled_at=job.scheduled_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
        duration_seconds=job.duration_seconds,
        rows_processed=job.rows_processed,
        rows_written=job.rows_written,
        entities_updated=job.entities_updated,
        error_message=job.error_message,
        retry_count=job.retry_count,
        max_retries=job.max_retries,
        config=job.config,
        triggered_by=job.triggered_by,
        metadata=job.metadata,
        created_at=job.created_at,
        updated_at=job.updated_at
    )


@router.post("/jobs/{job_id}/cancel")
async def cancel_materialization_job(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    redis: FeatureStoreRedisClient = Depends(get_redis)
):
    """Cancel a running materialization job."""
    try:
        j_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid job ID format")
    
    result = await db.execute(
        select(MaterializationJob).where(MaterializationJob.id == j_uuid)
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    if job.status not in ["pending", "running"]:
        raise HTTPException(status_code=400, detail=f"Cannot cancel job with status: {job.status}")
    
    job.status = "cancelled"
    job.completed_at = datetime.utcnow()
    if job.started_at:
        job.duration_seconds = (job.completed_at - job.started_at).total_seconds()
    
    await db.commit()
    await redis.set_materialization_status(job_id, "cancelled")
    
    return {"message": "Job cancelled", "status": "cancelled"}


@router.post("/jobs/{job_id}/retry")
async def retry_materialization_job(
    job_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    redis: FeatureStoreRedisClient = Depends(get_redis)
):
    """Retry a failed materialization job."""
    try:
        j_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid job ID format")
    
    result = await db.execute(
        select(MaterializationJob).where(MaterializationJob.id == j_uuid)
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    if job.status not in ["failed", "cancelled"]:
        raise HTTPException(status_code=400, detail=f"Cannot retry job with status: {job.status}")
    
    if job.retry_count >= job.max_retries:
        raise HTTPException(status_code=400, detail="Maximum retries exceeded")
    
    # Reset job for retry
    job.status = "pending"
    job.retry_count += 1
    job.error_message = None
    job.error_traceback = None
    job.progress = 0.0
    job.started_at = None
    job.completed_at = None
    job.duration_seconds = None
    job.rows_processed = 0
    job.rows_written = 0
    job.entities_updated = 0
    
    await db.commit()
    
    # Start background task
    background_tasks.add_task(run_materialization_job, str(job.id), db, redis)
    
    return {"message": "Job retry started", "retry_count": job.retry_count}


@router.get("/stats")
async def get_materialization_stats(
    db: AsyncSession = Depends(get_db)
):
    """Get materialization statistics."""
    # Count by status
    status_counts = {}
    for status in MATERIALIZATION_STATUSES:
        result = await db.execute(
            select(func.count(MaterializationJob.id)).where(MaterializationJob.status == status)
        )
        status_counts[status] = result.scalar()
    
    # Recent job stats (last 24 hours)
    cutoff = datetime.utcnow() - timedelta(hours=24)
    result = await db.execute(
        select(func.count(MaterializationJob.id)).where(
            and_(
                MaterializationJob.status == "completed",
                MaterializationJob.completed_at >= cutoff
            )
        )
    )
    completed_24h = result.scalar()
    
    result = await db.execute(
        select(func.count(MaterializationJob.id)).where(
            and_(
                MaterializationJob.status == "failed",
                MaterializationJob.completed_at >= cutoff
            )
        )
    )
    failed_24h = result.scalar()
    
    return {
        "by_status": status_counts,
        "last_24h": {
            "completed": completed_24h,
            "failed": failed_24h
        },
        "configuration": {
            "materialization_interval_minutes": settings.MATERIALIZATION_INTERVAL_MINUTES,
            "max_concurrent": settings.MATERIALIZATION_MAX_CONCURRENT,
            "max_retries": settings.COMPUTATION_MAX_RETRIES
        },
        "timestamp": datetime.utcnow().isoformat()
    }
