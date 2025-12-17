"""
IQ-167 V5.0 ULTRA - Notification Service Notifications Router

Core notification management endpoints.
"""

import uuid
import hashlib
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy import select, func, and_, or_, desc, update
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field, EmailStr

from database import get_db
from config import (
    get_settings,
    NOTIFICATION_CHANNELS,
    NOTIFICATION_TYPES,
    NOTIFICATION_PRIORITIES,
    NOTIFICATION_CATEGORIES
)
from models import (
    Notification,
    NotificationDelivery,
    NotificationTemplate,
    NotificationQueue,
    UserPreferences,
    UserSubscription
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class NotificationCreate(BaseModel):
    """Create a notification."""
    notification_type: str
    title: str = Field(..., min_length=1, max_length=500)
    body: str = Field(..., min_length=1)
    html_body: Optional[str] = None
    
    # Recipients
    user_id: Optional[str] = None
    recipient_email: Optional[str] = None
    recipient_phone: Optional[str] = None
    recipients: List[str] = Field(default_factory=list)
    
    # Channels
    channels: List[str] = Field(default_factory=list)
    primary_channel: Optional[str] = None
    
    # Template
    template_id: Optional[str] = None
    template_data: Dict[str, Any] = Field(default_factory=dict)
    
    # Priority and timing
    priority: str = Field(default="medium")
    scheduled_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    
    # Additional content
    attachments: Optional[List[Dict[str, Any]]] = None
    actions: Optional[List[Dict[str, Any]]] = None
    
    # Metadata
    source_service: Optional[str] = None
    source_event: Optional[str] = None
    correlation_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)
    
    # Deduplication
    dedup_key: Optional[str] = None


class NotificationResponse(BaseModel):
    """Notification response."""
    id: str
    notification_type: str
    category: str
    title: str
    body: str
    user_id: Optional[str]
    channels: List[str]
    primary_channel: str
    priority: str
    status: str
    scheduled_at: Optional[datetime]
    sent_at: Optional[datetime]
    delivered_at: Optional[datetime]
    attempt_count: int
    error_message: Optional[str]
    created_at: datetime
    
    class Config:
        from_attributes = True


class BatchNotificationCreate(BaseModel):
    """Create batch notifications."""
    notification_type: str
    title: str
    body: str
    user_ids: List[str]
    channels: List[str] = Field(default_factory=list)
    priority: str = Field(default="medium")
    template_id: Optional[str] = None
    template_data: Dict[str, Any] = Field(default_factory=dict)


# =============================================================================
# Helper Functions
# =============================================================================

def generate_dedup_key(notification: NotificationCreate) -> str:
    """Generate deduplication key for notification."""
    key_parts = [
        notification.notification_type,
        notification.user_id or "",
        notification.title,
        notification.body[:100]
    ]
    return hashlib.sha256("|".join(key_parts).encode()).hexdigest()[:32]


async def check_user_preferences(
    user_id: str,
    notification_type: str,
    category: str,
    channel: str,
    db: AsyncSession
) -> bool:
    """Check if user should receive notification on channel."""
    # Get user preferences
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == user_id)
    )
    prefs = result.scalar_one_or_none()
    
    if prefs:
        # Check if notifications are globally disabled
        if not prefs.notifications_enabled:
            return False
        
        # Check category preferences
        if category in prefs.disabled_categories:
            return False
    
    # Check subscription
    result = await db.execute(
        select(UserSubscription).where(
            and_(
                UserSubscription.user_id == user_id,
                or_(
                    UserSubscription.notification_type == notification_type,
                    UserSubscription.notification_type.is_(None)
                ),
                or_(
                    UserSubscription.category == category,
                    UserSubscription.category.is_(None)
                ),
                UserSubscription.channel == channel
            )
        )
    )
    subscription = result.scalar_one_or_none()
    
    if subscription and not subscription.is_enabled:
        return False
    
    return True


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=NotificationResponse, status_code=201)
async def create_notification(
    notification: NotificationCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Create and send a notification."""
    # Validate notification type
    if notification.notification_type not in NOTIFICATION_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid notification type. Valid types: {list(NOTIFICATION_TYPES.keys())}"
        )
    
    # Get notification type config
    type_config = NOTIFICATION_TYPES[notification.notification_type]
    category = type_config["category"]
    
    # Validate priority
    if notification.priority not in NOTIFICATION_PRIORITIES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid priority. Valid priorities: {list(NOTIFICATION_PRIORITIES.keys())}"
        )
    
    # Determine channels
    channels = notification.channels or type_config.get("default_channels", ["in_app"])
    
    # Validate channels
    for channel in channels:
        if channel not in NOTIFICATION_CHANNELS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid channel: {channel}. Valid channels: {list(NOTIFICATION_CHANNELS.keys())}"
            )
    
    primary_channel = notification.primary_channel or channels[0]
    
    # Check deduplication
    dedup_key = notification.dedup_key or generate_dedup_key(notification)
    if settings.dedup_enabled:
        result = await db.execute(
            select(Notification).where(
                and_(
                    Notification.dedup_key == dedup_key,
                    Notification.created_at >= datetime.utcnow() - timedelta(seconds=settings.dedup_window_seconds)
                )
            )
        )
        existing = result.scalar_one_or_none()
        if existing:
            return NotificationResponse.model_validate(existing)
    
    # Apply template if provided
    title = notification.title
    body = notification.body
    html_body = notification.html_body
    
    if notification.template_id:
        result = await db.execute(
            select(NotificationTemplate).where(NotificationTemplate.id == notification.template_id)
        )
        template = result.scalar_one_or_none()
        if template:
            # TODO: Render template with template_data using Jinja2
            title = template.default_title
            body = template.default_body
            html_body = template.default_html_body
    
    # Calculate TTL/expiry
    priority_config = NOTIFICATION_PRIORITIES[notification.priority]
    expires_at = notification.expires_at
    if not expires_at and priority_config.get("ttl_seconds"):
        expires_at = datetime.utcnow() + timedelta(seconds=priority_config["ttl_seconds"])
    
    # Create notification
    db_notification = Notification(
        id=str(uuid.uuid4()),
        notification_type=notification.notification_type,
        category=category,
        title=title,
        body=body,
        html_body=html_body,
        template_id=notification.template_id,
        template_data=notification.template_data,
        user_id=notification.user_id,
        recipient_email=notification.recipient_email,
        recipient_phone=notification.recipient_phone,
        recipients=notification.recipients,
        channels=channels,
        primary_channel=primary_channel,
        priority=notification.priority,
        scheduled_at=notification.scheduled_at,
        expires_at=expires_at,
        status="pending" if not notification.scheduled_at else "scheduled",
        attachments=notification.attachments,
        actions=notification.actions,
        source_service=notification.source_service,
        source_event=notification.source_event,
        correlation_id=notification.correlation_id,
        metadata=notification.metadata,
        tags=notification.tags,
        dedup_key=dedup_key,
        max_attempts=settings.retry_max_attempts
    )
    
    db.add(db_notification)
    
    # Create delivery records for each channel
    for channel in channels:
        # Determine recipient based on channel
        recipient = ""
        if channel == "email":
            recipient = notification.recipient_email or ""
        elif channel == "sms":
            recipient = notification.recipient_phone or ""
        elif channel in ["push", "in_app"]:
            recipient = notification.user_id or ""
        else:
            recipient = notification.user_id or ""
        
        delivery = NotificationDelivery(
            id=str(uuid.uuid4()),
            notification_id=db_notification.id,
            channel=channel,
            provider=NOTIFICATION_CHANNELS[channel]["providers"][0],
            recipient=recipient,
            recipient_type=channel,
            status="pending",
            max_attempts=settings.retry_max_attempts
        )
        db.add(delivery)
        
        # Add to queue if not scheduled for later
        if not notification.scheduled_at:
            queue_item = NotificationQueue(
                id=str(uuid.uuid4()),
                notification_id=db_notification.id,
                delivery_id=delivery.id,
                queue_name=f"notifications_{channel}",
                priority=NOTIFICATION_PRIORITIES[notification.priority]["value"],
                status="pending",
                expires_at=expires_at
            )
            db.add(queue_item)
    
    await db.commit()
    await db.refresh(db_notification)
    
    return NotificationResponse.model_validate(db_notification)


@router.get("", response_model=List[NotificationResponse])
async def list_notifications(
    user_id: Optional[str] = None,
    notification_type: Optional[str] = None,
    category: Optional[str] = None,
    channel: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    days: int = Query(7, ge=1, le=90),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List notifications with filters."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    query = select(Notification).where(Notification.created_at >= cutoff)
    
    filters = []
    
    if user_id:
        filters.append(Notification.user_id == user_id)
    
    if notification_type:
        filters.append(Notification.notification_type == notification_type)
    
    if category:
        filters.append(Notification.category == category)
    
    if channel:
        filters.append(Notification.primary_channel == channel)
    
    if status:
        filters.append(Notification.status == status)
    
    if priority:
        filters.append(Notification.priority == priority)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(Notification.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    notifications = result.scalars().all()
    
    return [NotificationResponse.model_validate(n) for n in notifications]


@router.get("/types")
async def list_notification_types():
    """List available notification types."""
    return NOTIFICATION_TYPES


@router.get("/priorities")
async def list_priorities():
    """List notification priorities."""
    return NOTIFICATION_PRIORITIES


@router.get("/categories")
async def list_categories():
    """List notification categories."""
    return NOTIFICATION_CATEGORIES


@router.get("/stats")
async def get_notification_stats(
    days: int = Query(7, ge=1, le=90),
    db: AsyncSession = Depends(get_db)
):
    """Get notification statistics."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    # Total notifications
    total_query = select(func.count(Notification.id)).where(
        Notification.created_at >= cutoff
    )
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # By status
    status_query = select(
        Notification.status,
        func.count(Notification.id)
    ).where(Notification.created_at >= cutoff).group_by(Notification.status)
    
    result = await db.execute(status_query)
    by_status = {row[0]: row[1] for row in result.all()}
    
    # By channel
    channel_query = select(
        Notification.primary_channel,
        func.count(Notification.id)
    ).where(Notification.created_at >= cutoff).group_by(Notification.primary_channel)
    
    result = await db.execute(channel_query)
    by_channel = {row[0]: row[1] for row in result.all()}
    
    # By type
    type_query = select(
        Notification.notification_type,
        func.count(Notification.id)
    ).where(Notification.created_at >= cutoff).group_by(Notification.notification_type)
    
    result = await db.execute(type_query)
    by_type = {row[0]: row[1] for row in result.all()}
    
    # By priority
    priority_query = select(
        Notification.priority,
        func.count(Notification.id)
    ).where(Notification.created_at >= cutoff).group_by(Notification.priority)
    
    result = await db.execute(priority_query)
    by_priority = {row[0]: row[1] for row in result.all()}
    
    # Delivery rate
    delivered = by_status.get("delivered", 0)
    failed = by_status.get("failed", 0)
    delivery_rate = round(delivered / (delivered + failed) * 100, 2) if (delivered + failed) > 0 else 0
    
    return {
        "period_days": days,
        "total_notifications": total,
        "by_status": by_status,
        "by_channel": by_channel,
        "by_type": by_type,
        "by_priority": by_priority,
        "delivery_rate": delivery_rate
    }


@router.get("/{notification_id}", response_model=NotificationResponse)
async def get_notification(
    notification_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get notification by ID."""
    result = await db.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    return NotificationResponse.model_validate(notification)


@router.get("/{notification_id}/deliveries")
async def get_notification_deliveries(
    notification_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get delivery records for a notification."""
    result = await db.execute(
        select(NotificationDelivery).where(
            NotificationDelivery.notification_id == notification_id
        )
    )
    deliveries = result.scalars().all()
    
    return [
        {
            "id": d.id,
            "channel": d.channel,
            "provider": d.provider,
            "recipient": d.recipient,
            "status": d.status,
            "sent_at": d.sent_at.isoformat() if d.sent_at else None,
            "delivered_at": d.delivered_at.isoformat() if d.delivered_at else None,
            "attempt_number": d.attempt_number,
            "error_message": d.error_message,
            "provider_message_id": d.provider_message_id
        }
        for d in deliveries
    ]


@router.post("/{notification_id}/cancel")
async def cancel_notification(
    notification_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Cancel a pending notification."""
    result = await db.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    if notification.status not in ["pending", "scheduled"]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel notification with status: {notification.status}"
        )
    
    notification.status = "cancelled"
    
    # Cancel deliveries
    await db.execute(
        update(NotificationDelivery)
        .where(NotificationDelivery.notification_id == notification_id)
        .values(status="cancelled")
    )
    
    # Remove from queue
    await db.execute(
        update(NotificationQueue)
        .where(NotificationQueue.notification_id == notification_id)
        .values(status="cancelled")
    )
    
    await db.commit()
    
    return {"status": "cancelled", "notification_id": notification_id}


@router.post("/{notification_id}/retry")
async def retry_notification(
    notification_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Retry a failed notification."""
    result = await db.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    if notification.status != "failed":
        raise HTTPException(
            status_code=400,
            detail="Can only retry failed notifications"
        )
    
    if notification.attempt_count >= notification.max_attempts:
        raise HTTPException(
            status_code=400,
            detail="Maximum retry attempts reached"
        )
    
    notification.status = "pending"
    notification.attempt_count += 1
    notification.last_attempt_at = datetime.utcnow()
    notification.error_message = None
    
    # Re-queue failed deliveries
    result = await db.execute(
        select(NotificationDelivery).where(
            and_(
                NotificationDelivery.notification_id == notification_id,
                NotificationDelivery.status == "failed"
            )
        )
    )
    failed_deliveries = result.scalars().all()
    
    for delivery in failed_deliveries:
        delivery.status = "pending"
        delivery.attempt_number += 1
        delivery.error_message = None
        
        queue_item = NotificationQueue(
            id=str(uuid.uuid4()),
            notification_id=notification_id,
            delivery_id=delivery.id,
            queue_name=f"notifications_{delivery.channel}",
            priority=NOTIFICATION_PRIORITIES[notification.priority]["value"],
            status="pending"
        )
        db.add(queue_item)
    
    await db.commit()
    
    return {
        "status": "retrying",
        "notification_id": notification_id,
        "attempt": notification.attempt_count
    }


@router.delete("/{notification_id}", status_code=204)
async def delete_notification(
    notification_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a notification."""
    result = await db.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    await db.delete(notification)
    await db.commit()


@router.post("/batch", status_code=201)
async def create_batch_notifications(
    batch: BatchNotificationCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create batch notifications for multiple users."""
    if not batch.user_ids:
        raise HTTPException(status_code=400, detail="No user IDs provided")
    
    if len(batch.user_ids) > 1000:
        raise HTTPException(status_code=400, detail="Maximum 1000 recipients per batch")
    
    # Validate notification type
    if batch.notification_type not in NOTIFICATION_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid notification type"
        )
    
    type_config = NOTIFICATION_TYPES[batch.notification_type]
    category = type_config["category"]
    channels = batch.channels or type_config.get("default_channels", ["in_app"])
    
    created_count = 0
    notification_ids = []
    
    for user_id in batch.user_ids:
        db_notification = Notification(
            id=str(uuid.uuid4()),
            notification_type=batch.notification_type,
            category=category,
            title=batch.title,
            body=batch.body,
            template_id=batch.template_id,
            template_data=batch.template_data,
            user_id=user_id,
            channels=channels,
            primary_channel=channels[0],
            priority=batch.priority,
            status="pending"
        )
        db.add(db_notification)
        notification_ids.append(db_notification.id)
        
        for channel in channels:
            delivery = NotificationDelivery(
                id=str(uuid.uuid4()),
                notification_id=db_notification.id,
                channel=channel,
                provider=NOTIFICATION_CHANNELS[channel]["providers"][0],
                recipient=user_id,
                recipient_type=channel,
                status="pending"
            )
            db.add(delivery)
        
        created_count += 1
    
    await db.commit()
    
    return {
        "created_count": created_count,
        "notification_ids": notification_ids[:100]  # Return first 100 IDs
    }
