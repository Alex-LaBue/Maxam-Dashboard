"""
IQ-167 V5.0 ULTRA - Data Validation Service Alerts Router

Alert management for validation failures, anomalies, and quality issues.
"""

import uuid
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings, ALERT_TYPES
from models import Alert, AlertRule, AlertChannel

router = APIRouter(prefix="/alerts", tags=["Alerts"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class AlertChannelCreate(BaseModel):
    """Create an alert channel."""
    name: str = Field(..., min_length=1, max_length=100)
    channel_type: str = Field(..., pattern="^(slack|email|pagerduty|webhook|sms)$")
    config: Dict[str, Any] = Field(default_factory=dict)
    enabled: bool = Field(default=True)


class AlertChannelResponse(BaseModel):
    """Alert channel response."""
    id: str
    name: str
    channel_type: str
    config: Dict[str, Any]
    enabled: bool
    alerts_sent: int
    last_alert_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AlertRuleCreate(BaseModel):
    """Create an alert rule."""
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    alert_type: str
    schema_id: Optional[str] = None
    condition: str
    severity: str = Field(default="warning", pattern="^(info|warning|error|critical)$")
    cooldown_seconds: int = Field(default=300, ge=0, le=86400)
    channels: List[str] = Field(default_factory=list)
    enabled: bool = Field(default=True)
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class AlertRuleUpdate(BaseModel):
    """Update an alert rule."""
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    condition: Optional[str] = None
    severity: Optional[str] = None
    cooldown_seconds: Optional[int] = Field(None, ge=0, le=86400)
    channels: Optional[List[str]] = None
    enabled: Optional[bool] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class AlertRuleResponse(BaseModel):
    """Alert rule response."""
    id: str
    name: str
    description: Optional[str]
    alert_type: str
    schema_id: Optional[str]
    condition: str
    severity: str
    cooldown_seconds: int
    channels: List[str]
    enabled: bool
    triggered_count: int
    last_triggered_at: Optional[datetime]
    tags: List[str]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AlertCreate(BaseModel):
    """Create an alert manually."""
    rule_id: Optional[str] = None
    alert_type: str
    title: str = Field(..., min_length=1, max_length=500)
    message: str
    severity: str = Field(default="warning", pattern="^(info|warning|error|critical)$")
    schema_id: Optional[str] = None
    source: Optional[str] = None
    context: Dict[str, Any] = Field(default_factory=dict)


class AlertResponse(BaseModel):
    """Alert response."""
    id: str
    rule_id: Optional[str]
    alert_type: str
    title: str
    message: str
    severity: str
    schema_id: Optional[str]
    source: Optional[str]
    status: str
    context: Dict[str, Any]
    acknowledged_at: Optional[datetime]
    acknowledged_by: Optional[str]
    resolved_at: Optional[datetime]
    resolved_by: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


# =============================================================================
# Endpoints - Channels
# =============================================================================

@router.post("/channels", response_model=AlertChannelResponse, status_code=201)
async def create_channel(
    channel: AlertChannelCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create an alert channel."""
    # Validate config based on channel type
    required_config = {
        "slack": ["webhook_url"],
        "email": ["recipients"],
        "pagerduty": ["routing_key"],
        "webhook": ["url"],
        "sms": ["phone_numbers"]
    }
    
    required = required_config.get(channel.channel_type, [])
    missing = [f for f in required if f not in channel.config]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Missing required config for {channel.channel_type}: {missing}"
        )
    
    db_channel = AlertChannel(
        id=str(uuid.uuid4()),
        name=channel.name,
        channel_type=channel.channel_type,
        config=channel.config,
        enabled=channel.enabled,
        alerts_sent=0
    )
    
    db.add(db_channel)
    await db.commit()
    await db.refresh(db_channel)
    
    return AlertChannelResponse.model_validate(db_channel)


@router.get("/channels", response_model=List[AlertChannelResponse])
async def list_channels(
    channel_type: Optional[str] = None,
    enabled: Optional[bool] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List alert channels."""
    query = select(AlertChannel)
    
    filters = []
    if channel_type:
        filters.append(AlertChannel.channel_type == channel_type)
    if enabled is not None:
        filters.append(AlertChannel.enabled == enabled)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(AlertChannel.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    channels = result.scalars().all()
    
    return [AlertChannelResponse.model_validate(c) for c in channels]


@router.get("/channels/{channel_id}", response_model=AlertChannelResponse)
async def get_channel(
    channel_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get an alert channel."""
    result = await db.execute(
        select(AlertChannel).where(AlertChannel.id == channel_id)
    )
    channel = result.scalar_one_or_none()
    
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    return AlertChannelResponse.model_validate(channel)


@router.delete("/channels/{channel_id}", status_code=204)
async def delete_channel(
    channel_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete an alert channel."""
    result = await db.execute(
        select(AlertChannel).where(AlertChannel.id == channel_id)
    )
    channel = result.scalar_one_or_none()
    
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    await db.delete(channel)
    await db.commit()


@router.post("/channels/{channel_id}/test")
async def test_channel(
    channel_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Send a test alert to a channel."""
    result = await db.execute(
        select(AlertChannel).where(AlertChannel.id == channel_id)
    )
    channel = result.scalar_one_or_none()
    
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    # In production, this would actually send a test message
    return {
        "status": "test_sent",
        "channel_id": channel_id,
        "channel_type": channel.channel_type,
        "message": "Test alert from IQ-167 Data Validation Service"
    }


# =============================================================================
# Endpoints - Rules
# =============================================================================

@router.get("/types")
async def list_alert_types():
    """List available alert types."""
    return ALERT_TYPES


@router.post("/rules", response_model=AlertRuleResponse, status_code=201)
async def create_alert_rule(
    rule: AlertRuleCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create an alert rule."""
    # Validate alert type
    if rule.alert_type not in ALERT_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid alert type. Valid types: {list(ALERT_TYPES.keys())}"
        )
    
    # Validate channels exist
    if rule.channels:
        for channel_id in rule.channels:
            result = await db.execute(
                select(AlertChannel).where(AlertChannel.id == channel_id)
            )
            if not result.scalar_one_or_none():
                raise HTTPException(
                    status_code=400,
                    detail=f"Channel not found: {channel_id}"
                )
    
    db_rule = AlertRule(
        id=str(uuid.uuid4()),
        name=rule.name,
        description=rule.description,
        alert_type=rule.alert_type,
        schema_id=rule.schema_id,
        condition=rule.condition,
        severity=rule.severity,
        cooldown_seconds=rule.cooldown_seconds,
        channels=rule.channels,
        enabled=rule.enabled,
        triggered_count=0,
        tags=rule.tags,
        metadata=rule.metadata
    )
    
    db.add(db_rule)
    await db.commit()
    await db.refresh(db_rule)
    
    return AlertRuleResponse.model_validate(db_rule)


@router.get("/rules", response_model=List[AlertRuleResponse])
async def list_alert_rules(
    alert_type: Optional[str] = None,
    schema_id: Optional[str] = None,
    severity: Optional[str] = None,
    enabled: Optional[bool] = None,
    search: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List alert rules."""
    query = select(AlertRule)
    
    filters = []
    
    if alert_type:
        filters.append(AlertRule.alert_type == alert_type)
    
    if schema_id:
        filters.append(AlertRule.schema_id == schema_id)
    
    if severity:
        filters.append(AlertRule.severity == severity)
    
    if enabled is not None:
        filters.append(AlertRule.enabled == enabled)
    
    if search:
        filters.append(
            or_(
                AlertRule.name.ilike(f"%{search}%"),
                AlertRule.description.ilike(f"%{search}%")
            )
        )
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(AlertRule.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    rules = result.scalars().all()
    
    return [AlertRuleResponse.model_validate(r) for r in rules]


@router.get("/rules/{rule_id}", response_model=AlertRuleResponse)
async def get_alert_rule(
    rule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get an alert rule."""
    result = await db.execute(
        select(AlertRule).where(AlertRule.id == rule_id)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    
    return AlertRuleResponse.model_validate(rule)


@router.put("/rules/{rule_id}", response_model=AlertRuleResponse)
async def update_alert_rule(
    rule_id: str,
    update: AlertRuleUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update an alert rule."""
    result = await db.execute(
        select(AlertRule).where(AlertRule.id == rule_id)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    
    update_data = update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(rule, field, value)
    
    rule.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(rule)
    
    return AlertRuleResponse.model_validate(rule)


@router.delete("/rules/{rule_id}", status_code=204)
async def delete_alert_rule(
    rule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete an alert rule."""
    result = await db.execute(
        select(AlertRule).where(AlertRule.id == rule_id)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    
    await db.delete(rule)
    await db.commit()


@router.post("/rules/{rule_id}/enable", response_model=AlertRuleResponse)
async def enable_alert_rule(
    rule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Enable an alert rule."""
    result = await db.execute(
        select(AlertRule).where(AlertRule.id == rule_id)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    
    rule.enabled = True
    rule.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(rule)
    
    return AlertRuleResponse.model_validate(rule)


@router.post("/rules/{rule_id}/disable", response_model=AlertRuleResponse)
async def disable_alert_rule(
    rule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Disable an alert rule."""
    result = await db.execute(
        select(AlertRule).where(AlertRule.id == rule_id)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    
    rule.enabled = False
    rule.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(rule)
    
    return AlertRuleResponse.model_validate(rule)


# =============================================================================
# Endpoints - Alerts
# =============================================================================

@router.post("", response_model=AlertResponse, status_code=201)
async def create_alert(
    alert: AlertCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create an alert manually."""
    # Validate alert type
    if alert.alert_type not in ALERT_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid alert type. Valid types: {list(ALERT_TYPES.keys())}"
        )
    
    db_alert = Alert(
        id=str(uuid.uuid4()),
        rule_id=alert.rule_id,
        alert_type=alert.alert_type,
        title=alert.title,
        message=alert.message,
        severity=alert.severity,
        schema_id=alert.schema_id,
        source=alert.source,
        status="active",
        context=alert.context
    )
    
    db.add(db_alert)
    await db.commit()
    await db.refresh(db_alert)
    
    return AlertResponse.model_validate(db_alert)


@router.get("", response_model=List[AlertResponse])
async def list_alerts(
    alert_type: Optional[str] = None,
    schema_id: Optional[str] = None,
    severity: Optional[str] = None,
    status: Optional[str] = None,
    rule_id: Optional[str] = None,
    hours: int = Query(24, ge=1, le=720),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db)
):
    """List alerts."""
    query = select(Alert)
    
    filters = []
    
    if alert_type:
        filters.append(Alert.alert_type == alert_type)
    
    if schema_id:
        filters.append(Alert.schema_id == schema_id)
    
    if severity:
        filters.append(Alert.severity == severity)
    
    if status:
        filters.append(Alert.status == status)
    
    if rule_id:
        filters.append(Alert.rule_id == rule_id)
    
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    filters.append(Alert.created_at >= cutoff)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(Alert.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    alerts = result.scalars().all()
    
    return [AlertResponse.model_validate(a) for a in alerts]


@router.get("/{alert_id}", response_model=AlertResponse)
async def get_alert(
    alert_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get an alert."""
    result = await db.execute(
        select(Alert).where(Alert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    return AlertResponse.model_validate(alert)


@router.post("/{alert_id}/acknowledge", response_model=AlertResponse)
async def acknowledge_alert(
    alert_id: str,
    acknowledged_by: str = Query(..., min_length=1),
    db: AsyncSession = Depends(get_db)
):
    """Acknowledge an alert."""
    result = await db.execute(
        select(Alert).where(Alert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    if alert.status != "active":
        raise HTTPException(
            status_code=400,
            detail=f"Alert cannot be acknowledged from status '{alert.status}'"
        )
    
    alert.status = "acknowledged"
    alert.acknowledged_at = datetime.utcnow()
    alert.acknowledged_by = acknowledged_by
    
    await db.commit()
    await db.refresh(alert)
    
    return AlertResponse.model_validate(alert)


@router.post("/{alert_id}/resolve", response_model=AlertResponse)
async def resolve_alert(
    alert_id: str,
    resolved_by: str = Query(..., min_length=1),
    resolution_note: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """Resolve an alert."""
    result = await db.execute(
        select(Alert).where(Alert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    if alert.status == "resolved":
        raise HTTPException(status_code=400, detail="Alert is already resolved")
    
    alert.status = "resolved"
    alert.resolved_at = datetime.utcnow()
    alert.resolved_by = resolved_by
    if resolution_note:
        alert.context = {**alert.context, "resolution_note": resolution_note}
    
    await db.commit()
    await db.refresh(alert)
    
    return AlertResponse.model_validate(alert)


@router.post("/bulk/acknowledge")
async def bulk_acknowledge_alerts(
    alert_ids: List[str],
    acknowledged_by: str = Query(..., min_length=1),
    db: AsyncSession = Depends(get_db)
):
    """Acknowledge multiple alerts."""
    result = await db.execute(
        select(Alert).where(
            and_(
                Alert.id.in_(alert_ids),
                Alert.status == "active"
            )
        )
    )
    alerts = result.scalars().all()
    
    acknowledged = 0
    for alert in alerts:
        alert.status = "acknowledged"
        alert.acknowledged_at = datetime.utcnow()
        alert.acknowledged_by = acknowledged_by
        acknowledged += 1
    
    await db.commit()
    
    return {
        "acknowledged": acknowledged,
        "total_requested": len(alert_ids)
    }


@router.get("/stats")
async def get_alert_stats(
    schema_id: Optional[str] = None,
    hours: int = Query(24, ge=1, le=720),
    db: AsyncSession = Depends(get_db)
):
    """Get alert statistics."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    filters = [Alert.created_at >= cutoff]
    if schema_id:
        filters.append(Alert.schema_id == schema_id)
    
    # By severity
    severity_query = select(
        Alert.severity,
        func.count(Alert.id)
    ).where(and_(*filters)).group_by(Alert.severity)
    
    result = await db.execute(severity_query)
    by_severity = {row[0]: row[1] for row in result.all()}
    
    # By status
    status_query = select(
        Alert.status,
        func.count(Alert.id)
    ).where(and_(*filters)).group_by(Alert.status)
    
    result = await db.execute(status_query)
    by_status = {row[0]: row[1] for row in result.all()}
    
    # By type
    type_query = select(
        Alert.alert_type,
        func.count(Alert.id)
    ).where(and_(*filters)).group_by(Alert.alert_type)
    
    result = await db.execute(type_query)
    by_type = {row[0]: row[1] for row in result.all()}
    
    # Total
    total_query = select(func.count(Alert.id)).where(and_(*filters))
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # Active count
    active_query = select(func.count(Alert.id)).where(
        and_(*filters, Alert.status == "active")
    )
    result = await db.execute(active_query)
    active = result.scalar() or 0
    
    return {
        "time_range_hours": hours,
        "total_alerts": total,
        "active_alerts": active,
        "by_severity": by_severity,
        "by_status": by_status,
        "by_type": by_type
    }
