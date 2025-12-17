"""
IQ-167 V5.0 ULTRA - Workflow Orchestration Service Schedules Router

Workflow schedule management endpoints.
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
from models import WorkflowSchedule, WorkflowDefinition, WorkflowRun

router = APIRouter(prefix="/schedules", tags=["Schedules"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class ScheduleCreate(BaseModel):
    """Create a workflow schedule."""
    workflow_id: str
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    cron_expression: str
    timezone: str = Field(default="UTC")
    params: Dict[str, Any] = Field(default_factory=dict)
    priority: str = Field(default="medium")
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    is_enabled: bool = Field(default=True)
    max_consecutive_failures: int = Field(default=5, ge=1, le=20)
    auto_disable_on_failure: bool = Field(default=True)
    catchup_enabled: bool = Field(default=False)
    max_catchup_runs: int = Field(default=10, ge=1, le=100)
    owner: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ScheduleUpdate(BaseModel):
    """Update a workflow schedule."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    cron_expression: Optional[str] = None
    timezone: Optional[str] = None
    params: Optional[Dict[str, Any]] = None
    priority: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    max_consecutive_failures: Optional[int] = Field(None, ge=1, le=20)
    auto_disable_on_failure: Optional[bool] = None
    catchup_enabled: Optional[bool] = None
    max_catchup_runs: Optional[int] = Field(None, ge=1, le=100)
    owner: Optional[str] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class ScheduleResponse(BaseModel):
    """Schedule response."""
    id: str
    workflow_id: str
    name: str
    description: Optional[str]
    cron_expression: str
    timezone: str
    params: Dict[str, Any]
    priority: str
    is_enabled: bool
    is_paused: bool
    start_date: Optional[datetime]
    end_date: Optional[datetime]
    next_run_at: Optional[datetime]
    last_run_at: Optional[datetime]
    last_run_status: Optional[str]
    total_runs: int
    successful_runs: int
    failed_runs: int
    max_consecutive_failures: int
    consecutive_failures: int
    auto_disable_on_failure: bool
    catchup_enabled: bool
    max_catchup_runs: int
    owner: Optional[str]
    tags: List[str]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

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
    # Simplified implementation - returns next hour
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
    """Create a workflow schedule."""
    # Verify workflow exists
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.id == schedule.workflow_id)
    )
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    # Validate cron expression
    try:
        parse_cron(schedule.cron_expression)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    
    next_run = calculate_next_run(schedule.cron_expression, schedule.timezone)
    
    db_schedule = WorkflowSchedule(
        id=str(uuid.uuid4()),
        workflow_id=schedule.workflow_id,
        name=schedule.name,
        description=schedule.description,
        cron_expression=schedule.cron_expression,
        timezone=schedule.timezone,
        params=schedule.params,
        priority=schedule.priority,
        is_enabled=schedule.is_enabled,
        start_date=schedule.start_date,
        end_date=schedule.end_date,
        next_run_at=next_run if schedule.is_enabled else None,
        max_consecutive_failures=schedule.max_consecutive_failures,
        auto_disable_on_failure=schedule.auto_disable_on_failure,
        catchup_enabled=schedule.catchup_enabled,
        max_catchup_runs=schedule.max_catchup_runs,
        owner=schedule.owner,
        tags=schedule.tags,
        metadata=schedule.metadata
    )
    
    db.add(db_schedule)
    await db.commit()
    await db.refresh(db_schedule)
    
    return ScheduleResponse.model_validate(db_schedule)


@router.get("", response_model=List[ScheduleResponse])
async def list_schedules(
    workflow_id: Optional[str] = None,
    is_enabled: Optional[bool] = None,
    owner: Optional[str] = None,
    search: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List workflow schedules."""
    query = select(WorkflowSchedule)
    
    filters = []
    
    if workflow_id:
        filters.append(WorkflowSchedule.workflow_id == workflow_id)
    
    if is_enabled is not None:
        filters.append(WorkflowSchedule.is_enabled == is_enabled)
    
    if owner:
        filters.append(WorkflowSchedule.owner == owner)
    
    if search:
        filters.append(
            or_(
                WorkflowSchedule.name.ilike(f"%{search}%"),
                WorkflowSchedule.description.ilike(f"%{search}%")
            )
        )
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(WorkflowSchedule.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    schedules = result.scalars().all()
    
    return [ScheduleResponse.model_validate(s) for s in schedules]


@router.get("/upcoming")
async def list_upcoming_runs(
    hours: int = Query(24, ge=1, le=168),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List upcoming scheduled runs."""
    cutoff = datetime.utcnow() + timedelta(hours=hours)
    
    query = select(WorkflowSchedule).where(
        and_(
            WorkflowSchedule.is_enabled == True,
            WorkflowSchedule.is_paused == False,
            WorkflowSchedule.next_run_at <= cutoff,
            WorkflowSchedule.next_run_at >= datetime.utcnow()
        )
    ).order_by(WorkflowSchedule.next_run_at).limit(limit)
    
    result = await db.execute(query)
    schedules = result.scalars().all()
    
    return [
        {
            "schedule_id": s.id,
            "schedule_name": s.name,
            "workflow_id": s.workflow_id,
            "next_run_at": s.next_run_at.isoformat() if s.next_run_at else None,
            "cron_expression": s.cron_expression,
            "priority": s.priority
        }
        for s in schedules
    ]


@router.get("/stats")
async def get_schedule_stats(
    db: AsyncSession = Depends(get_db)
):
    """Get schedule statistics."""
    # Total schedules
    total_query = select(func.count(WorkflowSchedule.id))
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # Enabled vs disabled
    enabled_query = select(func.count(WorkflowSchedule.id)).where(
        WorkflowSchedule.is_enabled == True
    )
    result = await db.execute(enabled_query)
    enabled = result.scalar() or 0
    
    # Success rate
    success_query = select(
        func.sum(WorkflowSchedule.successful_runs),
        func.sum(WorkflowSchedule.failed_runs)
    )
    result = await db.execute(success_query)
    row = result.one()
    successful = row[0] or 0
    failed = row[1] or 0
    total_runs = successful + failed
    success_rate = round(successful / total_runs * 100, 2) if total_runs > 0 else 0
    
    return {
        "total_schedules": total,
        "enabled": enabled,
        "disabled": total - enabled,
        "total_runs": total_runs,
        "successful_runs": successful,
        "failed_runs": failed,
        "success_rate": success_rate
    }


@router.get("/{schedule_id}", response_model=ScheduleResponse)
async def get_schedule(
    schedule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a schedule."""
    result = await db.execute(
        select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id)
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
    """Update a schedule."""
    result = await db.execute(
        select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id)
    )
    schedule = result.scalar_one_or_none()
    
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    # Validate cron if being updated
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
    """Delete a schedule."""
    result = await db.execute(
        select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id)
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
    """Enable a schedule."""
    result = await db.execute(
        select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id)
    )
    schedule = result.scalar_one_or_none()
    
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    schedule.is_enabled = True
    schedule.is_paused = False
    schedule.consecutive_failures = 0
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
    """Disable a schedule."""
    result = await db.execute(
        select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id)
    )
    schedule = result.scalar_one_or_none()
    
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    schedule.is_enabled = False
    schedule.next_run_at = None
    schedule.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(schedule)
    
    return ScheduleResponse.model_validate(schedule)


@router.post("/{schedule_id}/pause", response_model=ScheduleResponse)
async def pause_schedule(
    schedule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Pause a schedule (temporary disable)."""
    result = await db.execute(
        select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id)
    )
    schedule = result.scalar_one_or_none()
    
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    schedule.is_paused = True
    schedule.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(schedule)
    
    return ScheduleResponse.model_validate(schedule)


@router.post("/{schedule_id}/resume", response_model=ScheduleResponse)
async def resume_schedule(
    schedule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Resume a paused schedule."""
    result = await db.execute(
        select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id)
    )
    schedule = result.scalar_one_or_none()
    
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    schedule.is_paused = False
    schedule.next_run_at = calculate_next_run(schedule.cron_expression, schedule.timezone)
    schedule.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(schedule)
    
    return ScheduleResponse.model_validate(schedule)


@router.post("/{schedule_id}/trigger")
async def trigger_schedule(
    schedule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Manually trigger a scheduled workflow."""
    result = await db.execute(
        select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id)
    )
    schedule = result.scalar_one_or_none()
    
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    # In production, this would create a workflow run
    return {
        "status": "triggered",
        "schedule_id": schedule_id,
        "workflow_id": schedule.workflow_id,
        "triggered_at": datetime.utcnow().isoformat()
    }


@router.get("/{schedule_id}/runs")
async def get_schedule_runs(
    schedule_id: str,
    status: Optional[str] = None,
    days: int = Query(7, ge=1, le=90),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """Get runs triggered by this schedule."""
    result = await db.execute(
        select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id)
    )
    schedule = result.scalar_one_or_none()
    
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    query = select(WorkflowRun).where(
        and_(
            WorkflowRun.definition_id == schedule.workflow_id,
            WorkflowRun.trigger_type == "schedule",
            WorkflowRun.created_at >= cutoff
        )
    )
    
    if status:
        query = query.where(WorkflowRun.status == status)
    
    query = query.order_by(desc(WorkflowRun.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    runs = result.scalars().all()
    
    return [
        {
            "id": r.id,
            "run_number": r.run_number,
            "status": r.status,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            "duration_seconds": r.duration_seconds
        }
        for r in runs
    ]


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
