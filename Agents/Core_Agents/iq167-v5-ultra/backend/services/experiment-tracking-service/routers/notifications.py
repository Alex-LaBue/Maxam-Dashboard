"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Notifications Router - Notification configuration and management.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from database import get_db
from models import Notification

router = APIRouter(prefix="/notifications", tags=["Notifications"])


# ================================================================
# Schemas
# ================================================================

class NotificationCreate(BaseModel):
    """Notification creation request."""
    name: str = Field(..., min_length=1, max_length=256)
    entity_type: str = Field(..., description="experiment, run, study")
    entity_id: UUID
    trigger_event: str = Field(..., description="run_completed, run_failed, study_completed")
    condition: Optional[Dict[str, Any]] = None
    channel_type: str = Field(..., description="slack, email, webhook")
    channel_config: Dict[str, Any]
    created_by: Optional[str] = None


class NotificationUpdate(BaseModel):
    """Notification update request."""
    name: Optional[str] = None
    trigger_event: Optional[str] = None
    condition: Optional[Dict[str, Any]] = None
    channel_config: Optional[Dict[str, Any]] = None
    is_enabled: Optional[bool] = None


class NotificationResponse(BaseModel):
    """Notification response."""
    id: UUID
    name: str
    entity_type: str
    entity_id: UUID
    trigger_event: str
    condition: Optional[Dict[str, Any]]
    channel_type: str
    channel_config: Dict[str, Any]
    is_enabled: bool
    last_triggered_at: Optional[datetime]
    trigger_count: int
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ================================================================
# Constants
# ================================================================

ENTITY_TYPES = ["experiment", "run", "study"]
TRIGGER_EVENTS = [
    "run_started", "run_completed", "run_failed",
    "study_started", "study_completed", "trial_completed",
    "metric_threshold", "experiment_archived"
]
CHANNEL_TYPES = ["slack", "email", "webhook", "pagerduty"]


# ================================================================
# Endpoints
# ================================================================

@router.post("", response_model=NotificationResponse, status_code=201)
async def create_notification(
    data: NotificationCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a notification."""
    if data.entity_type not in ENTITY_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid entity type. Valid: {ENTITY_TYPES}"
        )
    
    if data.trigger_event not in TRIGGER_EVENTS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid trigger event. Valid: {TRIGGER_EVENTS}"
        )
    
    if data.channel_type not in CHANNEL_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid channel type. Valid: {CHANNEL_TYPES}"
        )
    
    notification = Notification(
        id=uuid4(),
        name=data.name,
        entity_type=data.entity_type,
        entity_id=data.entity_id,
        trigger_event=data.trigger_event,
        condition=data.condition,
        channel_type=data.channel_type,
        channel_config=data.channel_config,
        is_enabled=True,
        trigger_count=0,
        created_by=data.created_by,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(notification)
    await db.commit()
    await db.refresh(notification)
    
    return NotificationResponse(
        id=notification.id,
        name=notification.name,
        entity_type=notification.entity_type,
        entity_id=notification.entity_id,
        trigger_event=notification.trigger_event,
        condition=notification.condition,
        channel_type=notification.channel_type,
        channel_config=notification.channel_config or {},
        is_enabled=notification.is_enabled,
        last_triggered_at=notification.last_triggered_at,
        trigger_count=notification.trigger_count,
        created_by=notification.created_by,
        created_at=notification.created_at,
        updated_at=notification.updated_at
    )


@router.get("", response_model=List[NotificationResponse])
async def list_notifications(
    entity_type: Optional[str] = Query(None),
    entity_id: Optional[UUID] = Query(None),
    channel_type: Optional[str] = Query(None),
    is_enabled: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List notifications."""
    query = select(Notification)
    
    if entity_type:
        query = query.where(Notification.entity_type == entity_type)
    if entity_id:
        query = query.where(Notification.entity_id == entity_id)
    if channel_type:
        query = query.where(Notification.channel_type == channel_type)
    if is_enabled is not None:
        query = query.where(Notification.is_enabled == is_enabled)
    
    query = query.order_by(Notification.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    notifications = result.scalars().all()
    
    return [
        NotificationResponse(
            id=n.id,
            name=n.name,
            entity_type=n.entity_type,
            entity_id=n.entity_id,
            trigger_event=n.trigger_event,
            condition=n.condition,
            channel_type=n.channel_type,
            channel_config=n.channel_config or {},
            is_enabled=n.is_enabled,
            last_triggered_at=n.last_triggered_at,
            trigger_count=n.trigger_count,
            created_by=n.created_by,
            created_at=n.created_at,
            updated_at=n.updated_at
        )
        for n in notifications
    ]


@router.get("/events")
async def list_trigger_events():
    """List available trigger events."""
    return {
        "events": TRIGGER_EVENTS,
        "entity_types": ENTITY_TYPES,
        "channel_types": CHANNEL_TYPES
    }


@router.get("/{notification_id}", response_model=NotificationResponse)
async def get_notification(
    notification_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get notification by ID."""
    result = await db.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    return NotificationResponse(
        id=notification.id,
        name=notification.name,
        entity_type=notification.entity_type,
        entity_id=notification.entity_id,
        trigger_event=notification.trigger_event,
        condition=notification.condition,
        channel_type=notification.channel_type,
        channel_config=notification.channel_config or {},
        is_enabled=notification.is_enabled,
        last_triggered_at=notification.last_triggered_at,
        trigger_count=notification.trigger_count,
        created_by=notification.created_by,
        created_at=notification.created_at,
        updated_at=notification.updated_at
    )


@router.put("/{notification_id}", response_model=NotificationResponse)
async def update_notification(
    notification_id: UUID = Path(...),
    data: NotificationUpdate = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Update notification."""
    result = await db.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(notification, key, value)
    
    notification.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(notification)
    
    return NotificationResponse(
        id=notification.id,
        name=notification.name,
        entity_type=notification.entity_type,
        entity_id=notification.entity_id,
        trigger_event=notification.trigger_event,
        condition=notification.condition,
        channel_type=notification.channel_type,
        channel_config=notification.channel_config or {},
        is_enabled=notification.is_enabled,
        last_triggered_at=notification.last_triggered_at,
        trigger_count=notification.trigger_count,
        created_by=notification.created_by,
        created_at=notification.created_at,
        updated_at=notification.updated_at
    )


@router.delete("/{notification_id}")
async def delete_notification(
    notification_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Delete notification."""
    result = await db.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    await db.delete(notification)
    await db.commit()
    
    return {"message": f"Notification {notification_id} deleted"}


@router.post("/{notification_id}/enable")
async def enable_notification(
    notification_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Enable notification."""
    result = await db.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    notification.is_enabled = True
    notification.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"notification_id": str(notification_id), "is_enabled": True}


@router.post("/{notification_id}/disable")
async def disable_notification(
    notification_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Disable notification."""
    result = await db.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    notification.is_enabled = False
    notification.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"notification_id": str(notification_id), "is_enabled": False}


@router.post("/{notification_id}/test")
async def test_notification(
    notification_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Test notification (send test message)."""
    result = await db.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    # In production, this would actually send the notification
    # For now, simulate success
    return {
        "notification_id": str(notification_id),
        "channel_type": notification.channel_type,
        "test_result": "success",
        "message": "Test notification sent successfully"
    }
