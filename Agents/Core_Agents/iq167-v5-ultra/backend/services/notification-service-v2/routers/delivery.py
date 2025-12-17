"""
IQ-167 V5.0 ULTRA - Notification Service Delivery Router

Notification delivery tracking and queue management.
"""

import uuid
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_, or_, update, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings, NOTIFICATION_CHANNELS, NOTIFICATION_PRIORITIES, DELIVERY_STATUSES
from models import NotificationDelivery, NotificationQueue, Notification

router = APIRouter(prefix="/delivery", tags=["Delivery"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class DeliveryResponse(BaseModel):
    """Delivery response."""
    id: str
    notification_id: str
    channel: str
    provider: str
    recipient: str
    status: str
    sent_at: Optional[datetime]
    delivered_at: Optional[datetime]
    attempt_number: int
    error_message: Optional[str]
    provider_message_id: Optional[str]
    created_at: datetime
    
    class Config:
        from_attributes = True


class DeliveryStatusUpdate(BaseModel):
    """Update delivery status."""
    status: str
    provider_message_id: Optional[str] = None
    provider_response: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    error_code: Optional[str] = None


class QueueItemResponse(BaseModel):
    """Queue item response."""
    id: str
    notification_id: str
    delivery_id: Optional[str]
    queue_name: str
    priority: int
    status: str
    queued_at: datetime
    visible_at: datetime
    claimed_at: Optional[datetime]
    claimed_by: Optional[str]
    attempt_number: int


# =============================================================================
# Delivery Endpoints
# =============================================================================

@router.get("", response_model=List[DeliveryResponse])
async def list_deliveries(
    notification_id: Optional[str] = None,
    channel: Optional[str] = None,
    status: Optional[str] = None,
    days: int = Query(7, ge=1, le=90),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List delivery records."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    query = select(NotificationDelivery).where(NotificationDelivery.created_at >= cutoff)
    
    filters = []
    
    if notification_id:
        filters.append(NotificationDelivery.notification_id == notification_id)
    
    if channel:
        filters.append(NotificationDelivery.channel == channel)
    
    if status:
        filters.append(NotificationDelivery.status == status)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(NotificationDelivery.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    deliveries = result.scalars().all()
    
    return [DeliveryResponse.model_validate(d) for d in deliveries]


@router.get("/statuses")
async def list_delivery_statuses():
    """List available delivery statuses."""
    return DELIVERY_STATUSES


@router.get("/stats")
async def get_delivery_stats(
    days: int = Query(7, ge=1, le=90),
    db: AsyncSession = Depends(get_db)
):
    """Get delivery statistics."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    # Total deliveries
    total_query = select(func.count(NotificationDelivery.id)).where(
        NotificationDelivery.created_at >= cutoff
    )
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # By status
    status_query = select(
        NotificationDelivery.status,
        func.count(NotificationDelivery.id)
    ).where(NotificationDelivery.created_at >= cutoff).group_by(NotificationDelivery.status)
    
    result = await db.execute(status_query)
    by_status = {row[0]: row[1] for row in result.all()}
    
    # By channel
    channel_query = select(
        NotificationDelivery.channel,
        func.count(NotificationDelivery.id)
    ).where(NotificationDelivery.created_at >= cutoff).group_by(NotificationDelivery.channel)
    
    result = await db.execute(channel_query)
    by_channel = {row[0]: row[1] for row in result.all()}
    
    # Success rate
    delivered = by_status.get("delivered", 0)
    failed = by_status.get("failed", 0) + by_status.get("bounced", 0) + by_status.get("rejected", 0)
    success_rate = round(delivered / (delivered + failed) * 100, 2) if (delivered + failed) > 0 else 0
    
    # Average delivery time
    avg_query = select(
        func.avg(
            func.extract('epoch', NotificationDelivery.delivered_at) -
            func.extract('epoch', NotificationDelivery.queued_at)
        )
    ).where(
        NotificationDelivery.created_at >= cutoff,
        NotificationDelivery.status == "delivered"
    )
    result = await db.execute(avg_query)
    avg_time = result.scalar()
    
    return {
        "period_days": days,
        "total_deliveries": total,
        "by_status": by_status,
        "by_channel": by_channel,
        "success_rate": success_rate,
        "avg_delivery_time_seconds": round(avg_time, 2) if avg_time else None
    }


@router.get("/{delivery_id}", response_model=DeliveryResponse)
async def get_delivery(
    delivery_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get delivery by ID."""
    result = await db.execute(
        select(NotificationDelivery).where(NotificationDelivery.id == delivery_id)
    )
    delivery = result.scalar_one_or_none()
    
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")
    
    return DeliveryResponse.model_validate(delivery)


@router.put("/{delivery_id}/status")
async def update_delivery_status(
    delivery_id: str,
    status_update: DeliveryStatusUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update delivery status (webhook callback)."""
    result = await db.execute(
        select(NotificationDelivery).where(NotificationDelivery.id == delivery_id)
    )
    delivery = result.scalar_one_or_none()
    
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")
    
    # Validate status
    if status_update.status not in DELIVERY_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")
    
    delivery.status = status_update.status
    
    if status_update.status == "sent":
        delivery.sent_at = datetime.utcnow()
    elif status_update.status == "delivered":
        delivery.delivered_at = datetime.utcnow()
    elif status_update.status in ["failed", "bounced", "rejected"]:
        delivery.error_message = status_update.error_message
        delivery.error_code = status_update.error_code
    
    if status_update.provider_message_id:
        delivery.provider_message_id = status_update.provider_message_id
    
    if status_update.provider_response:
        delivery.provider_response = status_update.provider_response
    
    # Update parent notification status
    notification = await db.execute(
        select(Notification).where(Notification.id == delivery.notification_id)
    )
    notification = notification.scalar_one_or_none()
    
    if notification:
        if status_update.status == "delivered":
            notification.status = "delivered"
            notification.delivered_at = datetime.utcnow()
        elif status_update.status in ["failed", "bounced", "rejected"]:
            # Check if all deliveries failed
            all_deliveries = await db.execute(
                select(NotificationDelivery).where(
                    NotificationDelivery.notification_id == notification.id
                )
            )
            deliveries = all_deliveries.scalars().all()
            
            all_failed = all(d.status in ["failed", "bounced", "rejected"] for d in deliveries)
            if all_failed:
                notification.status = "failed"
                notification.error_message = status_update.error_message
    
    await db.commit()
    
    return {"status": "updated", "delivery_id": delivery_id, "new_status": status_update.status}


@router.post("/{delivery_id}/opened")
async def track_open(
    delivery_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Track notification open event."""
    result = await db.execute(
        select(NotificationDelivery).where(NotificationDelivery.id == delivery_id)
    )
    delivery = result.scalar_one_or_none()
    
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")
    
    if not delivery.opened_at:
        delivery.opened_at = datetime.utcnow()
    
    # Update parent notification
    notification = await db.execute(
        select(Notification).where(Notification.id == delivery.notification_id)
    )
    notification = notification.scalar_one_or_none()
    
    if notification and not notification.read_at:
        notification.read_at = datetime.utcnow()
    
    await db.commit()
    
    return {"status": "tracked", "delivery_id": delivery_id, "opened_at": delivery.opened_at.isoformat()}


@router.post("/{delivery_id}/clicked")
async def track_click(
    delivery_id: str,
    url: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """Track notification click event."""
    result = await db.execute(
        select(NotificationDelivery).where(NotificationDelivery.id == delivery_id)
    )
    delivery = result.scalar_one_or_none()
    
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")
    
    if not delivery.clicked_at:
        delivery.clicked_at = datetime.utcnow()
    
    delivery.click_count += 1
    
    # Update parent notification
    notification = await db.execute(
        select(Notification).where(Notification.id == delivery.notification_id)
    )
    notification = notification.scalar_one_or_none()
    
    if notification and not notification.clicked_at:
        notification.clicked_at = datetime.utcnow()
    
    await db.commit()
    
    return {
        "status": "tracked",
        "delivery_id": delivery_id,
        "clicked_at": delivery.clicked_at.isoformat(),
        "click_count": delivery.click_count
    }


# =============================================================================
# Queue Endpoints
# =============================================================================

@router.get("/queue/items")
async def list_queue_items(
    queue_name: Optional[str] = None,
    status: str = "pending",
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List queue items."""
    query = select(NotificationQueue).where(NotificationQueue.status == status)
    
    if queue_name:
        query = query.where(NotificationQueue.queue_name == queue_name)
    
    query = query.order_by(NotificationQueue.priority, NotificationQueue.queued_at)
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    items = result.scalars().all()
    
    return [
        {
            "id": item.id,
            "notification_id": item.notification_id,
            "delivery_id": item.delivery_id,
            "queue_name": item.queue_name,
            "priority": item.priority,
            "status": item.status,
            "queued_at": item.queued_at.isoformat(),
            "visible_at": item.visible_at.isoformat(),
            "claimed_at": item.claimed_at.isoformat() if item.claimed_at else None,
            "claimed_by": item.claimed_by,
            "attempt_number": item.attempt_number
        }
        for item in items
    ]


@router.get("/queue/stats")
async def get_queue_stats(db: AsyncSession = Depends(get_db)):
    """Get queue statistics."""
    # Items by queue
    queue_query = select(
        NotificationQueue.queue_name,
        NotificationQueue.status,
        func.count(NotificationQueue.id)
    ).group_by(NotificationQueue.queue_name, NotificationQueue.status)
    
    result = await db.execute(queue_query)
    by_queue = {}
    
    for row in result.all():
        queue_name, status, count = row
        if queue_name not in by_queue:
            by_queue[queue_name] = {}
        by_queue[queue_name][status] = count
    
    # Total pending
    pending_query = select(func.count(NotificationQueue.id)).where(
        NotificationQueue.status == "pending"
    )
    result = await db.execute(pending_query)
    total_pending = result.scalar() or 0
    
    # Stale items (claimed but not completed)
    stale_cutoff = datetime.utcnow() - timedelta(minutes=5)
    stale_query = select(func.count(NotificationQueue.id)).where(
        and_(
            NotificationQueue.status == "processing",
            NotificationQueue.claimed_at < stale_cutoff
        )
    )
    result = await db.execute(stale_query)
    stale_count = result.scalar() or 0
    
    return {
        "by_queue": by_queue,
        "total_pending": total_pending,
        "stale_items": stale_count
    }


@router.post("/queue/claim")
async def claim_queue_items(
    queue_name: str,
    worker_id: str,
    count: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """Claim queue items for processing."""
    now = datetime.utcnow()
    
    # Find visible pending items
    query = select(NotificationQueue).where(
        and_(
            NotificationQueue.queue_name == queue_name,
            NotificationQueue.status == "pending",
            NotificationQueue.visible_at <= now
        )
    ).order_by(
        NotificationQueue.priority,
        NotificationQueue.queued_at
    ).limit(count)
    
    result = await db.execute(query)
    items = result.scalars().all()
    
    claimed_ids = []
    for item in items:
        item.status = "processing"
        item.claimed_at = now
        item.claimed_by = worker_id
        claimed_ids.append(item.id)
    
    await db.commit()
    
    return {
        "claimed_count": len(claimed_ids),
        "claimed_ids": claimed_ids,
        "worker_id": worker_id
    }


@router.post("/queue/{item_id}/complete")
async def complete_queue_item(
    item_id: str,
    success: bool = True,
    error: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """Mark queue item as completed."""
    result = await db.execute(
        select(NotificationQueue).where(NotificationQueue.id == item_id)
    )
    item = result.scalar_one_or_none()
    
    if not item:
        raise HTTPException(status_code=404, detail="Queue item not found")
    
    if success:
        item.status = "completed"
    else:
        # Check if we should retry
        if item.attempt_number < settings.retry_max_attempts:
            item.status = "pending"
            item.attempt_number += 1
            # Calculate backoff
            delay = settings.retry_initial_delay * (settings.retry_exponential_base ** (item.attempt_number - 1))
            item.visible_at = datetime.utcnow() + timedelta(seconds=min(delay, settings.retry_max_delay))
            item.claimed_at = None
            item.claimed_by = None
        else:
            item.status = "failed"
    
    await db.commit()
    
    return {"status": item.status, "item_id": item_id}


@router.post("/queue/{item_id}/release")
async def release_queue_item(
    item_id: str,
    visibility_delay: int = Query(0, ge=0, le=3600),
    db: AsyncSession = Depends(get_db)
):
    """Release a claimed queue item back to pending."""
    result = await db.execute(
        select(NotificationQueue).where(NotificationQueue.id == item_id)
    )
    item = result.scalar_one_or_none()
    
    if not item:
        raise HTTPException(status_code=404, detail="Queue item not found")
    
    item.status = "pending"
    item.claimed_at = None
    item.claimed_by = None
    item.visible_at = datetime.utcnow() + timedelta(seconds=visibility_delay)
    
    await db.commit()
    
    return {"status": "released", "item_id": item_id, "visible_at": item.visible_at.isoformat()}


@router.delete("/queue/{item_id}")
async def delete_queue_item(
    item_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a queue item."""
    result = await db.execute(
        select(NotificationQueue).where(NotificationQueue.id == item_id)
    )
    item = result.scalar_one_or_none()
    
    if not item:
        raise HTTPException(status_code=404, detail="Queue item not found")
    
    await db.delete(item)
    await db.commit()
    
    return {"status": "deleted", "item_id": item_id}


@router.post("/queue/purge")
async def purge_queue(
    queue_name: Optional[str] = None,
    status: str = "completed",
    older_than_hours: int = Query(24, ge=1, le=720),
    db: AsyncSession = Depends(get_db)
):
    """Purge old queue items."""
    cutoff = datetime.utcnow() - timedelta(hours=older_than_hours)
    
    query = select(func.count(NotificationQueue.id)).where(
        and_(
            NotificationQueue.status == status,
            NotificationQueue.queued_at < cutoff
        )
    )
    
    if queue_name:
        query = query.where(NotificationQueue.queue_name == queue_name)
    
    # Count before delete
    result = await db.execute(query)
    count = result.scalar() or 0
    
    # Delete
    delete_query = NotificationQueue.__table__.delete().where(
        and_(
            NotificationQueue.status == status,
            NotificationQueue.queued_at < cutoff
        )
    )
    
    if queue_name:
        delete_query = delete_query.where(NotificationQueue.queue_name == queue_name)
    
    await db.execute(delete_query)
    await db.commit()
    
    return {"purged_count": count, "status": status, "older_than_hours": older_than_hours}
