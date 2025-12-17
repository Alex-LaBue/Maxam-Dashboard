"""
IQ-167 V5.0 ULTRA - Model Registry Service
Alerts Router - Model monitoring alerts and notifications.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func, update

from database import get_db
from models import Model, ModelVersion, ModelAlert, AlertRule

router = APIRouter(prefix="/alerts", tags=["Model Alerts"])


# ================================================================
# Request/Response Schemas
# ================================================================

class AlertRuleCreate(BaseModel):
    """Alert rule creation request."""
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    model_id: Optional[UUID] = None
    version_id: Optional[UUID] = None
    metric_name: str
    condition: str = Field(..., description="gt, lt, gte, lte, eq, neq")
    threshold: float
    window_minutes: int = Field(default=5, ge=1, le=60)
    severity: str = Field(default="medium", description="low, medium, high, critical")
    notification_channels: List[str] = Field(default_factory=list)
    is_enabled: bool = Field(default=True)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class AlertRuleUpdate(BaseModel):
    """Alert rule update request."""
    description: Optional[str] = None
    threshold: Optional[float] = None
    window_minutes: Optional[int] = None
    severity: Optional[str] = None
    notification_channels: Optional[List[str]] = None
    is_enabled: Optional[bool] = None


class AlertRuleResponse(BaseModel):
    """Alert rule response."""
    id: UUID
    name: str
    description: Optional[str]
    model_id: Optional[UUID]
    version_id: Optional[UUID]
    metric_name: str
    condition: str
    threshold: float
    window_minutes: int
    severity: str
    notification_channels: List[str]
    is_enabled: bool
    last_triggered_at: Optional[datetime]
    trigger_count: int
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AlertResponse(BaseModel):
    """Alert instance response."""
    id: UUID
    rule_id: UUID
    rule_name: str
    model_id: Optional[UUID]
    version_id: Optional[UUID]
    metric_name: str
    metric_value: float
    threshold: float
    condition: str
    severity: str
    status: str
    message: str
    triggered_at: datetime
    acknowledged_at: Optional[datetime]
    resolved_at: Optional[datetime]
    acknowledged_by: Optional[str]
    metadata: Dict[str, Any]

    class Config:
        from_attributes = True


class AlertAcknowledge(BaseModel):
    """Alert acknowledgement request."""
    acknowledged_by: str
    comment: Optional[str] = None


# ================================================================
# Alert Rules
# ================================================================

@router.post("/rules", response_model=AlertRuleResponse, status_code=201)
async def create_alert_rule(
    data: AlertRuleCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create an alert rule."""
    # Validate condition
    valid_conditions = ["gt", "lt", "gte", "lte", "eq", "neq"]
    if data.condition not in valid_conditions:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid condition: {data.condition}. Valid: {valid_conditions}"
        )
    
    # Validate severity
    valid_severities = ["low", "medium", "high", "critical"]
    if data.severity not in valid_severities:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid severity: {data.severity}. Valid: {valid_severities}"
        )
    
    rule = AlertRule(
        id=uuid4(),
        name=data.name,
        description=data.description,
        model_id=data.model_id,
        version_id=data.version_id,
        metric_name=data.metric_name,
        condition=data.condition,
        threshold=data.threshold,
        window_minutes=data.window_minutes,
        severity=data.severity,
        notification_channels=data.notification_channels,
        is_enabled=data.is_enabled,
        trigger_count=0,
        metadata=data.metadata,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    
    return AlertRuleResponse(
        id=rule.id,
        name=rule.name,
        description=rule.description,
        model_id=rule.model_id,
        version_id=rule.version_id,
        metric_name=rule.metric_name,
        condition=rule.condition,
        threshold=rule.threshold,
        window_minutes=rule.window_minutes,
        severity=rule.severity,
        notification_channels=rule.notification_channels or [],
        is_enabled=rule.is_enabled,
        last_triggered_at=rule.last_triggered_at,
        trigger_count=rule.trigger_count,
        metadata=rule.metadata or {},
        created_at=rule.created_at,
        updated_at=rule.updated_at
    )


@router.get("/rules", response_model=List[AlertRuleResponse])
async def list_alert_rules(
    model_id: Optional[UUID] = Query(None),
    version_id: Optional[UUID] = Query(None),
    severity: Optional[str] = Query(None),
    is_enabled: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List alert rules."""
    query = select(AlertRule)
    
    if model_id:
        query = query.where(AlertRule.model_id == model_id)
    if version_id:
        query = query.where(AlertRule.version_id == version_id)
    if severity:
        query = query.where(AlertRule.severity == severity)
    if is_enabled is not None:
        query = query.where(AlertRule.is_enabled == is_enabled)
    
    query = query.order_by(AlertRule.name)
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    rules = result.scalars().all()
    
    return [
        AlertRuleResponse(
            id=r.id,
            name=r.name,
            description=r.description,
            model_id=r.model_id,
            version_id=r.version_id,
            metric_name=r.metric_name,
            condition=r.condition,
            threshold=r.threshold,
            window_minutes=r.window_minutes,
            severity=r.severity,
            notification_channels=r.notification_channels or [],
            is_enabled=r.is_enabled,
            last_triggered_at=r.last_triggered_at,
            trigger_count=r.trigger_count,
            metadata=r.metadata or {},
            created_at=r.created_at,
            updated_at=r.updated_at
        )
        for r in rules
    ]


@router.get("/rules/{rule_id}", response_model=AlertRuleResponse)
async def get_alert_rule(
    rule_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get alert rule by ID."""
    result = await db.execute(
        select(AlertRule).where(AlertRule.id == rule_id)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    
    return AlertRuleResponse(
        id=rule.id,
        name=rule.name,
        description=rule.description,
        model_id=rule.model_id,
        version_id=rule.version_id,
        metric_name=rule.metric_name,
        condition=rule.condition,
        threshold=rule.threshold,
        window_minutes=rule.window_minutes,
        severity=rule.severity,
        notification_channels=rule.notification_channels or [],
        is_enabled=rule.is_enabled,
        last_triggered_at=rule.last_triggered_at,
        trigger_count=rule.trigger_count,
        metadata=rule.metadata or {},
        created_at=rule.created_at,
        updated_at=rule.updated_at
    )


@router.put("/rules/{rule_id}", response_model=AlertRuleResponse)
async def update_alert_rule(
    rule_id: UUID = Path(...),
    data: AlertRuleUpdate = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Update alert rule."""
    result = await db.execute(
        select(AlertRule).where(AlertRule.id == rule_id)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(rule, key, value)
    
    rule.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(rule)
    
    return AlertRuleResponse(
        id=rule.id,
        name=rule.name,
        description=rule.description,
        model_id=rule.model_id,
        version_id=rule.version_id,
        metric_name=rule.metric_name,
        condition=rule.condition,
        threshold=rule.threshold,
        window_minutes=rule.window_minutes,
        severity=rule.severity,
        notification_channels=rule.notification_channels or [],
        is_enabled=rule.is_enabled,
        last_triggered_at=rule.last_triggered_at,
        trigger_count=rule.trigger_count,
        metadata=rule.metadata or {},
        created_at=rule.created_at,
        updated_at=rule.updated_at
    )


@router.delete("/rules/{rule_id}")
async def delete_alert_rule(
    rule_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Delete alert rule."""
    result = await db.execute(
        select(AlertRule).where(AlertRule.id == rule_id)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    
    await db.delete(rule)
    await db.commit()
    
    return {"message": f"Alert rule {rule_id} deleted"}


@router.post("/rules/{rule_id}/enable")
async def enable_alert_rule(
    rule_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Enable an alert rule."""
    result = await db.execute(
        select(AlertRule).where(AlertRule.id == rule_id)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    
    rule.is_enabled = True
    rule.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"rule_id": str(rule_id), "is_enabled": True}


@router.post("/rules/{rule_id}/disable")
async def disable_alert_rule(
    rule_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Disable an alert rule."""
    result = await db.execute(
        select(AlertRule).where(AlertRule.id == rule_id)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    
    rule.is_enabled = False
    rule.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"rule_id": str(rule_id), "is_enabled": False}


# ================================================================
# Alert Instances
# ================================================================

@router.get("", response_model=List[AlertResponse])
async def list_alerts(
    model_id: Optional[UUID] = Query(None),
    version_id: Optional[UUID] = Query(None),
    severity: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    hours: int = Query(24, ge=1, le=168),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List alerts."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    query = select(ModelAlert).where(ModelAlert.triggered_at >= cutoff)
    
    if model_id:
        query = query.where(ModelAlert.model_id == model_id)
    if version_id:
        query = query.where(ModelAlert.version_id == version_id)
    if severity:
        query = query.where(ModelAlert.severity == severity)
    if status:
        query = query.where(ModelAlert.status == status)
    
    query = query.order_by(ModelAlert.triggered_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    alerts = result.scalars().all()
    
    return [
        AlertResponse(
            id=a.id,
            rule_id=a.rule_id,
            rule_name=a.rule_name or "",
            model_id=a.model_id,
            version_id=a.version_id,
            metric_name=a.metric_name,
            metric_value=a.metric_value,
            threshold=a.threshold,
            condition=a.condition,
            severity=a.severity,
            status=a.status,
            message=a.message or "",
            triggered_at=a.triggered_at,
            acknowledged_at=a.acknowledged_at,
            resolved_at=a.resolved_at,
            acknowledged_by=a.acknowledged_by,
            metadata=a.metadata or {}
        )
        for a in alerts
    ]


@router.get("/{alert_id}", response_model=AlertResponse)
async def get_alert(
    alert_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get alert by ID."""
    result = await db.execute(
        select(ModelAlert).where(ModelAlert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    return AlertResponse(
        id=alert.id,
        rule_id=alert.rule_id,
        rule_name=alert.rule_name or "",
        model_id=alert.model_id,
        version_id=alert.version_id,
        metric_name=alert.metric_name,
        metric_value=alert.metric_value,
        threshold=alert.threshold,
        condition=alert.condition,
        severity=alert.severity,
        status=alert.status,
        message=alert.message or "",
        triggered_at=alert.triggered_at,
        acknowledged_at=alert.acknowledged_at,
        resolved_at=alert.resolved_at,
        acknowledged_by=alert.acknowledged_by,
        metadata=alert.metadata or {}
    )


@router.post("/{alert_id}/acknowledge")
async def acknowledge_alert(
    alert_id: UUID = Path(...),
    data: AlertAcknowledge = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Acknowledge an alert."""
    result = await db.execute(
        select(ModelAlert).where(ModelAlert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    if alert.status == "resolved":
        raise HTTPException(status_code=400, detail="Alert already resolved")
    
    alert.status = "acknowledged"
    alert.acknowledged_at = datetime.utcnow()
    alert.acknowledged_by = data.acknowledged_by
    
    await db.commit()
    
    return {"alert_id": str(alert_id), "status": "acknowledged"}


@router.post("/{alert_id}/resolve")
async def resolve_alert(
    alert_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Resolve an alert."""
    result = await db.execute(
        select(ModelAlert).where(ModelAlert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    alert.status = "resolved"
    alert.resolved_at = datetime.utcnow()
    
    await db.commit()
    
    return {"alert_id": str(alert_id), "status": "resolved"}


# ================================================================
# Statistics
# ================================================================

@router.get("/stats/summary")
async def get_alert_summary(
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
):
    """Get alert summary statistics."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    # Count by status
    status_result = await db.execute(
        select(ModelAlert.status, func.count(ModelAlert.id))
        .where(ModelAlert.triggered_at >= cutoff)
        .group_by(ModelAlert.status)
    )
    by_status = dict(status_result.all())
    
    # Count by severity
    severity_result = await db.execute(
        select(ModelAlert.severity, func.count(ModelAlert.id))
        .where(ModelAlert.triggered_at >= cutoff)
        .group_by(ModelAlert.severity)
    )
    by_severity = dict(severity_result.all())
    
    return {
        "period_hours": hours,
        "total_alerts": sum(by_status.values()),
        "by_status": by_status,
        "by_severity": by_severity,
        "active_alerts": by_status.get("active", 0) + by_status.get("acknowledged", 0)
    }
