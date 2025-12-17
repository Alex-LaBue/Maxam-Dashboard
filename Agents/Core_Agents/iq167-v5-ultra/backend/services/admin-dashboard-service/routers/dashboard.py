"""
IQ-167 V5.0 ULTRA - Dashboard Router

Dashboard overview, widgets, and real-time data endpoints.
"""

import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from config import (
    get_settings, SERVICE_REGISTRY, SERVICE_CATEGORIES,
    DASHBOARD_WIDGETS, SYSTEM_METRICS, ALERT_SEVERITIES
)
from database import get_db
from models import (
    ServiceHealth, SystemAlert, AuditLog, AdminUser, AdminSession,
    DashboardLayout
)

router = APIRouter()
settings = get_settings()


# =============================================================================
# Schemas
# =============================================================================

class DashboardOverview(BaseModel):
    """Dashboard overview response."""
    total_services: int
    healthy_services: int
    degraded_services: int
    unhealthy_services: int
    active_alerts: int
    critical_alerts: int
    active_users: int
    total_requests_24h: int
    error_rate_24h: float
    uptime_percent: float
    last_updated: datetime


class WidgetConfig(BaseModel):
    """Widget configuration."""
    widget_id: str
    widget_type: str
    position: Dict[str, int] = Field(default_factory=lambda: {"x": 0, "y": 0, "w": 1, "h": 1})
    settings: Dict[str, Any] = Field(default_factory=dict)


class DashboardLayoutCreate(BaseModel):
    """Dashboard layout creation schema."""
    name: str = Field(..., min_length=1, max_length=100)
    widgets: List[WidgetConfig] = Field(default_factory=list)
    columns: int = Field(default=3, ge=1, le=6)
    theme: str = Field(default="light")


class DashboardLayoutUpdate(BaseModel):
    """Dashboard layout update schema."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    widgets: Optional[List[WidgetConfig]] = None
    columns: Optional[int] = Field(None, ge=1, le=6)
    theme: Optional[str] = None
    is_default: Optional[bool] = None


# =============================================================================
# Dashboard Overview Endpoints
# =============================================================================

@router.get("/overview")
async def get_dashboard_overview(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get comprehensive dashboard overview."""
    
    # Get service health counts
    health_result = await db.execute(
        select(
            ServiceHealth.status,
            func.count(ServiceHealth.id)
        ).group_by(ServiceHealth.status)
    )
    health_counts = dict(health_result.all())
    
    total_services = len(SERVICE_REGISTRY)
    healthy = health_counts.get("healthy", 0)
    degraded = health_counts.get("degraded", 0)
    unhealthy = health_counts.get("unhealthy", 0)
    
    # Get alert counts
    alert_result = await db.execute(
        select(
            SystemAlert.severity,
            func.count(SystemAlert.id)
        ).where(
            SystemAlert.status == "active"
        ).group_by(SystemAlert.severity)
    )
    alert_counts = dict(alert_result.all())
    
    active_alerts = sum(alert_counts.values())
    critical_alerts = alert_counts.get("critical", 0)
    
    # Get active sessions count
    sessions_result = await db.execute(
        select(func.count(AdminSession.id)).where(
            AdminSession.is_active == True,
            AdminSession.expires_at > datetime.utcnow()
        )
    )
    active_users = sessions_result.scalar() or 0
    
    return {
        "overview": {
            "total_services": total_services,
            "healthy_services": healthy,
            "degraded_services": degraded,
            "unhealthy_services": unhealthy,
            "unknown_services": total_services - healthy - degraded - unhealthy,
            "active_alerts": active_alerts,
            "critical_alerts": critical_alerts,
            "active_users": active_users,
            "total_requests_24h": 0,  # Would come from metrics
            "error_rate_24h": 0.0,
            "uptime_percent": 99.9
        },
        "last_updated": datetime.utcnow().isoformat()
    }


@router.get("/summary")
async def get_dashboard_summary(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get quick dashboard summary."""
    
    # Recent audit events
    audit_result = await db.execute(
        select(AuditLog)
        .order_by(AuditLog.created_at.desc())
        .limit(5)
    )
    recent_audits = audit_result.scalars().all()
    
    # Active alerts
    alerts_result = await db.execute(
        select(SystemAlert)
        .where(SystemAlert.status == "active")
        .order_by(SystemAlert.created_at.desc())
        .limit(5)
    )
    active_alerts = alerts_result.scalars().all()
    
    return {
        "summary": {
            "timestamp": datetime.utcnow().isoformat(),
            "services": {
                "total": len(SERVICE_REGISTRY),
                "categories": len(SERVICE_CATEGORIES)
            },
            "recent_events": [
                {
                    "id": str(a.id),
                    "type": a.event_type,
                    "category": a.category,
                    "description": a.description,
                    "created_at": a.created_at.isoformat()
                }
                for a in recent_audits
            ],
            "active_alerts": [
                {
                    "id": str(a.id),
                    "title": a.title,
                    "severity": a.severity,
                    "created_at": a.created_at.isoformat()
                }
                for a in active_alerts
            ]
        }
    }


# =============================================================================
# Widget Endpoints
# =============================================================================

@router.get("/widgets")
async def list_available_widgets() -> Dict[str, Any]:
    """List all available dashboard widgets."""
    return {
        "widgets": [
            {
                "id": widget_id,
                "name": widget_info["name"],
                "type": widget_info["type"],
                "refresh_interval": widget_info["refresh_interval"],
                "size": widget_info["size"]
            }
            for widget_id, widget_info in DASHBOARD_WIDGETS.items()
        ],
        "total": len(DASHBOARD_WIDGETS)
    }


@router.get("/widgets/{widget_id}")
async def get_widget_info(widget_id: str) -> Dict[str, Any]:
    """Get widget information and default configuration."""
    if widget_id not in DASHBOARD_WIDGETS:
        raise HTTPException(status_code=404, detail="Widget not found")
    
    widget_info = DASHBOARD_WIDGETS[widget_id]
    return {
        "widget": {
            "id": widget_id,
            **widget_info
        }
    }


@router.get("/widgets/{widget_id}/data")
async def get_widget_data(
    widget_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get data for a specific widget."""
    if widget_id not in DASHBOARD_WIDGETS:
        raise HTTPException(status_code=404, detail="Widget not found")
    
    data = {}
    
    if widget_id == "service_health":
        # Get service health data
        result = await db.execute(select(ServiceHealth))
        services = result.scalars().all()
        data = {
            "services": [
                {
                    "id": s.service_id,
                    "name": s.service_name,
                    "status": s.status,
                    "response_time_ms": s.response_time_ms,
                    "last_check": s.last_check_at.isoformat() if s.last_check_at else None
                }
                for s in services
            ]
        }
    
    elif widget_id == "active_users":
        result = await db.execute(
            select(func.count(AdminSession.id)).where(
                AdminSession.is_active == True,
                AdminSession.expires_at > datetime.utcnow()
            )
        )
        data = {"count": result.scalar() or 0}
    
    elif widget_id == "recent_alerts":
        result = await db.execute(
            select(SystemAlert)
            .where(SystemAlert.status == "active")
            .order_by(SystemAlert.created_at.desc())
            .limit(10)
        )
        alerts = result.scalars().all()
        data = {
            "alerts": [
                {
                    "id": str(a.id),
                    "title": a.title,
                    "severity": a.severity,
                    "category": a.category,
                    "created_at": a.created_at.isoformat()
                }
                for a in alerts
            ]
        }
    
    elif widget_id == "audit_log":
        result = await db.execute(
            select(AuditLog)
            .order_by(AuditLog.created_at.desc())
            .limit(20)
        )
        logs = result.scalars().all()
        data = {
            "logs": [
                {
                    "id": str(l.id),
                    "event_type": l.event_type,
                    "category": l.category,
                    "severity": l.severity,
                    "actor_name": l.actor_name,
                    "description": l.description,
                    "created_at": l.created_at.isoformat()
                }
                for l in logs
            ]
        }
    
    else:
        data = {"message": "Widget data not implemented"}
    
    return {
        "widget_id": widget_id,
        "data": data,
        "timestamp": datetime.utcnow().isoformat()
    }


# =============================================================================
# Dashboard Layout Endpoints
# =============================================================================

@router.get("/layouts")
async def list_dashboard_layouts(
    user_id: str = Query(..., description="User ID"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """List user's dashboard layouts."""
    result = await db.execute(
        select(DashboardLayout)
        .where(DashboardLayout.user_id == user_id)
        .order_by(DashboardLayout.is_default.desc(), DashboardLayout.name)
    )
    layouts = result.scalars().all()
    
    return {
        "layouts": [
            {
                "id": str(l.id),
                "name": l.name,
                "is_default": l.is_default,
                "widgets": l.widgets,
                "columns": l.columns,
                "theme": l.theme,
                "created_at": l.created_at.isoformat(),
                "updated_at": l.updated_at.isoformat()
            }
            for l in layouts
        ],
        "total": len(layouts)
    }


@router.post("/layouts")
async def create_dashboard_layout(
    user_id: str,
    layout: DashboardLayoutCreate,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Create a new dashboard layout."""
    new_layout = DashboardLayout(
        id=str(uuid.uuid4()),
        user_id=user_id,
        name=layout.name,
        widgets=[w.dict() for w in layout.widgets],
        columns=layout.columns,
        theme=layout.theme
    )
    
    db.add(new_layout)
    await db.commit()
    await db.refresh(new_layout)
    
    return {
        "message": "Layout created successfully",
        "layout": {
            "id": str(new_layout.id),
            "name": new_layout.name,
            "widgets": new_layout.widgets,
            "columns": new_layout.columns,
            "theme": new_layout.theme
        }
    }


@router.get("/layouts/{layout_id}")
async def get_dashboard_layout(
    layout_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get a specific dashboard layout."""
    result = await db.execute(
        select(DashboardLayout).where(DashboardLayout.id == layout_id)
    )
    layout = result.scalar_one_or_none()
    
    if not layout:
        raise HTTPException(status_code=404, detail="Layout not found")
    
    return {
        "layout": {
            "id": str(layout.id),
            "user_id": layout.user_id,
            "name": layout.name,
            "is_default": layout.is_default,
            "widgets": layout.widgets,
            "columns": layout.columns,
            "theme": layout.theme,
            "created_at": layout.created_at.isoformat(),
            "updated_at": layout.updated_at.isoformat()
        }
    }


@router.put("/layouts/{layout_id}")
async def update_dashboard_layout(
    layout_id: str,
    update: DashboardLayoutUpdate,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Update a dashboard layout."""
    result = await db.execute(
        select(DashboardLayout).where(DashboardLayout.id == layout_id)
    )
    layout = result.scalar_one_or_none()
    
    if not layout:
        raise HTTPException(status_code=404, detail="Layout not found")
    
    if update.name is not None:
        layout.name = update.name
    if update.widgets is not None:
        layout.widgets = [w.dict() for w in update.widgets]
    if update.columns is not None:
        layout.columns = update.columns
    if update.theme is not None:
        layout.theme = update.theme
    if update.is_default is not None:
        layout.is_default = update.is_default
    
    await db.commit()
    await db.refresh(layout)
    
    return {
        "message": "Layout updated successfully",
        "layout": {
            "id": str(layout.id),
            "name": layout.name,
            "is_default": layout.is_default,
            "widgets": layout.widgets,
            "columns": layout.columns,
            "theme": layout.theme
        }
    }


@router.delete("/layouts/{layout_id}")
async def delete_dashboard_layout(
    layout_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, str]:
    """Delete a dashboard layout."""
    result = await db.execute(
        select(DashboardLayout).where(DashboardLayout.id == layout_id)
    )
    layout = result.scalar_one_or_none()
    
    if not layout:
        raise HTTPException(status_code=404, detail="Layout not found")
    
    await db.delete(layout)
    await db.commit()
    
    return {"message": "Layout deleted successfully"}


# =============================================================================
# Quick Stats Endpoints
# =============================================================================

@router.get("/stats/services")
async def get_service_stats(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get service statistics."""
    result = await db.execute(
        select(
            ServiceHealth.status,
            func.count(ServiceHealth.id)
        ).group_by(ServiceHealth.status)
    )
    status_counts = dict(result.all())
    
    return {
        "stats": {
            "total": len(SERVICE_REGISTRY),
            "by_status": status_counts,
            "by_category": {
                cat: len([s for s in SERVICE_REGISTRY.values() if s["category"] == cat])
                for cat in SERVICE_CATEGORIES.keys()
            }
        }
    }


@router.get("/stats/alerts")
async def get_alert_stats(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get alert statistics."""
    result = await db.execute(
        select(
            SystemAlert.severity,
            SystemAlert.status,
            func.count(SystemAlert.id)
        ).group_by(SystemAlert.severity, SystemAlert.status)
    )
    
    stats = {}
    for severity, status, count in result.all():
        if severity not in stats:
            stats[severity] = {}
        stats[severity][status] = count
    
    return {
        "stats": stats,
        "severities": list(ALERT_SEVERITIES.keys())
    }


@router.get("/stats/activity")
async def get_activity_stats(
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get activity statistics for the specified time period."""
    since = datetime.utcnow() - timedelta(hours=hours)
    
    # Audit events by category
    result = await db.execute(
        select(
            AuditLog.category,
            func.count(AuditLog.id)
        ).where(
            AuditLog.created_at >= since
        ).group_by(AuditLog.category)
    )
    events_by_category = dict(result.all())
    
    # Audit events by severity
    result = await db.execute(
        select(
            AuditLog.severity,
            func.count(AuditLog.id)
        ).where(
            AuditLog.created_at >= since
        ).group_by(AuditLog.severity)
    )
    events_by_severity = dict(result.all())
    
    return {
        "stats": {
            "time_period_hours": hours,
            "events_by_category": events_by_category,
            "events_by_severity": events_by_severity,
            "total_events": sum(events_by_category.values())
        }
    }
