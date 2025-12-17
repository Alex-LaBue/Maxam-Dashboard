"""
Notification API endpoints.
"""
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, update, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.models import (
    Notification,
    NotificationChannel,
    NotificationPriority,
    NotificationStatus,
    NotificationCategory,
    AlertType,
)
from src.services import notification_manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


# Request/Response Models

class SendNotificationRequest(BaseModel):
    """Request to send a notification."""
    user_id: str
    title: str = Field(..., max_length=255)
    message: str
    category: NotificationCategory = NotificationCategory.SYSTEM
    priority: NotificationPriority = NotificationPriority.NORMAL
    alert_type: Optional[AlertType] = None
    channels: Optional[List[NotificationChannel]] = None
    data: Optional[Dict[str, Any]] = None
    action_url: Optional[str] = Field(None, max_length=512)
    template_id: Optional[str] = None
    template_variables: Optional[Dict[str, Any]] = None
    scheduled_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None


class SendAlertRequest(BaseModel):
    """Request to send an alert."""
    user_id: str
    alert_type: AlertType
    title: str = Field(..., max_length=255)
    message: str
    data: Optional[Dict[str, Any]] = None
    action_url: Optional[str] = Field(None, max_length=512)


class SendBatchRequest(BaseModel):
    """Request to send batch notifications."""
    user_ids: List[str]
    title: str = Field(..., max_length=255)
    message: str
    category: NotificationCategory = NotificationCategory.SYSTEM
    priority: NotificationPriority = NotificationPriority.NORMAL
    channels: Optional[List[NotificationChannel]] = None
    data: Optional[Dict[str, Any]] = None


class NotificationResponse(BaseModel):
    """Notification response model."""
    id: str
    user_id: str
    title: str
    message: str
    category: str
    priority: str
    status: str
    read: bool
    action_url: Optional[str]
    data: Optional[Dict[str, Any]]
    created_at: datetime
    read_at: Optional[datetime]

    class Config:
        from_attributes = True


class MarkReadRequest(BaseModel):
    """Request to mark notifications as read."""
    notification_ids: List[str]


# Endpoints

@router.post("/send")
async def send_notification(
    request: SendNotificationRequest,
    session: AsyncSession = Depends(get_session),
):
    """Send a notification to a user."""
    result = await notification_manager.send(
        user_id=request.user_id,
        title=request.title,
        message=request.message,
        category=request.category,
        priority=request.priority,
        alert_type=request.alert_type,
        channels=request.channels,
        data=request.data,
        action_url=request.action_url,
        template_id=request.template_id,
        template_variables=request.template_variables,
        scheduled_at=request.scheduled_at,
        expires_at=request.expires_at,
    )
    
    if not result.get("success") and "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    
    return result


@router.post("/alert")
async def send_alert(
    request: SendAlertRequest,
    session: AsyncSession = Depends(get_session),
):
    """Send a trading alert."""
    result = await notification_manager.send_alert(
        user_id=request.user_id,
        alert_type=request.alert_type,
        title=request.title,
        message=request.message,
        data=request.data,
        action_url=request.action_url,
    )
    
    if not result.get("success") and "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    
    return result


@router.post("/batch")
async def send_batch_notification(
    request: SendBatchRequest,
    session: AsyncSession = Depends(get_session),
):
    """Send notification to multiple users."""
    result = await notification_manager.send_batch(
        user_ids=request.user_ids,
        title=request.title,
        message=request.message,
        category=request.category,
        priority=request.priority,
        channels=request.channels,
        data=request.data,
    )
    return result


@router.get("/user/{user_id}")
async def get_user_notifications(
    user_id: str,
    category: Optional[NotificationCategory] = None,
    status: Optional[NotificationStatus] = None,
    read: Optional[bool] = None,
    limit: int = Query(default=50, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
):
    """Get notifications for a user."""
    query = select(Notification).where(
        Notification.user_id == UUID(user_id)
    ).order_by(Notification.created_at.desc())
    
    if category:
        query = query.where(Notification.category == category)
    
    if status:
        query = query.where(Notification.status == status)
    
    if read is not None:
        query = query.where(Notification.read == read)
    
    query = query.limit(limit).offset(offset)
    
    result = await session.execute(query)
    notifications = result.scalars().all()
    
    # Get total count
    count_query = select(func.count(Notification.id)).where(
        Notification.user_id == UUID(user_id)
    )
    if category:
        count_query = count_query.where(Notification.category == category)
    if status:
        count_query = count_query.where(Notification.status == status)
    if read is not None:
        count_query = count_query.where(Notification.read == read)
    
    count_result = await session.execute(count_query)
    total = count_result.scalar()
    
    return {
        "notifications": [
            NotificationResponse(
                id=str(n.id),
                user_id=str(n.user_id),
                title=n.title,
                message=n.message,
                category=n.category.value,
                priority=n.priority.value,
                status=n.status.value,
                read=n.read,
                action_url=n.action_url,
                data=n.data,
                created_at=n.created_at,
                read_at=n.read_at,
            )
            for n in notifications
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/user/{user_id}/unread-count")
async def get_unread_count(
    user_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Get count of unread notifications."""
    result = await session.execute(
        select(func.count(Notification.id)).where(
            Notification.user_id == UUID(user_id),
            Notification.read == False,
        )
    )
    count = result.scalar()
    return {"unread_count": count}


@router.get("/{notification_id}")
async def get_notification(
    notification_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Get a specific notification."""
    result = await session.execute(
        select(Notification).where(Notification.id == UUID(notification_id))
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    return NotificationResponse(
        id=str(notification.id),
        user_id=str(notification.user_id),
        title=notification.title,
        message=notification.message,
        category=notification.category.value,
        priority=notification.priority.value,
        status=notification.status.value,
        read=notification.read,
        action_url=notification.action_url,
        data=notification.data,
        created_at=notification.created_at,
        read_at=notification.read_at,
    )


@router.post("/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Mark a notification as read."""
    result = await session.execute(
        update(Notification)
        .where(Notification.id == UUID(notification_id))
        .values(read=True, read_at=datetime.utcnow())
        .returning(Notification.id)
    )
    
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Notification not found")
    
    await session.commit()
    return {"success": True}


@router.post("/mark-read")
async def mark_notifications_read(
    request: MarkReadRequest,
    session: AsyncSession = Depends(get_session),
):
    """Mark multiple notifications as read."""
    notification_ids = [UUID(nid) for nid in request.notification_ids]
    
    await session.execute(
        update(Notification)
        .where(Notification.id.in_(notification_ids))
        .values(read=True, read_at=datetime.utcnow())
    )
    await session.commit()
    
    return {"success": True, "count": len(notification_ids)}


@router.post("/user/{user_id}/mark-all-read")
async def mark_all_read(
    user_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Mark all notifications as read for a user."""
    result = await session.execute(
        update(Notification)
        .where(
            Notification.user_id == UUID(user_id),
            Notification.read == False,
        )
        .values(read=True, read_at=datetime.utcnow())
    )
    await session.commit()
    
    return {"success": True, "count": result.rowcount}


@router.delete("/{notification_id}")
async def delete_notification(
    notification_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Delete a notification."""
    result = await session.execute(
        delete(Notification).where(Notification.id == UUID(notification_id))
    )
    
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    await session.commit()
    return {"success": True}


@router.delete("/user/{user_id}")
async def delete_user_notifications(
    user_id: str,
    before: Optional[datetime] = None,
    session: AsyncSession = Depends(get_session),
):
    """Delete all notifications for a user."""
    query = delete(Notification).where(Notification.user_id == UUID(user_id))
    
    if before:
        query = query.where(Notification.created_at < before)
    
    result = await session.execute(query)
    await session.commit()
    
    return {"success": True, "deleted": result.rowcount}
