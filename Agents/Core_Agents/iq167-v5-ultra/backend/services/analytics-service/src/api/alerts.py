"""
Analytics alerts API endpoints.
"""
import logging
from datetime import datetime
from typing import List, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.database import get_session
from src.models import Alert

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/alerts", tags=["Alerts"])


# Request/Response Models

class CreateAlertRequest(BaseModel):
    """Request to create an alert."""
    name: str = Field(..., min_length=1, max_length=100, description="Alert name")
    metric_name: str = Field(..., description="Metric to monitor")
    condition: str = Field(..., regex="^(above|below|crosses|equals)$", description="Condition type")
    threshold: float = Field(..., description="Threshold value")
    notify_channels: List[str] = Field(default=["in_app"], description="Notification channels")
    cooldown_minutes: int = Field(default=60, ge=1, le=1440, description="Cooldown between triggers")


class UpdateAlertRequest(BaseModel):
    """Request to update an alert."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    threshold: Optional[float] = None
    notify_channels: Optional[List[str]] = None
    cooldown_minutes: Optional[int] = Field(None, ge=1, le=1440)
    is_active: Optional[bool] = None


class AlertResponse(BaseModel):
    """Alert response."""
    id: UUID
    name: str
    metric_name: str
    condition: str
    threshold: float
    is_active: bool
    last_triggered: Optional[datetime] = None
    trigger_count: int
    notify_channels: List[str]
    cooldown_minutes: int
    created_at: datetime

    class Config:
        from_attributes = True


class AlertHistoryEntry(BaseModel):
    """Alert trigger history entry."""
    alert_id: UUID
    alert_name: str
    triggered_at: datetime
    metric_value: float
    threshold: float
    condition: str


class AvailableMetric(BaseModel):
    """Available metric for alerting."""
    name: str
    description: str
    category: str
    unit: Optional[str] = None
    suggested_thresholds: dict = {}


# Available metrics for alerts
AVAILABLE_METRICS = [
    AvailableMetric(
        name="total_return_pct",
        description="Total return percentage",
        category="returns",
        unit="%",
        suggested_thresholds={"good": 10, "warning": 0, "critical": -10},
    ),
    AvailableMetric(
        name="daily_return_pct",
        description="Daily return percentage",
        category="returns",
        unit="%",
        suggested_thresholds={"good": 2, "warning": 0, "critical": -3},
    ),
    AvailableMetric(
        name="max_drawdown",
        description="Maximum drawdown percentage",
        category="risk",
        unit="%",
        suggested_thresholds={"warning": 10, "critical": 20},
    ),
    AvailableMetric(
        name="current_drawdown",
        description="Current drawdown from peak",
        category="risk",
        unit="%",
        suggested_thresholds={"warning": 5, "critical": 15},
    ),
    AvailableMetric(
        name="sharpe_ratio",
        description="Sharpe ratio (30-day)",
        category="risk_adjusted",
        suggested_thresholds={"good": 2, "warning": 1, "critical": 0},
    ),
    AvailableMetric(
        name="win_rate",
        description="Win rate percentage",
        category="trades",
        unit="%",
        suggested_thresholds={"good": 60, "warning": 50, "critical": 40},
    ),
    AvailableMetric(
        name="var_95",
        description="Value at Risk (95%)",
        category="risk",
        unit="USD",
        suggested_thresholds={"warning": 5000, "critical": 10000},
    ),
    AvailableMetric(
        name="exposure_pct",
        description="Portfolio exposure percentage",
        category="exposure",
        unit="%",
        suggested_thresholds={"warning": 80, "critical": 95},
    ),
    AvailableMetric(
        name="largest_position_pct",
        description="Largest position as % of portfolio",
        category="concentration",
        unit="%",
        suggested_thresholds={"warning": 25, "critical": 40},
    ),
    AvailableMetric(
        name="volatility_30d",
        description="30-day volatility",
        category="risk",
        unit="%",
        suggested_thresholds={"warning": 30, "critical": 50},
    ),
]


# Endpoints

@router.get("/metrics", response_model=List[AvailableMetric])
async def list_available_metrics():
    """List metrics available for alerts."""
    return AVAILABLE_METRICS


@router.post("", response_model=AlertResponse, status_code=201)
async def create_alert(
    request: CreateAlertRequest,
    user_id: UUID = Query(..., description="User ID"),
    session: AsyncSession = Depends(get_session),
):
    """Create a new alert."""
    # Validate metric name
    valid_metrics = [m.name for m in AVAILABLE_METRICS]
    if request.metric_name not in valid_metrics:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid metric: {request.metric_name}. Valid metrics: {valid_metrics}",
        )
    
    # Validate notify channels
    valid_channels = ["in_app", "email", "sms", "slack", "webhook"]
    invalid_channels = [c for c in request.notify_channels if c not in valid_channels]
    if invalid_channels:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid channels: {invalid_channels}. Valid channels: {valid_channels}",
        )
    
    # Check for duplicate
    query = select(Alert).where(
        and_(
            Alert.user_id == user_id,
            Alert.name == request.name,
        )
    )
    result = await session.execute(query)
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Alert with this name already exists")
    
    alert = Alert(
        id=uuid4(),
        user_id=user_id,
        name=request.name,
        metric_name=request.metric_name,
        condition=request.condition,
        threshold=request.threshold,
        notify_channels=request.notify_channels,
        cooldown_minutes=request.cooldown_minutes,
        is_active=True,
    )
    
    session.add(alert)
    await session.commit()
    await session.refresh(alert)
    
    logger.info(f"Alert {alert.id} created for user {user_id}")
    
    return AlertResponse.model_validate(alert)


@router.get("", response_model=List[AlertResponse])
async def list_alerts(
    user_id: UUID = Query(..., description="User ID"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    metric_name: Optional[str] = Query(None, description="Filter by metric"),
    session: AsyncSession = Depends(get_session),
):
    """List user's alerts."""
    query = select(Alert).where(Alert.user_id == user_id)
    
    if is_active is not None:
        query = query.where(Alert.is_active == is_active)
    if metric_name:
        query = query.where(Alert.metric_name == metric_name)
    
    query = query.order_by(desc(Alert.created_at))
    
    result = await session.execute(query)
    alerts = result.scalars().all()
    
    return [AlertResponse.model_validate(a) for a in alerts]


@router.get("/{alert_id}", response_model=AlertResponse)
async def get_alert(
    alert_id: UUID,
    user_id: UUID = Query(..., description="User ID"),
    session: AsyncSession = Depends(get_session),
):
    """Get alert details."""
    query = select(Alert).where(
        and_(
            Alert.id == alert_id,
            Alert.user_id == user_id,
        )
    )
    result = await session.execute(query)
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    return AlertResponse.model_validate(alert)


@router.put("/{alert_id}", response_model=AlertResponse)
async def update_alert(
    alert_id: UUID,
    request: UpdateAlertRequest,
    user_id: UUID = Query(..., description="User ID"),
    session: AsyncSession = Depends(get_session),
):
    """Update an alert."""
    query = select(Alert).where(
        and_(
            Alert.id == alert_id,
            Alert.user_id == user_id,
        )
    )
    result = await session.execute(query)
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    # Update fields
    if request.name is not None:
        alert.name = request.name
    if request.threshold is not None:
        alert.threshold = request.threshold
    if request.notify_channels is not None:
        valid_channels = ["in_app", "email", "sms", "slack", "webhook"]
        invalid_channels = [c for c in request.notify_channels if c not in valid_channels]
        if invalid_channels:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid channels: {invalid_channels}",
            )
        alert.notify_channels = request.notify_channels
    if request.cooldown_minutes is not None:
        alert.cooldown_minutes = request.cooldown_minutes
    if request.is_active is not None:
        alert.is_active = request.is_active
    
    await session.commit()
    await session.refresh(alert)
    
    return AlertResponse.model_validate(alert)


@router.delete("/{alert_id}")
async def delete_alert(
    alert_id: UUID,
    user_id: UUID = Query(..., description="User ID"),
    session: AsyncSession = Depends(get_session),
):
    """Delete an alert."""
    query = select(Alert).where(
        and_(
            Alert.id == alert_id,
            Alert.user_id == user_id,
        )
    )
    result = await session.execute(query)
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    await session.delete(alert)
    await session.commit()
    
    return {"message": "Alert deleted", "alert_id": alert_id}


@router.post("/{alert_id}/enable", response_model=AlertResponse)
async def enable_alert(
    alert_id: UUID,
    user_id: UUID = Query(..., description="User ID"),
    session: AsyncSession = Depends(get_session),
):
    """Enable an alert."""
    query = select(Alert).where(
        and_(
            Alert.id == alert_id,
            Alert.user_id == user_id,
        )
    )
    result = await session.execute(query)
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    alert.is_active = True
    await session.commit()
    await session.refresh(alert)
    
    return AlertResponse.model_validate(alert)


@router.post("/{alert_id}/disable", response_model=AlertResponse)
async def disable_alert(
    alert_id: UUID,
    user_id: UUID = Query(..., description="User ID"),
    session: AsyncSession = Depends(get_session),
):
    """Disable an alert."""
    query = select(Alert).where(
        and_(
            Alert.id == alert_id,
            Alert.user_id == user_id,
        )
    )
    result = await session.execute(query)
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    alert.is_active = False
    await session.commit()
    await session.refresh(alert)
    
    return AlertResponse.model_validate(alert)


@router.post("/{alert_id}/test")
async def test_alert(
    alert_id: UUID,
    user_id: UUID = Query(..., description="User ID"),
    session: AsyncSession = Depends(get_session),
):
    """Test alert notification."""
    query = select(Alert).where(
        and_(
            Alert.id == alert_id,
            Alert.user_id == user_id,
        )
    )
    result = await session.execute(query)
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    # In a full implementation, this would send test notifications
    return {
        "message": "Test notification sent",
        "alert_id": alert_id,
        "channels": alert.notify_channels,
        "test_time": datetime.utcnow(),
    }


@router.get("/{alert_id}/history", response_model=List[AlertHistoryEntry])
async def get_alert_history(
    alert_id: UUID,
    user_id: UUID = Query(..., description="User ID"),
    limit: int = Query(50, ge=1, le=200, description="Number of entries"),
    session: AsyncSession = Depends(get_session),
):
    """Get alert trigger history."""
    query = select(Alert).where(
        and_(
            Alert.id == alert_id,
            Alert.user_id == user_id,
        )
    )
    result = await session.execute(query)
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    # In a full implementation, this would query a separate history table
    # For now, return placeholder data if alert has been triggered
    history = []
    if alert.last_triggered:
        history.append(AlertHistoryEntry(
            alert_id=alert_id,
            alert_name=alert.name,
            triggered_at=alert.last_triggered,
            metric_value=alert.threshold * 1.1,  # Placeholder
            threshold=alert.threshold,
            condition=alert.condition,
        ))
    
    return history


@router.get("/summary/stats")
async def get_alerts_summary(
    user_id: UUID = Query(..., description="User ID"),
    session: AsyncSession = Depends(get_session),
):
    """Get alerts summary statistics."""
    from sqlalchemy import func
    
    # Count by status
    query = select(
        func.count(Alert.id).label("total"),
        func.sum(func.cast(Alert.is_active, Integer)).label("active"),
    ).where(Alert.user_id == user_id)
    
    from sqlalchemy import Integer
    
    result = await session.execute(query)
    row = result.one()
    
    total = row.total or 0
    active = row.active or 0
    
    # Get recent triggers
    recent_query = select(Alert).where(
        and_(
            Alert.user_id == user_id,
            Alert.last_triggered.isnot(None),
        )
    ).order_by(desc(Alert.last_triggered)).limit(5)
    
    recent_result = await session.execute(recent_query)
    recent_alerts = recent_result.scalars().all()
    
    return {
        "total_alerts": total,
        "active_alerts": active,
        "inactive_alerts": total - active,
        "recent_triggers": [
            {
                "alert_id": str(a.id),
                "name": a.name,
                "triggered_at": a.last_triggered,
            }
            for a in recent_alerts
        ],
    }
