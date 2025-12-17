"""
IQ-167 V5.0 ULTRA - Workflow Orchestration Service Events Router

Workflow event management and streaming endpoints.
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
from models import WorkflowEvent, WorkflowRun, TaskRun

router = APIRouter(prefix="/events", tags=["Events"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class EventCreate(BaseModel):
    """Create an event."""
    workflow_run_id: str
    task_run_id: Optional[str] = None
    event_type: str
    event_name: str
    severity: str = Field(default="info")
    message: Optional[str] = None
    data: Dict[str, Any] = Field(default_factory=dict)
    source: Optional[str] = None
    source_type: Optional[str] = None


class EventResponse(BaseModel):
    """Event response."""
    id: str
    workflow_run_id: str
    task_run_id: Optional[str]
    event_type: str
    event_name: str
    severity: str
    message: Optional[str]
    data: Dict[str, Any]
    source: Optional[str]
    source_type: Optional[str]
    occurred_at: datetime

    class Config:
        from_attributes = True


# =============================================================================
# Event Types
# =============================================================================

EVENT_TYPES = {
    "workflow.started": {"severity": "info", "description": "Workflow execution started"},
    "workflow.completed": {"severity": "info", "description": "Workflow completed successfully"},
    "workflow.failed": {"severity": "error", "description": "Workflow execution failed"},
    "workflow.cancelled": {"severity": "warning", "description": "Workflow was cancelled"},
    "workflow.paused": {"severity": "info", "description": "Workflow was paused"},
    "workflow.resumed": {"severity": "info", "description": "Workflow was resumed"},
    "task.started": {"severity": "info", "description": "Task execution started"},
    "task.completed": {"severity": "info", "description": "Task completed successfully"},
    "task.failed": {"severity": "error", "description": "Task execution failed"},
    "task.retrying": {"severity": "warning", "description": "Task is being retried"},
    "task.skipped": {"severity": "info", "description": "Task was skipped"},
    "task.timeout": {"severity": "error", "description": "Task timed out"},
    "state.checkpoint": {"severity": "debug", "description": "State checkpoint saved"},
    "state.restored": {"severity": "info", "description": "State restored from checkpoint"},
    "error.exception": {"severity": "error", "description": "Exception occurred"},
    "error.validation": {"severity": "warning", "description": "Validation error"},
    "metric.recorded": {"severity": "debug", "description": "Metric was recorded"},
    "artifact.created": {"severity": "info", "description": "Artifact was created"},
}

SEVERITY_LEVELS = ["debug", "info", "warning", "error", "critical"]


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=EventResponse, status_code=201)
async def create_event(
    event: EventCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a workflow event."""
    # Verify workflow run exists
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == event.workflow_run_id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Workflow run not found")
    
    # Verify task run if provided
    if event.task_run_id:
        result = await db.execute(
            select(TaskRun).where(TaskRun.id == event.task_run_id)
        )
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Task run not found")
    
    # Validate severity
    if event.severity not in SEVERITY_LEVELS:
        raise HTTPException(status_code=400, detail=f"Invalid severity: {event.severity}")
    
    db_event = WorkflowEvent(
        id=str(uuid.uuid4()),
        workflow_run_id=event.workflow_run_id,
        task_run_id=event.task_run_id,
        event_type=event.event_type,
        event_name=event.event_name,
        severity=event.severity,
        message=event.message,
        data=event.data,
        source=event.source,
        source_type=event.source_type
    )
    
    db.add(db_event)
    await db.commit()
    await db.refresh(db_event)
    
    return EventResponse.model_validate(db_event)


@router.get("", response_model=List[EventResponse])
async def list_events(
    workflow_run_id: Optional[str] = None,
    task_run_id: Optional[str] = None,
    event_type: Optional[str] = None,
    severity: Optional[str] = None,
    hours: int = Query(24, ge=1, le=168),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db)
):
    """List workflow events."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    query = select(WorkflowEvent).where(WorkflowEvent.occurred_at >= cutoff)
    
    filters = []
    
    if workflow_run_id:
        filters.append(WorkflowEvent.workflow_run_id == workflow_run_id)
    
    if task_run_id:
        filters.append(WorkflowEvent.task_run_id == task_run_id)
    
    if event_type:
        filters.append(WorkflowEvent.event_type == event_type)
    
    if severity:
        filters.append(WorkflowEvent.severity == severity)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(WorkflowEvent.occurred_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    events = result.scalars().all()
    
    return [EventResponse.model_validate(e) for e in events]


@router.get("/types")
async def list_event_types():
    """List available event types."""
    return EVENT_TYPES


@router.get("/severities")
async def list_severities():
    """List severity levels."""
    return SEVERITY_LEVELS


@router.get("/stats")
async def get_event_stats(
    workflow_run_id: Optional[str] = None,
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
):
    """Get event statistics."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    base_filter = WorkflowEvent.occurred_at >= cutoff
    if workflow_run_id:
        base_filter = and_(base_filter, WorkflowEvent.workflow_run_id == workflow_run_id)
    
    # Total events
    total_query = select(func.count(WorkflowEvent.id)).where(base_filter)
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # By severity
    severity_query = select(
        WorkflowEvent.severity,
        func.count(WorkflowEvent.id)
    ).where(base_filter).group_by(WorkflowEvent.severity)
    
    result = await db.execute(severity_query)
    by_severity = {row[0]: row[1] for row in result.all()}
    
    # By type
    type_query = select(
        WorkflowEvent.event_type,
        func.count(WorkflowEvent.id)
    ).where(base_filter).group_by(WorkflowEvent.event_type)
    
    result = await db.execute(type_query)
    by_type = {row[0]: row[1] for row in result.all()}
    
    # Error count
    error_count = by_severity.get("error", 0) + by_severity.get("critical", 0)
    
    return {
        "period_hours": hours,
        "total_events": total,
        "by_severity": by_severity,
        "by_type": by_type,
        "error_count": error_count,
        "warning_count": by_severity.get("warning", 0)
    }


@router.get("/stream")
async def get_event_stream(
    workflow_run_id: str,
    since: Optional[datetime] = None,
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db)
):
    """Get event stream for a workflow run (for polling)."""
    query = select(WorkflowEvent).where(
        WorkflowEvent.workflow_run_id == workflow_run_id
    )
    
    if since:
        query = query.where(WorkflowEvent.occurred_at > since)
    
    query = query.order_by(WorkflowEvent.occurred_at).limit(limit)
    
    result = await db.execute(query)
    events = result.scalars().all()
    
    latest_timestamp = events[-1].occurred_at if events else since or datetime.utcnow()
    
    return {
        "events": [EventResponse.model_validate(e) for e in events],
        "count": len(events),
        "latest_timestamp": latest_timestamp.isoformat(),
        "has_more": len(events) == limit
    }


@router.get("/{event_id}", response_model=EventResponse)
async def get_event(
    event_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get an event."""
    result = await db.execute(
        select(WorkflowEvent).where(WorkflowEvent.id == event_id)
    )
    event = result.scalar_one_or_none()
    
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    
    return EventResponse.model_validate(event)


@router.delete("/{event_id}", status_code=204)
async def delete_event(
    event_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete an event."""
    result = await db.execute(
        select(WorkflowEvent).where(WorkflowEvent.id == event_id)
    )
    event = result.scalar_one_or_none()
    
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    
    await db.delete(event)
    await db.commit()


@router.get("/run/{workflow_run_id}/timeline")
async def get_run_timeline(
    workflow_run_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get event timeline for a workflow run."""
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == workflow_run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Workflow run not found")
    
    # Get all events ordered by time
    result = await db.execute(
        select(WorkflowEvent).where(
            WorkflowEvent.workflow_run_id == workflow_run_id
        ).order_by(WorkflowEvent.occurred_at)
    )
    events = result.scalars().all()
    
    # Build timeline
    timeline = []
    for event in events:
        timeline.append({
            "timestamp": event.occurred_at.isoformat(),
            "event_type": event.event_type,
            "event_name": event.event_name,
            "severity": event.severity,
            "message": event.message,
            "task_run_id": event.task_run_id,
            "source": event.source
        })
    
    return {
        "workflow_run_id": workflow_run_id,
        "workflow_name": run.workflow_name,
        "status": run.status,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "timeline": timeline,
        "total_events": len(timeline)
    }
