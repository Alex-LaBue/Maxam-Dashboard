"""
IQ-167 V5.0 ULTRA - Notification Service Metrics Router

Notification analytics and metrics endpoints.
"""

import uuid
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_, desc, text
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings, NOTIFICATION_CHANNELS, NOTIFICATION_TYPES
from models import Notification, NotificationDelivery, NotificationMetric

router = APIRouter(prefix="/metrics", tags=["Metrics"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class MetricRecord(BaseModel):
    """Record a custom metric."""
    metric_name: str
    metric_type: str = "gauge"
    value: float
    channel: Optional[str] = None
    notification_type: Optional[str] = None
    category: Optional[str] = None
    status: Optional[str] = None
    granularity: str = "hour"


class MetricResponse(BaseModel):
    """Metric response."""
    id: str
    metric_name: str
    metric_type: str
    value: float
    count: int
    channel: Optional[str]
    notification_type: Optional[str]
    period_start: datetime
    period_end: datetime
    
    class Config:
        from_attributes = True


# =============================================================================
# Endpoints
# =============================================================================

@router.post("/record", status_code=201)
async def record_metric(
    metric: MetricRecord,
    db: AsyncSession = Depends(get_db)
):
    """Record a custom metric."""
    now = datetime.utcnow()
    
    # Determine period based on granularity
    if metric.granularity == "minute":
        period_start = now.replace(second=0, microsecond=0)
        period_end = period_start + timedelta(minutes=1)
    elif metric.granularity == "hour":
        period_start = now.replace(minute=0, second=0, microsecond=0)
        period_end = period_start + timedelta(hours=1)
    else:  # day
        period_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        period_end = period_start + timedelta(days=1)
    
    # Check for existing metric in this period
    result = await db.execute(
        select(NotificationMetric).where(
            and_(
                NotificationMetric.metric_name == metric.metric_name,
                NotificationMetric.period_start == period_start,
                NotificationMetric.channel == metric.channel,
                NotificationMetric.notification_type == metric.notification_type
            )
        )
    )
    existing = result.scalar_one_or_none()
    
    if existing:
        # Update existing metric
        if metric.metric_type == "counter":
            existing.value += metric.value
        else:
            existing.value = metric.value
        existing.count += 1
        await db.commit()
        return {"status": "updated", "metric_id": existing.id}
    
    # Create new metric
    db_metric = NotificationMetric(
        id=str(uuid.uuid4()),
        metric_name=metric.metric_name,
        metric_type=metric.metric_type,
        value=metric.value,
        count=1,
        channel=metric.channel,
        notification_type=metric.notification_type,
        category=metric.category,
        status=metric.status,
        period_start=period_start,
        period_end=period_end,
        granularity=metric.granularity
    )
    
    db.add(db_metric)
    await db.commit()
    
    return {"status": "created", "metric_id": db_metric.id}


@router.get("", response_model=List[MetricResponse])
async def list_metrics(
    metric_name: Optional[str] = None,
    channel: Optional[str] = None,
    notification_type: Optional[str] = None,
    hours: int = Query(24, ge=1, le=720),
    granularity: str = Query("hour"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db)
):
    """List recorded metrics."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    query = select(NotificationMetric).where(
        NotificationMetric.period_start >= cutoff
    )
    
    filters = []
    
    if metric_name:
        filters.append(NotificationMetric.metric_name == metric_name)
    
    if channel:
        filters.append(NotificationMetric.channel == channel)
    
    if notification_type:
        filters.append(NotificationMetric.notification_type == notification_type)
    
    filters.append(NotificationMetric.granularity == granularity)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(NotificationMetric.period_start))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    metrics = result.scalars().all()
    
    return [MetricResponse.model_validate(m) for m in metrics]


@router.get("/names")
async def list_metric_names(db: AsyncSession = Depends(get_db)):
    """List available metric names."""
    result = await db.execute(
        select(NotificationMetric.metric_name).distinct()
    )
    names = [row[0] for row in result.all()]
    
    return {"metric_names": names}


@router.get("/summary")
async def get_metrics_summary(
    hours: int = Query(24, ge=1, le=720),
    db: AsyncSession = Depends(get_db)
):
    """Get metrics summary for the period."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    # Notifications sent
    sent_query = select(func.count(Notification.id)).where(
        and_(
            Notification.created_at >= cutoff,
            Notification.status.in_(["sent", "delivered"])
        )
    )
    result = await db.execute(sent_query)
    total_sent = result.scalar() or 0
    
    # Delivery success rate
    delivered_query = select(func.count(NotificationDelivery.id)).where(
        and_(
            NotificationDelivery.created_at >= cutoff,
            NotificationDelivery.status == "delivered"
        )
    )
    result = await db.execute(delivered_query)
    delivered = result.scalar() or 0
    
    total_delivery_query = select(func.count(NotificationDelivery.id)).where(
        NotificationDelivery.created_at >= cutoff
    )
    result = await db.execute(total_delivery_query)
    total_deliveries = result.scalar() or 0
    
    success_rate = round(delivered / total_deliveries * 100, 2) if total_deliveries > 0 else 0
    
    # By channel
    channel_query = select(
        NotificationDelivery.channel,
        func.count(NotificationDelivery.id).label("total"),
        func.sum(func.cast(NotificationDelivery.status == "delivered", Integer)).label("delivered")
    ).where(
        NotificationDelivery.created_at >= cutoff
    ).group_by(NotificationDelivery.channel)
    
    result = await db.execute(channel_query)
    by_channel = {}
    for row in result.all():
        by_channel[row[0]] = {
            "total": row[1],
            "delivered": row[2] or 0,
            "rate": round((row[2] or 0) / row[1] * 100, 2) if row[1] > 0 else 0
        }
    
    # Average delivery time
    avg_time_query = select(
        func.avg(
            func.extract('epoch', NotificationDelivery.delivered_at) -
            func.extract('epoch', NotificationDelivery.queued_at)
        )
    ).where(
        and_(
            NotificationDelivery.created_at >= cutoff,
            NotificationDelivery.status == "delivered"
        )
    )
    result = await db.execute(avg_time_query)
    avg_delivery_time = result.scalar()
    
    return {
        "period_hours": hours,
        "total_notifications_sent": total_sent,
        "total_deliveries": total_deliveries,
        "successful_deliveries": delivered,
        "success_rate": success_rate,
        "avg_delivery_time_seconds": round(avg_delivery_time, 2) if avg_delivery_time else None,
        "by_channel": by_channel
    }


# Import Integer for casting
from sqlalchemy import Integer


@router.get("/timeseries")
async def get_timeseries_metrics(
    metric_name: str = Query("notifications_sent"),
    channel: Optional[str] = None,
    hours: int = Query(24, ge=1, le=168),
    interval: str = Query("hour"),
    db: AsyncSession = Depends(get_db)
):
    """Get timeseries data for a metric."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    # Build time buckets based on interval
    if interval == "minute":
        time_format = "YYYY-MM-DD HH24:MI"
    elif interval == "hour":
        time_format = "YYYY-MM-DD HH24"
    else:  # day
        time_format = "YYYY-MM-DD"
    
    query = select(NotificationMetric).where(
        and_(
            NotificationMetric.metric_name == metric_name,
            NotificationMetric.period_start >= cutoff
        )
    )
    
    if channel:
        query = query.where(NotificationMetric.channel == channel)
    
    query = query.order_by(NotificationMetric.period_start)
    
    result = await db.execute(query)
    metrics = result.scalars().all()
    
    timeseries = [
        {
            "timestamp": m.period_start.isoformat(),
            "value": m.value,
            "count": m.count
        }
        for m in metrics
    ]
    
    return {
        "metric_name": metric_name,
        "channel": channel,
        "interval": interval,
        "data": timeseries
    }


@router.get("/delivery-rates")
async def get_delivery_rates(
    hours: int = Query(24, ge=1, le=720),
    db: AsyncSession = Depends(get_db)
):
    """Get delivery rates by channel and status."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    query = select(
        NotificationDelivery.channel,
        NotificationDelivery.status,
        func.count(NotificationDelivery.id)
    ).where(
        NotificationDelivery.created_at >= cutoff
    ).group_by(
        NotificationDelivery.channel,
        NotificationDelivery.status
    )
    
    result = await db.execute(query)
    
    rates = {}
    for row in result.all():
        channel, status, count = row
        if channel not in rates:
            rates[channel] = {}
        rates[channel][status] = count
    
    # Calculate percentages
    for channel, statuses in rates.items():
        total = sum(statuses.values())
        rates[channel]["_total"] = total
        rates[channel]["_success_rate"] = round(
            statuses.get("delivered", 0) / total * 100, 2
        ) if total > 0 else 0
    
    return {
        "period_hours": hours,
        "delivery_rates": rates
    }


@router.get("/error-rates")
async def get_error_rates(
    hours: int = Query(24, ge=1, le=720),
    db: AsyncSession = Depends(get_db)
):
    """Get error rates by channel and error code."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    query = select(
        NotificationDelivery.channel,
        NotificationDelivery.error_code,
        func.count(NotificationDelivery.id)
    ).where(
        and_(
            NotificationDelivery.created_at >= cutoff,
            NotificationDelivery.status == "failed"
        )
    ).group_by(
        NotificationDelivery.channel,
        NotificationDelivery.error_code
    )
    
    result = await db.execute(query)
    
    errors = {}
    for row in result.all():
        channel, error_code, count = row
        if channel not in errors:
            errors[channel] = {}
        errors[channel][error_code or "unknown"] = count
    
    return {
        "period_hours": hours,
        "error_rates": errors
    }


@router.get("/throughput")
async def get_throughput(
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
):
    """Get notification throughput over time."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    # Notifications per hour
    query = text("""
        SELECT 
            date_trunc('hour', created_at) as hour,
            count(*) as count
        FROM notifications
        WHERE created_at >= :cutoff
        GROUP BY date_trunc('hour', created_at)
        ORDER BY hour
    """)
    
    result = await db.execute(query, {"cutoff": cutoff})
    
    throughput = [
        {
            "hour": row[0].isoformat() if row[0] else None,
            "count": row[1]
        }
        for row in result.all()
    ]
    
    # Calculate stats
    counts = [t["count"] for t in throughput]
    
    return {
        "period_hours": hours,
        "throughput": throughput,
        "stats": {
            "total": sum(counts) if counts else 0,
            "avg_per_hour": round(sum(counts) / len(counts), 2) if counts else 0,
            "max_per_hour": max(counts) if counts else 0,
            "min_per_hour": min(counts) if counts else 0
        }
    }


@router.get("/latency")
async def get_latency_metrics(
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
):
    """Get delivery latency metrics."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    # Average latency by channel
    query = select(
        NotificationDelivery.channel,
        func.avg(
            func.extract('epoch', NotificationDelivery.delivered_at) -
            func.extract('epoch', NotificationDelivery.queued_at)
        ).label("avg_latency"),
        func.min(
            func.extract('epoch', NotificationDelivery.delivered_at) -
            func.extract('epoch', NotificationDelivery.queued_at)
        ).label("min_latency"),
        func.max(
            func.extract('epoch', NotificationDelivery.delivered_at) -
            func.extract('epoch', NotificationDelivery.queued_at)
        ).label("max_latency"),
        func.count(NotificationDelivery.id).label("count")
    ).where(
        and_(
            NotificationDelivery.created_at >= cutoff,
            NotificationDelivery.status == "delivered",
            NotificationDelivery.delivered_at.isnot(None)
        )
    ).group_by(NotificationDelivery.channel)
    
    result = await db.execute(query)
    
    latency = {}
    for row in result.all():
        latency[row[0]] = {
            "avg_seconds": round(row[1], 3) if row[1] else None,
            "min_seconds": round(row[2], 3) if row[2] else None,
            "max_seconds": round(row[3], 3) if row[3] else None,
            "sample_size": row[4]
        }
    
    return {
        "period_hours": hours,
        "latency_by_channel": latency
    }


@router.get("/system")
async def get_system_metrics(db: AsyncSession = Depends(get_db)):
    """Get system-level metrics."""
    # Pending notifications
    pending_query = select(func.count(Notification.id)).where(
        Notification.status == "pending"
    )
    result = await db.execute(pending_query)
    pending = result.scalar() or 0
    
    # Queue depth
    from models import NotificationQueue
    queue_query = select(
        NotificationQueue.queue_name,
        func.count(NotificationQueue.id)
    ).where(
        NotificationQueue.status == "pending"
    ).group_by(NotificationQueue.queue_name)
    
    result = await db.execute(queue_query)
    queue_depth = {row[0]: row[1] for row in result.all()}
    
    # Active webhooks
    from models import WebhookEndpoint
    webhook_query = select(func.count(WebhookEndpoint.id)).where(
        WebhookEndpoint.is_enabled == True
    )
    result = await db.execute(webhook_query)
    active_webhooks = result.scalar() or 0
    
    # Template count
    from models import NotificationTemplate
    template_query = select(func.count(NotificationTemplate.id)).where(
        NotificationTemplate.is_active == True
    )
    result = await db.execute(template_query)
    active_templates = result.scalar() or 0
    
    return {
        "pending_notifications": pending,
        "queue_depth": queue_depth,
        "total_queue_depth": sum(queue_depth.values()),
        "active_webhooks": active_webhooks,
        "active_templates": active_templates,
        "timestamp": datetime.utcnow().isoformat()
    }
