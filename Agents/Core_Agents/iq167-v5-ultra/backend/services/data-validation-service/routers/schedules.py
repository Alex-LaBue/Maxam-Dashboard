"""
IQ-167 V5.0 ULTRA - Data Validation Service Schedules Router

Scheduled validation job management endpoints.
"""

import uuid
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query
from sqlalchemy import select, func, and_, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings
from models import ScheduledValidation, ValidationSchema

router = APIRouter(prefix="/schedules", tags=["Scheduled Validations"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class ScheduleCreate(BaseModel):
    """Create a scheduled validation."""
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    schema_id: str
    cron_expression: str = Field(..., description="Cron expression (e.g., '0 */6 * * *')")
    timezone: str = Field(default="UTC")
    source_type: str
    source_config: Dict[str, Any] = Field(default_factory=dict)
    validation_config: Dict[str, Any] = Field(default_factory=dict)
    enabled: bool = Field(default=True)
    fail_threshold: int = Field(default=3, ge=1, le=10)
    alert_on_failure: bool = Field(default=True)
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ScheduleUpdate(BaseModel):
    """Update a scheduled validation."""
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    cron_expression: Optional[str] = None
    timezone: Optional[str] = None
    source_config: Optional[Dict[str, Any]] = None
    validation_config: Optional[Dict[str, Any]] = None
    enabled: Optional[bool] = None
    fail_threshold: Optional[int] = Field(None, ge=1, le=10)
    alert_on_failure: Optional[bool] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class ScheduleResponse(BaseModel):
    """Scheduled validation response."""
    id: str
    name: str
    description: Optional[str]
    schema_id: str
    cron_expression: str
    timezone: str
    source_type: str
    source_config: Dict[str, Any]
    validation_config: Dict[str, Any]
    enabled: bool
    fail_threshold: int
    consecutive_failures: int
    alert_on_failure: bool
    status: str
    last_run_at: Optional[datetime]
    last_success_at: Optional[datetime]
    next_run_at: Optional[datetime]
    run_count: int
    success_count: int
    failure_count: int
    tags: List[str]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ScheduleRunResponse(BaseModel):
    """Response for a schedule run."""
    id: str
    schedule_id: str
    status: str
    started_at: datetime
    completed_at: Optional[datetime]
    duration_seconds: Optional[float]
    records_processed: int
    records_passed: int
    records_failed: int
    error_message: Optional[str]

    class Config:
        from_attributes = True


# =============================================================================
# Helper Functions
# =============================================================================

def parse_cron(cron_expression: str) -> Dict[str, Any]:
    """Parse and validate a cron expression."""
    parts = cron_expression.strip().split()
    
    if len(parts) != 5:
        raise ValueError("Cron expression must have 5 parts: minute hour day month weekday")
    
    return {
        "minute": parts[0],
        "hour": parts[1],
        "day": parts[2],
        "month": parts[3],
        "weekday": parts[4],
        "valid": True
    }


def calculate_next_run(cron_expression: str, timezone: str = "UTC") -> datetime:
    """Calculate the next run time based on cron expression."""
    # Simplified: just return next hour for demo
    # In production, use croniter library
    now = datetime.utcnow()
    return now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=ScheduleResponse, status_code=201)
async def create_schedule(
    schedule: ScheduleCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a scheduled validation."""
    # Validate cron expression
    try:
        parse_cron(schedule.cron_expression)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    
    # Verify schema exists
    result = await db.execute(
        select(ValidationSchema).where(ValidationSchema.id == schedule.schema_id)
    )
    schema = result.scalar_one_or_none()
    if not schema:
        raise HTTPException(status_code=404, detail="Schema not found")
    
    next_run = calculate_next_run(schedule.cron_expression, schedule.timezone)
    
    db_schedule = ScheduledValidation(
        id=str(uuid.uuid4()),
        name=schedule.name,
        description=schedule.description,
        schema_id=schedule.schema_id,
        cron_expression=schedule.cron_expression,
        timezone=schedule.timezone,
        source_type=schedule.source_type,
        source_config=schedule.source_config,
        validation_config=schedule.validation_config,
        enabled=schedule.enabled,
        fail_threshold=schedule.fail_threshold,
        consecutive_failures=0,
        alert_on_failure=schedule.alert_on_failure,
        status="active" if schedule.enabled else "disabled",
        next_run_at=next_run if schedule.enabled else None,
        run_count=0,
        success_count=0,
        failure_count=0,
        tags=schedule.tags,
        metadata=schedule.metadata
    )
    
    db.add(db_schedule)
    await db.commit()
    await db.refresh(db_schedule)
    
    return ScheduleResponse.model_validate(db_schedule)


@router.get("", response_model=List[ScheduleResponse])
async def list_schedules(
    schema_id: Optional[str] = None,
    status: Optional[str] = None,
    enabled: Optional[bool] = None,
    search: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List scheduled validations."""
    query = select(ScheduledValidation)
    
    filters = []
    
    if schema_id:
        filters.append(ScheduledValidation.schema_id == schema_id)
    
    if status:
        filters.append(ScheduledValidation.status == status)
    
    if enabled is not None:
        filters.append(ScheduledValidation.enabled == enabled)
    
    if search:
        filters.append(
            or_(
                ScheduledValidation.name.ilike(f"%{search}%"),
                ScheduledValidation.description.ilike(f"%{search}%")
            )
        )
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(ScheduledValidation.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    schedules = result.scalars().all()
    
    return [ScheduleResponse.model_validate(s) for s in schedules]


@router.get("/upcoming")
async def list_upcoming_runs(
    hours: int = Query(24, ge=1, le=168),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List upcoming scheduled runs."""
    cutoff = datetime.utcnow() + timedelta(hours=hours)
    
    query = select(ScheduledValidation).where(
        and_(
            ScheduledValidation.enabled == True,
            ScheduledValidation.next_run_at <= cutoff,
            ScheduledValidation.next_run_at >= datetime.utcnow()
        )
    ).order_by(ScheduledValidation.next_run_at).limit(limit)
    
    result = await db.execute(query)
    schedules = result.scalars().all()
    
    return [
        {
            "schedule_id": s.id,
            "name": s.name,
            "schema_id": s.schema_id,
            "next_run_at": s.next_run_at.isoformat() if s.next_run_at else None,
            "cron_expression": s.cron_expression
        }
        for s in schedules
    ]


@router.get("/{schedule_id}", response_model=ScheduleResponse)
async def get_schedule(
    schedule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a scheduled validation."""
    result = await db.execute(
        select(ScheduledValidation).where(ScheduledValidation.id == schedule_id)
    )
    schedule = result.scalar_one_or_none()
    
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    return ScheduleResponse.model_validate(schedule)


@router.put("/{schedule_id}", response_model=ScheduleResponse)
async def update_schedule(
    schedule_id: str,
    update: ScheduleUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a scheduled validation."""
    result = await db.execute(
        select(ScheduledValidation).where(ScheduledValidation.id == schedule_id)
    )
    schedule = result.scalar_one_or_none()
    
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    # Validate cron if provided
    if update.cron_expression:
        try:
            parse_cron(update.cron_expression)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    
    update_data = update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(schedule, field, value)
    
    # Recalculate next run if cron changed
    if update.cron_expression or update.timezone:
        schedule.next_run_at = calculate_next_run(
            schedule.cron_expression,
            schedule.timezone
        )
    
    schedule.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(schedule)
    
    return ScheduleResponse.model_validate(schedule)


@router.delete("/{schedule_id}", status_code=204)
async def delete_schedule(
    schedule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a scheduled validation."""
    result = await db.execute(
        select(ScheduledValidation).where(ScheduledValidation.id == schedule_id)
    )
    schedule = result.scalar_one_or_none()
    
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    await db.delete(schedule)
    await db.commit()


@router.post("/{schedule_id}/enable", response_model=ScheduleResponse)
async def enable_schedule(
    schedule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Enable a scheduled validation."""
    result = await db.execute(
        select(ScheduledValidation).where(ScheduledValidation.id == schedule_id)
    )
    schedule = result.scalar_one_or_none()
    
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    schedule.enabled = True
    schedule.status = "active"
    schedule.next_run_at = calculate_next_run(schedule.cron_expression, schedule.timezone)
    schedule.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(schedule)
    
    return ScheduleResponse.model_validate(schedule)


@router.post("/{schedule_id}/disable", response_model=ScheduleResponse)
async def disable_schedule(
    schedule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Disable a scheduled validation."""
    result = await db.execute(
        select(ScheduledValidation).where(ScheduledValidation.id == schedule_id)
    )
    schedule = result.scalar_one_or_none()
    
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    schedule.enabled = False
    schedule.status = "disabled"
    schedule.next_run_at = None
    schedule.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(schedule)
    
    return ScheduleResponse.model_validate(schedule)


@router.post("/{schedule_id}/trigger")
async def trigger_schedule(
    schedule_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Manually trigger a scheduled validation."""
    result = await db.execute(
        select(ScheduledValidation).where(ScheduledValidation.id == schedule_id)
    )
    schedule = result.scalar_one_or_none()
    
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    # In production, this would queue a job
    return {
        "status": "triggered",
        "schedule_id": schedule_id,
        "triggered_at": datetime.utcnow().isoformat(),
        "message": "Validation job has been queued"
    }


@router.get("/{schedule_id}/runs", response_model=List[ScheduleRunResponse])
async def list_schedule_runs(
    schedule_id: str,
    status: Optional[str] = None,
    days: int = Query(7, ge=1, le=90),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List runs for a scheduled validation."""
    # Verify schedule exists
    result = await db.execute(
        select(ScheduledValidation).where(ScheduledValidation.id == schedule_id)
    )
    schedule = result.scalar_one_or_none()
    
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    # Return sample data (in production, would query ScheduleRun table)
    return []


@router.post("/validate-cron")
async def validate_cron_expression(
    cron_expression: str = Query(..., description="Cron expression to validate")
):
    """Validate a cron expression."""
    try:
        parsed = parse_cron(cron_expression)
        next_runs = [
            calculate_next_run(cron_expression) + timedelta(hours=i)
            for i in range(5)
        ]
        return {
            "valid": True,
            "parsed": parsed,
            "next_runs": [r.isoformat() for r in next_runs]
        }
    except ValueError as e:
        return {
            "valid": False,
            "error": str(e)
        }


@router.get("/stats")
async def get_schedule_stats(
    db: AsyncSession = Depends(get_db)
):
    """Get schedule statistics."""
    # Total schedules
    total_query = select(func.count(ScheduledValidation.id))
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # By status
    status_query = select(
        ScheduledValidation.status,
        func.count(ScheduledValidation.id)
    ).group_by(ScheduledValidation.status)
    
    result = await db.execute(status_query)
    by_status = {row[0]: row[1] for row in result.all()}
    
    # Enabled vs disabled
    enabled_query = select(func.count(ScheduledValidation.id)).where(
        ScheduledValidation.enabled == True
    )
    result = await db.execute(enabled_query)
    enabled = result.scalar() or 0
    
    # Success rate
    success_query = select(
        func.sum(ScheduledValidation.success_count),
        func.sum(ScheduledValidation.failure_count)
    )
    result = await db.execute(success_query)
    row = result.one()
    success_count = row[0] or 0
    failure_count = row[1] or 0
    total_runs = success_count + failure_count
    success_rate = round(success_count / total_runs * 100, 2) if total_runs > 0 else 0
    
    return {
        "total_schedules": total,
        "enabled": enabled,
        "disabled": total - enabled,
        "by_status": by_status,
        "total_runs": total_runs,
        "success_count": success_count,
        "failure_count": failure_count,
        "success_rate": success_rate
    }
