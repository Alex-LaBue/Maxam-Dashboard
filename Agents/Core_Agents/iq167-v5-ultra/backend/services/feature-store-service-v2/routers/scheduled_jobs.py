"""
IQ-167 V5.0 ULTRA - Feature Store Service Scheduled Jobs Router

Endpoints for managing scheduled feature materialization jobs.
"""

import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field
from croniter import croniter

from database import get_db
from models import ScheduledJob, FeatureGroup
from config import get_settings

router = APIRouter()
settings = get_settings()


# =============================================================================
# SCHEMAS
# =============================================================================

class ScheduledJobCreate(BaseModel):
    """Schema for creating a scheduled job."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    feature_group_id: str = Field(..., description="Feature group to materialize")
    job_type: str = Field(default="incremental")
    schedule_cron: str = Field(..., description="Cron expression for schedule")
    timezone: str = Field(default="UTC")
    config: Optional[Dict[str, Any]] = None
    owner: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class ScheduledJobUpdate(BaseModel):
    """Schema for updating a scheduled job."""
    description: Optional[str] = None
    job_type: Optional[str] = None
    schedule_cron: Optional[str] = None
    timezone: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    owner: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class ScheduledJobResponse(BaseModel):
    """Schema for scheduled job response."""
    id: str
    name: str
    description: Optional[str]
    feature_group_id: str
    feature_group_name: Optional[str]
    job_type: str
    schedule_cron: str
    timezone: str
    is_enabled: bool
    last_run_at: Optional[datetime]
    next_run_at: Optional[datetime]
    last_run_status: Optional[str]
    last_run_job_id: Optional[str]
    config: Dict[str, Any]
    owner: Optional[str]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def calculate_next_run(cron_expression: str, base_time: datetime = None) -> datetime:
    """Calculate the next run time from a cron expression."""
    base = base_time or datetime.utcnow()
    cron = croniter(cron_expression, base)
    return cron.get_next(datetime)


def validate_cron_expression(cron_expression: str) -> bool:
    """Validate a cron expression."""
    try:
        croniter(cron_expression)
        return True
    except (ValueError, KeyError):
        return False


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.post("", response_model=ScheduledJobResponse, status_code=201)
async def create_scheduled_job(
    data: ScheduledJobCreate,
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new scheduled materialization job.
    """
    # Validate cron expression
    if not validate_cron_expression(data.schedule_cron):
        raise HTTPException(status_code=400, detail="Invalid cron expression")
    
    # Validate job type
    valid_job_types = ["full", "incremental"]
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
    
    # Check for duplicate name
    result = await db.execute(
        select(ScheduledJob).where(ScheduledJob.name == data.name)
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Scheduled job with this name already exists")
    
    # Calculate next run time
    next_run = calculate_next_run(data.schedule_cron)
    
    # Create scheduled job
    job = ScheduledJob(
        name=data.name,
        description=data.description,
        feature_group_id=fg_uuid,
        job_type=data.job_type,
        schedule_cron=data.schedule_cron,
        timezone=data.timezone,
        next_run_at=next_run,
        config=data.config or {},
        owner=data.owner,
        metadata=data.metadata or {},
        is_enabled=True
    )
    
    db.add(job)
    await db.commit()
    await db.refresh(job)
    
    return ScheduledJobResponse(
        id=str(job.id),
        name=job.name,
        description=job.description,
        feature_group_id=str(job.feature_group_id),
        feature_group_name=feature_group.name,
        job_type=job.job_type,
        schedule_cron=job.schedule_cron,
        timezone=job.timezone,
        is_enabled=job.is_enabled,
        last_run_at=job.last_run_at,
        next_run_at=job.next_run_at,
        last_run_status=job.last_run_status,
        last_run_job_id=str(job.last_run_job_id) if job.last_run_job_id else None,
        config=job.config,
        owner=job.owner,
        metadata=job.metadata,
        created_at=job.created_at,
        updated_at=job.updated_at
    )


@router.get("", response_model=List[ScheduledJobResponse])
async def list_scheduled_jobs(
    feature_group_id: Optional[str] = Query(None),
    is_enabled: Optional[bool] = Query(None),
    job_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List all scheduled jobs."""
    query = select(ScheduledJob).options(selectinload(ScheduledJob.feature_group))
    
    conditions = []
    if feature_group_id:
        try:
            fg_uuid = uuid.UUID(feature_group_id)
            conditions.append(ScheduledJob.feature_group_id == fg_uuid)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid feature group ID format")
    if is_enabled is not None:
        conditions.append(ScheduledJob.is_enabled == is_enabled)
    if job_type:
        conditions.append(ScheduledJob.job_type == job_type)
    if search:
        conditions.append(
            or_(
                ScheduledJob.name.ilike(f"%{search}%"),
                ScheduledJob.description.ilike(f"%{search}%")
            )
        )
    
    if conditions:
        query = query.where(and_(*conditions))
    
    query = query.order_by(ScheduledJob.name).offset(skip).limit(limit)
    
    result = await db.execute(query)
    jobs = result.scalars().all()
    
    return [
        ScheduledJobResponse(
            id=str(j.id),
            name=j.name,
            description=j.description,
            feature_group_id=str(j.feature_group_id),
            feature_group_name=j.feature_group.name if j.feature_group else None,
            job_type=j.job_type,
            schedule_cron=j.schedule_cron,
            timezone=j.timezone,
            is_enabled=j.is_enabled,
            last_run_at=j.last_run_at,
            next_run_at=j.next_run_at,
            last_run_status=j.last_run_status,
            last_run_job_id=str(j.last_run_job_id) if j.last_run_job_id else None,
            config=j.config,
            owner=j.owner,
            metadata=j.metadata,
            created_at=j.created_at,
            updated_at=j.updated_at
        )
        for j in jobs
    ]


@router.get("/{job_id}", response_model=ScheduledJobResponse)
async def get_scheduled_job(
    job_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a scheduled job by ID."""
    try:
        j_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid job ID format")
    
    result = await db.execute(
        select(ScheduledJob)
        .options(selectinload(ScheduledJob.feature_group))
        .where(ScheduledJob.id == j_uuid)
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Scheduled job not found")
    
    return ScheduledJobResponse(
        id=str(job.id),
        name=job.name,
        description=job.description,
        feature_group_id=str(job.feature_group_id),
        feature_group_name=job.feature_group.name if job.feature_group else None,
        job_type=job.job_type,
        schedule_cron=job.schedule_cron,
        timezone=job.timezone,
        is_enabled=job.is_enabled,
        last_run_at=job.last_run_at,
        next_run_at=job.next_run_at,
        last_run_status=job.last_run_status,
        last_run_job_id=str(job.last_run_job_id) if job.last_run_job_id else None,
        config=job.config,
        owner=job.owner,
        metadata=job.metadata,
        created_at=job.created_at,
        updated_at=job.updated_at
    )


@router.put("/{job_id}", response_model=ScheduledJobResponse)
async def update_scheduled_job(
    job_id: str,
    data: ScheduledJobUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a scheduled job."""
    try:
        j_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid job ID format")
    
    result = await db.execute(
        select(ScheduledJob)
        .options(selectinload(ScheduledJob.feature_group))
        .where(ScheduledJob.id == j_uuid)
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Scheduled job not found")
    
    # Validate cron expression if provided
    if data.schedule_cron and not validate_cron_expression(data.schedule_cron):
        raise HTTPException(status_code=400, detail="Invalid cron expression")
    
    # Update fields
    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(job, field, value)
    
    # Recalculate next run if schedule changed
    if data.schedule_cron:
        job.next_run_at = calculate_next_run(data.schedule_cron)
    
    await db.commit()
    await db.refresh(job)
    
    return ScheduledJobResponse(
        id=str(job.id),
        name=job.name,
        description=job.description,
        feature_group_id=str(job.feature_group_id),
        feature_group_name=job.feature_group.name if job.feature_group else None,
        job_type=job.job_type,
        schedule_cron=job.schedule_cron,
        timezone=job.timezone,
        is_enabled=job.is_enabled,
        last_run_at=job.last_run_at,
        next_run_at=job.next_run_at,
        last_run_status=job.last_run_status,
        last_run_job_id=str(job.last_run_job_id) if job.last_run_job_id else None,
        config=job.config,
        owner=job.owner,
        metadata=job.metadata,
        created_at=job.created_at,
        updated_at=job.updated_at
    )


@router.delete("/{job_id}", status_code=204)
async def delete_scheduled_job(
    job_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a scheduled job."""
    try:
        j_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid job ID format")
    
    result = await db.execute(
        select(ScheduledJob).where(ScheduledJob.id == j_uuid)
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Scheduled job not found")
    
    await db.delete(job)
    await db.commit()


@router.post("/{job_id}/enable")
async def enable_scheduled_job(
    job_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Enable a scheduled job."""
    try:
        j_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid job ID format")
    
    result = await db.execute(
        select(ScheduledJob).where(ScheduledJob.id == j_uuid)
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Scheduled job not found")
    
    job.is_enabled = True
    job.next_run_at = calculate_next_run(job.schedule_cron)
    await db.commit()
    
    return {"message": "Scheduled job enabled", "next_run_at": job.next_run_at.isoformat()}


@router.post("/{job_id}/disable")
async def disable_scheduled_job(
    job_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Disable a scheduled job."""
    try:
        j_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid job ID format")
    
    result = await db.execute(
        select(ScheduledJob).where(ScheduledJob.id == j_uuid)
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Scheduled job not found")
    
    job.is_enabled = False
    await db.commit()
    
    return {"message": "Scheduled job disabled"}


@router.post("/{job_id}/trigger")
async def trigger_scheduled_job(
    job_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Manually trigger a scheduled job."""
    try:
        j_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid job ID format")
    
    result = await db.execute(
        select(ScheduledJob).where(ScheduledJob.id == j_uuid)
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Scheduled job not found")
    
    # In production, this would create and start a MaterializationJob
    # For now, just update last_run_at
    job.last_run_at = datetime.utcnow()
    job.last_run_status = "triggered"
    job.next_run_at = calculate_next_run(job.schedule_cron)
    
    await db.commit()
    
    return {
        "message": "Scheduled job triggered",
        "triggered_at": job.last_run_at.isoformat(),
        "next_run_at": job.next_run_at.isoformat()
    }


@router.post("/validate-cron")
async def validate_cron(expression: str):
    """Validate a cron expression and show next run times."""
    if not validate_cron_expression(expression):
        raise HTTPException(status_code=400, detail="Invalid cron expression")
    
    now = datetime.utcnow()
    cron = croniter(expression, now)
    
    next_runs = []
    for _ in range(5):
        next_runs.append(cron.get_next(datetime).isoformat())
    
    return {
        "expression": expression,
        "valid": True,
        "next_runs": next_runs
    }
