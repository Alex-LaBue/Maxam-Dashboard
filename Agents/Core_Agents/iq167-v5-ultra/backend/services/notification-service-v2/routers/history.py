"""
IQ-167 V5.0 ULTRA - Notification Service History Router

Notification history and analytics endpoints.
"""

import uuid
import secrets
from datetime import datetime, timedelta, date
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_, or_, desc, text
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings, NOTIFICATION_TYPES, NOTIFICATION_CATEGORIES, NOTIFICATION_CHANNELS
from models import Notification, NotificationDelivery, UnsubscribeToken

router = APIRouter(prefix="/history", tags=["History"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class NotificationHistoryItem(BaseModel):
    """Notification history item."""
    id: str
    notification_type: str
    category: str
    title: str
    channels: List[str]
    primary_channel: str
    priority: str
    status: str
    sent_at: Optional[datetime]
    delivered_at: Optional[datetime]
    read_at: Optional[datetime]
    created_at: datetime
    
    class Config:
        from_attributes = True


class HistoryFilter(BaseModel):
    """History filter options."""
    user_id: Optional[str] = None
    notification_types: Optional[List[str]] = None
    categories: Optional[List[str]] = None
    channels: Optional[List[str]] = None
    statuses: Optional[List[str]] = None
    priorities: Optional[List[str]] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    search: Optional[str] = None


class TimeSeriesPoint(BaseModel):
    """Time series data point."""
    timestamp: datetime
    count: int
    delivered: int
    failed: int


# =============================================================================
# Endpoints
# =============================================================================

@router.get("/user/{user_id}")
async def get_user_notification_history(
    user_id: str,
    days: int = Query(30, ge=1, le=90),
    notification_type: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    channel: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """Get notification history for a user."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    query = select(Notification).where(
        and_(
            Notification.user_id == user_id,
            Notification.created_at >= cutoff
        )
    )
    
    filters = []
    
    if notification_type:
        filters.append(Notification.notification_type == notification_type)
    
    if category:
        filters.append(Notification.category == category)
    
    if status:
        filters.append(Notification.status == status)
    
    if channel:
        filters.append(Notification.primary_channel == channel)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(Notification.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    notifications = result.scalars().all()
    
    return {
        "user_id": user_id,
        "period_days": days,
        "total_returned": len(notifications),
        "notifications": [
            {
                "id": n.id,
                "notification_type": n.notification_type,
                "category": n.category,
                "title": n.title,
                "body": n.body[:200] + "..." if len(n.body) > 200 else n.body,
                "channels": n.channels,
                "primary_channel": n.primary_channel,
                "priority": n.priority,
                "status": n.status,
                "sent_at": n.sent_at.isoformat() if n.sent_at else None,
                "delivered_at": n.delivered_at.isoformat() if n.delivered_at else None,
                "read_at": n.read_at.isoformat() if n.read_at else None,
                "created_at": n.created_at.isoformat()
            }
            for n in notifications
        ]
    }


@router.get("/user/{user_id}/summary")
async def get_user_notification_summary(
    user_id: str,
    days: int = Query(30, ge=1, le=90),
    db: AsyncSession = Depends(get_db)
):
    """Get notification summary for a user."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    # Total count
    total_query = select(func.count(Notification.id)).where(
        and_(
            Notification.user_id == user_id,
            Notification.created_at >= cutoff
        )
    )
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # By status
    status_query = select(
        Notification.status,
        func.count(Notification.id)
    ).where(
        and_(
            Notification.user_id == user_id,
            Notification.created_at >= cutoff
        )
    ).group_by(Notification.status)
    
    result = await db.execute(status_query)
    by_status = {row[0]: row[1] for row in result.all()}
    
    # By category
    category_query = select(
        Notification.category,
        func.count(Notification.id)
    ).where(
        and_(
            Notification.user_id == user_id,
            Notification.created_at >= cutoff
        )
    ).group_by(Notification.category)
    
    result = await db.execute(category_query)
    by_category = {row[0]: row[1] for row in result.all()}
    
    # By channel
    channel_query = select(
        Notification.primary_channel,
        func.count(Notification.id)
    ).where(
        and_(
            Notification.user_id == user_id,
            Notification.created_at >= cutoff
        )
    ).group_by(Notification.primary_channel)
    
    result = await db.execute(channel_query)
    by_channel = {row[0]: row[1] for row in result.all()}
    
    # Unread count
    unread_query = select(func.count(Notification.id)).where(
        and_(
            Notification.user_id == user_id,
            Notification.created_at >= cutoff,
            Notification.read_at.is_(None),
            Notification.status == "delivered"
        )
    )
    result = await db.execute(unread_query)
    unread = result.scalar() or 0
    
    return {
        "user_id": user_id,
        "period_days": days,
        "total_notifications": total,
        "unread_count": unread,
        "by_status": by_status,
        "by_category": by_category,
        "by_channel": by_channel
    }


@router.post("/user/{user_id}/mark-read")
async def mark_notifications_read(
    user_id: str,
    notification_ids: Optional[List[str]] = None,
    all_notifications: bool = False,
    db: AsyncSession = Depends(get_db)
):
    """Mark notifications as read for a user."""
    now = datetime.utcnow()
    
    if all_notifications:
        # Mark all unread notifications as read
        query = select(Notification).where(
            and_(
                Notification.user_id == user_id,
                Notification.read_at.is_(None),
                Notification.status == "delivered"
            )
        )
        result = await db.execute(query)
        notifications = result.scalars().all()
        
        for n in notifications:
            n.read_at = now
        
        count = len(notifications)
    elif notification_ids:
        query = select(Notification).where(
            and_(
                Notification.user_id == user_id,
                Notification.id.in_(notification_ids),
                Notification.read_at.is_(None)
            )
        )
        result = await db.execute(query)
        notifications = result.scalars().all()
        
        for n in notifications:
            n.read_at = now
        
        count = len(notifications)
    else:
        raise HTTPException(status_code=400, detail="Provide notification_ids or set all_notifications=true")
    
    await db.commit()
    
    return {"marked_read": count}


@router.get("/timeseries")
async def get_notification_timeseries(
    days: int = Query(7, ge=1, le=90),
    granularity: str = Query("hour", pattern="^(hour|day)$"),
    notification_type: Optional[str] = None,
    category: Optional[str] = None,
    channel: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """Get notification time series data."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    if granularity == "hour":
        time_bucket = func.date_trunc('hour', Notification.created_at)
    else:
        time_bucket = func.date_trunc('day', Notification.created_at)
    
    query = select(
        time_bucket.label('bucket'),
        func.count(Notification.id).label('total'),
        func.count(Notification.id).filter(Notification.status == 'delivered').label('delivered'),
        func.count(Notification.id).filter(Notification.status == 'failed').label('failed')
    ).where(Notification.created_at >= cutoff)
    
    filters = []
    
    if notification_type:
        filters.append(Notification.notification_type == notification_type)
    
    if category:
        filters.append(Notification.category == category)
    
    if channel:
        filters.append(Notification.primary_channel == channel)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.group_by('bucket').order_by('bucket')
    
    result = await db.execute(query)
    rows = result.all()
    
    return {
        "period_days": days,
        "granularity": granularity,
        "data": [
            {
                "timestamp": row[0].isoformat(),
                "total": row[1],
                "delivered": row[2],
                "failed": row[3]
            }
            for row in rows
        ]
    }


@router.get("/top-notifications")
async def get_top_notifications(
    days: int = Query(7, ge=1, le=90),
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db)
):
    """Get most frequent notification types."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    query = select(
        Notification.notification_type,
        func.count(Notification.id).label('count')
    ).where(
        Notification.created_at >= cutoff
    ).group_by(
        Notification.notification_type
    ).order_by(desc('count')).limit(limit)
    
    result = await db.execute(query)
    rows = result.all()
    
    return {
        "period_days": days,
        "top_notifications": [
            {
                "notification_type": row[0],
                "count": row[1],
                "config": NOTIFICATION_TYPES.get(row[0], {})
            }
            for row in rows
        ]
    }


@router.post("/unsubscribe/token")
async def generate_unsubscribe_token(
    user_id: str,
    notification_type: Optional[str] = None,
    category: Optional[str] = None,
    channel: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """Generate an unsubscribe token for email links."""
    token = secrets.token_urlsafe(32)
    expires_at = datetime.utcnow() + timedelta(days=30)
    
    db_token = UnsubscribeToken(
        id=str(uuid.uuid4()),
        token=token,
        user_id=user_id,
        notification_type=notification_type,
        category=category,
        channel=channel,
        expires_at=expires_at
    )
    
    db.add(db_token)
    await db.commit()
    
    return {
        "token": token,
        "expires_at": expires_at.isoformat(),
        "unsubscribe_url": f"/history/unsubscribe/{token}"
    }


@router.get("/unsubscribe/{token}")
async def validate_unsubscribe_token(
    token: str,
    db: AsyncSession = Depends(get_db)
):
    """Validate an unsubscribe token."""
    result = await db.execute(
        select(UnsubscribeToken).where(UnsubscribeToken.token == token)
    )
    db_token = result.scalar_one_or_none()
    
    if not db_token:
        raise HTTPException(status_code=404, detail="Token not found")
    
    if db_token.is_used:
        raise HTTPException(status_code=400, detail="Token already used")
    
    if db_token.expires_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="Token expired")
    
    return {
        "valid": True,
        "user_id": db_token.user_id,
        "notification_type": db_token.notification_type,
        "category": db_token.category,
        "channel": db_token.channel
    }


@router.post("/unsubscribe/{token}")
async def process_unsubscribe(
    token: str,
    db: AsyncSession = Depends(get_db)
):
    """Process an unsubscribe request."""
    from models import UserSubscription
    
    result = await db.execute(
        select(UnsubscribeToken).where(UnsubscribeToken.token == token)
    )
    db_token = result.scalar_one_or_none()
    
    if not db_token:
        raise HTTPException(status_code=404, detail="Token not found")
    
    if db_token.is_used:
        raise HTTPException(status_code=400, detail="Token already used")
    
    if db_token.expires_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="Token expired")
    
    # Find and disable matching subscriptions
    query = select(UserSubscription).where(UserSubscription.user_id == db_token.user_id)
    
    if db_token.notification_type:
        query = query.where(
            or_(
                UserSubscription.notification_type == db_token.notification_type,
                UserSubscription.notification_type.is_(None)
            )
        )
    
    if db_token.category:
        query = query.where(
            or_(
                UserSubscription.category == db_token.category,
                UserSubscription.category.is_(None)
            )
        )
    
    if db_token.channel:
        query = query.where(UserSubscription.channel == db_token.channel)
    
    result = await db.execute(query)
    subscriptions = result.scalars().all()
    
    disabled_count = 0
    for sub in subscriptions:
        sub.is_enabled = False
        disabled_count += 1
    
    # Mark token as used
    db_token.is_used = True
    db_token.used_at = datetime.utcnow()
    
    await db.commit()
    
    return {
        "unsubscribed": True,
        "disabled_subscriptions": disabled_count
    }


@router.delete("/cleanup")
async def cleanup_old_history(
    older_than_days: int = Query(90, ge=30, le=365),
    dry_run: bool = Query(True),
    db: AsyncSession = Depends(get_db)
):
    """Cleanup old notification history."""
    cutoff = datetime.utcnow() - timedelta(days=older_than_days)
    
    # Count notifications to delete
    count_query = select(func.count(Notification.id)).where(
        Notification.created_at < cutoff
    )
    result = await db.execute(count_query)
    count = result.scalar() or 0
    
    if not dry_run:
        # Delete old notifications (cascade will delete deliveries)
        delete_query = Notification.__table__.delete().where(
            Notification.created_at < cutoff
        )
        await db.execute(delete_query)
        
        # Delete old unsubscribe tokens
        token_delete = UnsubscribeToken.__table__.delete().where(
            UnsubscribeToken.expires_at < datetime.utcnow()
        )
        await db.execute(token_delete)
        
        await db.commit()
    
    return {
        "older_than_days": older_than_days,
        "notifications_to_delete": count,
        "dry_run": dry_run,
        "deleted": not dry_run
    }
