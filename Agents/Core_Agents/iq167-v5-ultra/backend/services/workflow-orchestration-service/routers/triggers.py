"""
IQ-167 V5.0 ULTRA - Workflow Orchestration Service Triggers Router

Workflow trigger management endpoints.
"""

import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings, TRIGGER_TYPES
from models import WorkflowTrigger, WorkflowDefinition

router = APIRouter(prefix="/triggers", tags=["Triggers"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class TriggerCreate(BaseModel):
    """Create a workflow trigger."""
    workflow_id: str
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    trigger_type: str
    config: Dict[str, Any] = Field(default_factory=dict)
    event_source: Optional[str] = None
    event_type: Optional[str] = None
    event_filter: Dict[str, Any] = Field(default_factory=dict)
    webhook_path: Optional[str] = None
    webhook_secret: Optional[str] = None
    params: Dict[str, Any] = Field(default_factory=dict)
    priority: str = Field(default="medium")
    is_enabled: bool = Field(default=True)
    rate_limit_per_minute: Optional[int] = Field(None, ge=1)
    rate_limit_per_hour: Optional[int] = Field(None, ge=1)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TriggerUpdate(BaseModel):
    """Update a workflow trigger."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    event_source: Optional[str] = None
    event_type: Optional[str] = None
    event_filter: Optional[Dict[str, Any]] = None
    webhook_path: Optional[str] = None
    webhook_secret: Optional[str] = None
    params: Optional[Dict[str, Any]] = None
    priority: Optional[str] = None
    rate_limit_per_minute: Optional[int] = Field(None, ge=1)
    rate_limit_per_hour: Optional[int] = Field(None, ge=1)
    metadata: Optional[Dict[str, Any]] = None


class TriggerResponse(BaseModel):
    """Trigger response."""
    id: str
    workflow_id: str
    name: str
    description: Optional[str]
    trigger_type: str
    config: Dict[str, Any]
    event_source: Optional[str]
    event_type: Optional[str]
    event_filter: Dict[str, Any]
    webhook_path: Optional[str]
    params: Dict[str, Any]
    priority: str
    is_enabled: bool
    trigger_count: int
    last_triggered_at: Optional[datetime]
    rate_limit_per_minute: Optional[int]
    rate_limit_per_hour: Optional[int]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=TriggerResponse, status_code=201)
async def create_trigger(
    trigger: TriggerCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a workflow trigger."""
    # Verify workflow exists
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.id == trigger.workflow_id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    # Validate trigger type
    if trigger.trigger_type not in TRIGGER_TYPES:
        raise HTTPException(status_code=400, detail=f"Invalid trigger type: {trigger.trigger_type}")
    
    # Validate webhook path uniqueness if webhook trigger
    if trigger.trigger_type == "webhook" and trigger.webhook_path:
        result = await db.execute(
            select(WorkflowTrigger).where(WorkflowTrigger.webhook_path == trigger.webhook_path)
        )
        if result.scalar_one_or_none():
            raise HTTPException(status_code=409, detail="Webhook path already in use")
    
    db_trigger = WorkflowTrigger(
        id=str(uuid.uuid4()),
        workflow_id=trigger.workflow_id,
        name=trigger.name,
        description=trigger.description,
        trigger_type=trigger.trigger_type,
        config=trigger.config,
        event_source=trigger.event_source,
        event_type=trigger.event_type,
        event_filter=trigger.event_filter,
        webhook_path=trigger.webhook_path,
        webhook_secret=trigger.webhook_secret,
        params=trigger.params,
        priority=trigger.priority,
        is_enabled=trigger.is_enabled,
        rate_limit_per_minute=trigger.rate_limit_per_minute,
        rate_limit_per_hour=trigger.rate_limit_per_hour,
        metadata=trigger.metadata
    )
    
    db.add(db_trigger)
    await db.commit()
    await db.refresh(db_trigger)
    
    return TriggerResponse.model_validate(db_trigger)


@router.get("", response_model=List[TriggerResponse])
async def list_triggers(
    workflow_id: Optional[str] = None,
    trigger_type: Optional[str] = None,
    is_enabled: Optional[bool] = None,
    search: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List workflow triggers."""
    query = select(WorkflowTrigger)
    
    filters = []
    
    if workflow_id:
        filters.append(WorkflowTrigger.workflow_id == workflow_id)
    
    if trigger_type:
        filters.append(WorkflowTrigger.trigger_type == trigger_type)
    
    if is_enabled is not None:
        filters.append(WorkflowTrigger.is_enabled == is_enabled)
    
    if search:
        filters.append(
            or_(
                WorkflowTrigger.name.ilike(f"%{search}%"),
                WorkflowTrigger.description.ilike(f"%{search}%")
            )
        )
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(WorkflowTrigger.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    triggers = result.scalars().all()
    
    return [TriggerResponse.model_validate(t) for t in triggers]


@router.get("/types")
async def list_trigger_types():
    """List available trigger types."""
    return TRIGGER_TYPES


@router.get("/stats")
async def get_trigger_stats(
    db: AsyncSession = Depends(get_db)
):
    """Get trigger statistics."""
    # Total
    total_query = select(func.count(WorkflowTrigger.id))
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # By type
    type_query = select(
        WorkflowTrigger.trigger_type,
        func.count(WorkflowTrigger.id)
    ).group_by(WorkflowTrigger.trigger_type)
    
    result = await db.execute(type_query)
    by_type = {row[0]: row[1] for row in result.all()}
    
    # Total triggers fired
    fired_query = select(func.sum(WorkflowTrigger.trigger_count))
    result = await db.execute(fired_query)
    total_fired = result.scalar() or 0
    
    return {
        "total_triggers": total,
        "by_type": by_type,
        "total_times_fired": total_fired
    }


@router.get("/{trigger_id}", response_model=TriggerResponse)
async def get_trigger(
    trigger_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a trigger."""
    result = await db.execute(
        select(WorkflowTrigger).where(WorkflowTrigger.id == trigger_id)
    )
    trigger = result.scalar_one_or_none()
    
    if not trigger:
        raise HTTPException(status_code=404, detail="Trigger not found")
    
    return TriggerResponse.model_validate(trigger)


@router.put("/{trigger_id}", response_model=TriggerResponse)
async def update_trigger(
    trigger_id: str,
    update: TriggerUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a trigger."""
    result = await db.execute(
        select(WorkflowTrigger).where(WorkflowTrigger.id == trigger_id)
    )
    trigger = result.scalar_one_or_none()
    
    if not trigger:
        raise HTTPException(status_code=404, detail="Trigger not found")
    
    update_data = update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(trigger, field, value)
    
    trigger.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(trigger)
    
    return TriggerResponse.model_validate(trigger)


@router.delete("/{trigger_id}", status_code=204)
async def delete_trigger(
    trigger_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a trigger."""
    result = await db.execute(
        select(WorkflowTrigger).where(WorkflowTrigger.id == trigger_id)
    )
    trigger = result.scalar_one_or_none()
    
    if not trigger:
        raise HTTPException(status_code=404, detail="Trigger not found")
    
    await db.delete(trigger)
    await db.commit()


@router.post("/{trigger_id}/enable", response_model=TriggerResponse)
async def enable_trigger(
    trigger_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Enable a trigger."""
    result = await db.execute(
        select(WorkflowTrigger).where(WorkflowTrigger.id == trigger_id)
    )
    trigger = result.scalar_one_or_none()
    
    if not trigger:
        raise HTTPException(status_code=404, detail="Trigger not found")
    
    trigger.is_enabled = True
    trigger.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(trigger)
    
    return TriggerResponse.model_validate(trigger)


@router.post("/{trigger_id}/disable", response_model=TriggerResponse)
async def disable_trigger(
    trigger_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Disable a trigger."""
    result = await db.execute(
        select(WorkflowTrigger).where(WorkflowTrigger.id == trigger_id)
    )
    trigger = result.scalar_one_or_none()
    
    if not trigger:
        raise HTTPException(status_code=404, detail="Trigger not found")
    
    trigger.is_enabled = False
    trigger.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(trigger)
    
    return TriggerResponse.model_validate(trigger)


@router.post("/{trigger_id}/fire")
async def fire_trigger(
    trigger_id: str,
    payload: Dict[str, Any] = None,
    db: AsyncSession = Depends(get_db)
):
    """Manually fire a trigger."""
    result = await db.execute(
        select(WorkflowTrigger).where(WorkflowTrigger.id == trigger_id)
    )
    trigger = result.scalar_one_or_none()
    
    if not trigger:
        raise HTTPException(status_code=404, detail="Trigger not found")
    
    if not trigger.is_enabled:
        raise HTTPException(status_code=400, detail="Trigger is disabled")
    
    # Update trigger stats
    trigger.trigger_count += 1
    trigger.last_triggered_at = datetime.utcnow()
    
    await db.commit()
    
    return {
        "status": "fired",
        "trigger_id": trigger_id,
        "workflow_id": trigger.workflow_id,
        "fired_at": datetime.utcnow().isoformat()
    }


# Webhook endpoint for external triggers
@router.post("/webhook/{webhook_path:path}")
async def webhook_trigger(
    webhook_path: str,
    payload: Dict[str, Any] = None,
    db: AsyncSession = Depends(get_db)
):
    """Handle webhook trigger."""
    result = await db.execute(
        select(WorkflowTrigger).where(
            and_(
                WorkflowTrigger.webhook_path == webhook_path,
                WorkflowTrigger.trigger_type == "webhook",
                WorkflowTrigger.is_enabled == True
            )
        )
    )
    trigger = result.scalar_one_or_none()
    
    if not trigger:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    # Update trigger stats
    trigger.trigger_count += 1
    trigger.last_triggered_at = datetime.utcnow()
    
    await db.commit()
    
    return {
        "status": "received",
        "trigger_id": trigger.id,
        "workflow_id": trigger.workflow_id,
        "received_at": datetime.utcnow().isoformat()
    }
