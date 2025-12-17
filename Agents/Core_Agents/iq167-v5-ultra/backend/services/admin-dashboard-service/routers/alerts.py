"""
IQ-167 V5.0 ULTRA - Alerts Router

System alerts management endpoints.
"""

import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_

from config import get_settings, ALERT_SEVERITIES
from database import get_db
from models import SystemAlert

router = APIRouter()
settings = get_settings()


# =============================================================================
# Schemas
# =============================================================================

class AlertCreate(BaseModel):
    """Alert creation schema."""
    title: str = Field(..., min_length=1, max_length=500)
    message: str
    severity: str = Field(default="info", pattern="^(critical|warning|info|success)$")
    category: str = Field(default="system", max_length=50)
    source_service: Optional[str] = None
    source_component: Optional[str] = None
    metadata: Optional[Dict] = None
    tags: Optional[List[str]] = None


class AlertUpdate(BaseModel):
    """Alert update schema."""
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    message: Optional[str] = None
    severity: Optional[str] = Field(None, pattern="^(critical|warning|info|success)$")
    category: Optional[str] = None
    metadata: Optional[Dict] = None
    tags: Optional[List[str]] = None


class AlertAcknowledge(BaseModel):
    """Alert acknowledgment schema."""
    acknowledged_by: str
    notes: Optional[str] = None


class AlertResolve(BaseModel):
    """Alert resolution schema."""
    resolved_by: str
    resolution_notes: Optional[str] = None


# =============================================================================
# Alert CRUD Endpoints
# =============================================================================

@router.get("")
async def list_alerts(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    status: Optional[str] = None,
    severity: Optional[str] = None,
    category: Optional[str] = None,
    source_service: Optional[str] = None,
    search: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """List system alerts with filtering."""
    query = select(SystemAlert)
    
    if status:
        query = query.where(SystemAlert.status == status)
    if severity:
        query = query.where(SystemAlert.severity == severity)
    if category:
        query = query.where(SystemAlert.category == category)
    if source_service:
        query = query.where(SystemAlert.source_service == source_service)
    if search:
        query = query.where(
            or_(
                SystemAlert.title.ilike(f"%{search}%"),
                SystemAlert.message.ilike(f"%{search}%")
            )
        )
    
    # Get total count
    count_result = await db.execute(
        select(func.count()).select_from(query.subquery())
    )
    total = count_result.scalar()
    
    # Apply pagination
    offset = (page - 1) * page_size
    query = query.order_by(SystemAlert.created_at.desc()).offset(offset).limit(page_size)
    
    result = await db.execute(query)
    alerts = result.scalars().all()
    
    return {
        "alerts": [
            {
                "id": str(a.id),
                "title": a.title,
                "message": a.message,
                "severity": a.severity,
                "category": a.category,
                "status": a.status,
                "source_service": a.source_service,
                "source_component": a.source_component,
                "assigned_to": a.assigned_to,
                "acknowledged_by": a.acknowledged_by,
                "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
                "tags": a.tags,
                "created_at": a.created_at.isoformat()
            }
            for a in alerts
        ],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "pages": (total + page_size - 1) // page_size
        }
    }


@router.get("/active")
async def list_active_alerts(
    severity: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """List active alerts."""
    query = select(SystemAlert).where(SystemAlert.status == "active")
    
    if severity:
        query = query.where(SystemAlert.severity == severity)
    
    query = query.order_by(
        # Sort by severity priority then time
        SystemAlert.created_at.desc()
    )
    
    result = await db.execute(query)
    alerts = result.scalars().all()
    
    # Group by severity
    by_severity = {}
    for alert in alerts:
        if alert.severity not in by_severity:
            by_severity[alert.severity] = []
        by_severity[alert.severity].append({
            "id": str(alert.id),
            "title": alert.title,
            "source_service": alert.source_service,
            "created_at": alert.created_at.isoformat()
        })
    
    return {
        "active_alerts": by_severity,
        "total": len(alerts),
        "by_severity": {
            sev: len(alerts_list)
            for sev, alerts_list in by_severity.items()
        }
    }


@router.post("")
async def create_alert(
    alert_data: AlertCreate,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Create a new system alert."""
    new_alert = SystemAlert(
        id=str(uuid.uuid4()),
        title=alert_data.title,
        message=alert_data.message,
        severity=alert_data.severity,
        category=alert_data.category,
        source_service=alert_data.source_service,
        source_component=alert_data.source_component,
        metadata=alert_data.metadata or {},
        tags=alert_data.tags or []
    )
    
    db.add(new_alert)
    await db.commit()
    await db.refresh(new_alert)
    
    return {
        "message": "Alert created successfully",
        "alert": {
            "id": str(new_alert.id),
            "title": new_alert.title,
            "severity": new_alert.severity,
            "status": new_alert.status
        }
    }


@router.get("/severities")
async def list_severities() -> Dict[str, Any]:
    """List alert severity levels."""
    return {
        "severities": [
            {
                "id": sev_id,
                "name": sev_info["name"],
                "color": sev_info["color"],
                "icon": sev_info["icon"],
                "priority": sev_info["priority"],
                "notify_immediately": sev_info["notify_immediately"]
            }
            for sev_id, sev_info in ALERT_SEVERITIES.items()
        ]
    }


@router.get("/{alert_id}")
async def get_alert(
    alert_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get a specific alert."""
    result = await db.execute(
        select(SystemAlert).where(SystemAlert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    return {
        "alert": {
            "id": str(alert.id),
            "title": alert.title,
            "message": alert.message,
            "severity": alert.severity,
            "category": alert.category,
            "status": alert.status,
            "source_service": alert.source_service,
            "source_component": alert.source_component,
            "assigned_to": alert.assigned_to,
            "acknowledged_by": alert.acknowledged_by,
            "acknowledged_at": alert.acknowledged_at.isoformat() if alert.acknowledged_at else None,
            "resolved_by": alert.resolved_by,
            "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None,
            "resolution_notes": alert.resolution_notes,
            "metadata": alert.metadata,
            "tags": alert.tags,
            "related_alert_ids": alert.related_alert_ids,
            "created_at": alert.created_at.isoformat(),
            "updated_at": alert.updated_at.isoformat()
        }
    }


@router.put("/{alert_id}")
async def update_alert(
    alert_id: str,
    update: AlertUpdate,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Update an alert."""
    result = await db.execute(
        select(SystemAlert).where(SystemAlert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    if update.title is not None:
        alert.title = update.title
    if update.message is not None:
        alert.message = update.message
    if update.severity is not None:
        alert.severity = update.severity
    if update.category is not None:
        alert.category = update.category
    if update.metadata is not None:
        alert.metadata = update.metadata
    if update.tags is not None:
        alert.tags = update.tags
    
    await db.commit()
    await db.refresh(alert)
    
    return {
        "message": "Alert updated successfully",
        "alert": {
            "id": str(alert.id),
            "title": alert.title,
            "severity": alert.severity
        }
    }


@router.delete("/{alert_id}")
async def delete_alert(
    alert_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, str]:
    """Delete an alert."""
    result = await db.execute(
        select(SystemAlert).where(SystemAlert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    await db.delete(alert)
    await db.commit()
    
    return {"message": "Alert deleted successfully"}


# =============================================================================
# Alert Actions
# =============================================================================

@router.post("/{alert_id}/acknowledge")
async def acknowledge_alert(
    alert_id: str,
    ack: AlertAcknowledge,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Acknowledge an alert."""
    result = await db.execute(
        select(SystemAlert).where(SystemAlert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    if alert.status != "active":
        raise HTTPException(status_code=400, detail="Alert is not active")
    
    alert.status = "acknowledged"
    alert.acknowledged_by = ack.acknowledged_by
    alert.acknowledged_at = datetime.utcnow()
    
    if ack.notes:
        if not alert.metadata:
            alert.metadata = {}
        alert.metadata["acknowledgment_notes"] = ack.notes
    
    await db.commit()
    await db.refresh(alert)
    
    return {
        "message": "Alert acknowledged",
        "alert": {
            "id": str(alert.id),
            "status": alert.status,
            "acknowledged_at": alert.acknowledged_at.isoformat()
        }
    }


@router.post("/{alert_id}/resolve")
async def resolve_alert(
    alert_id: str,
    resolution: AlertResolve,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Resolve an alert."""
    result = await db.execute(
        select(SystemAlert).where(SystemAlert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    if alert.status == "resolved":
        raise HTTPException(status_code=400, detail="Alert is already resolved")
    
    alert.status = "resolved"
    alert.resolved_by = resolution.resolved_by
    alert.resolved_at = datetime.utcnow()
    alert.resolution_notes = resolution.resolution_notes
    
    await db.commit()
    await db.refresh(alert)
    
    return {
        "message": "Alert resolved",
        "alert": {
            "id": str(alert.id),
            "status": alert.status,
            "resolved_at": alert.resolved_at.isoformat()
        }
    }


@router.post("/{alert_id}/assign")
async def assign_alert(
    alert_id: str,
    assigned_to: str = Query(..., description="User ID to assign to"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Assign an alert to a user."""
    result = await db.execute(
        select(SystemAlert).where(SystemAlert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    alert.assigned_to = assigned_to
    
    await db.commit()
    
    return {
        "message": "Alert assigned",
        "alert_id": alert_id,
        "assigned_to": assigned_to
    }


@router.post("/bulk-acknowledge")
async def bulk_acknowledge_alerts(
    alert_ids: List[str],
    acknowledged_by: str = Query(...),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Acknowledge multiple alerts."""
    result = await db.execute(
        select(SystemAlert).where(
            SystemAlert.id.in_(alert_ids),
            SystemAlert.status == "active"
        )
    )
    alerts = result.scalars().all()
    
    acknowledged = []
    for alert in alerts:
        alert.status = "acknowledged"
        alert.acknowledged_by = acknowledged_by
        alert.acknowledged_at = datetime.utcnow()
        acknowledged.append(str(alert.id))
    
    await db.commit()
    
    return {
        "message": f"Acknowledged {len(acknowledged)} alerts",
        "acknowledged": acknowledged
    }


# =============================================================================
# Alert Statistics
# =============================================================================

@router.get("/stats/summary")
async def get_alert_stats(
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get alert statistics."""
    since = datetime.utcnow() - timedelta(hours=hours)
    
    # By status
    status_result = await db.execute(
        select(
            SystemAlert.status,
            func.count(SystemAlert.id)
        ).where(
            SystemAlert.created_at >= since
        ).group_by(SystemAlert.status)
    )
    by_status = dict(status_result.all())
    
    # By severity
    severity_result = await db.execute(
        select(
            SystemAlert.severity,
            func.count(SystemAlert.id)
        ).where(
            SystemAlert.created_at >= since
        ).group_by(SystemAlert.severity)
    )
    by_severity = dict(severity_result.all())
    
    # By category
    category_result = await db.execute(
        select(
            SystemAlert.category,
            func.count(SystemAlert.id)
        ).where(
            SystemAlert.created_at >= since
        ).group_by(SystemAlert.category)
    )
    by_category = dict(category_result.all())
    
    # Active critical
    critical_result = await db.execute(
        select(func.count(SystemAlert.id)).where(
            SystemAlert.status == "active",
            SystemAlert.severity == "critical"
        )
    )
    active_critical = critical_result.scalar()
    
    return {
        "stats": {
            "time_period_hours": hours,
            "by_status": by_status,
            "by_severity": by_severity,
            "by_category": by_category,
            "active_critical": active_critical,
            "total": sum(by_status.values())
        }
    }


@router.get("/stats/resolution-time")
async def get_resolution_time_stats(
    hours: int = Query(168, ge=24, le=720),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get average alert resolution time."""
    since = datetime.utcnow() - timedelta(hours=hours)
    
    result = await db.execute(
        select(SystemAlert).where(
            SystemAlert.created_at >= since,
            SystemAlert.status == "resolved",
            SystemAlert.resolved_at != None
        )
    )
    resolved_alerts = result.scalars().all()
    
    resolution_times = []
    for alert in resolved_alerts:
        if alert.resolved_at and alert.created_at:
            duration = (alert.resolved_at - alert.created_at).total_seconds()
            resolution_times.append({
                "severity": alert.severity,
                "duration_seconds": duration
            })
    
    # Calculate averages by severity
    by_severity = {}
    for rt in resolution_times:
        sev = rt["severity"]
        if sev not in by_severity:
            by_severity[sev] = []
        by_severity[sev].append(rt["duration_seconds"])
    
    avg_by_severity = {
        sev: sum(times) / len(times) if times else 0
        for sev, times in by_severity.items()
    }
    
    total_avg = sum(rt["duration_seconds"] for rt in resolution_times) / len(resolution_times) if resolution_times else 0
    
    return {
        "resolution_time_stats": {
            "time_period_hours": hours,
            "total_resolved": len(resolved_alerts),
            "average_resolution_seconds": total_avg,
            "average_by_severity": avg_by_severity
        }
    }
