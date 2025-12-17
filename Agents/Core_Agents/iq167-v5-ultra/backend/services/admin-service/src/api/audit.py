"""
IQ-167 V5.0 ULTRA - Admin Service Audit Endpoints
"""

from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request, Query
from pydantic import BaseModel

from src.models import AuditEventType, AuditSeverity

router = APIRouter()


# ==================== Request/Response Models ====================

class AuditQuery(BaseModel):
    event_types: Optional[List[AuditEventType]] = None
    user_id: Optional[str] = None
    resource_type: Optional[str] = None
    resource_id: Optional[str] = None
    severity: Optional[AuditSeverity] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    search_query: Optional[str] = None


# ==================== Endpoints ====================

@router.get("")
async def get_audit_logs(
    request: Request,
    event_type: Optional[AuditEventType] = None,
    user_id: Optional[str] = None,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    severity: Optional[AuditSeverity] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    search: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100)
):
    """Query audit logs with filtering and pagination."""
    audit_service = request.app.state.audit_service
    
    event_types = [event_type] if event_type else None
    
    result = await audit_service.get_logs(
        event_types=event_types,
        user_id=user_id,
        resource_type=resource_type,
        resource_id=resource_id,
        severity=severity,
        start_time=start_time,
        end_time=end_time,
        search_query=search,
        page=page,
        page_size=page_size
    )
    
    return result


@router.post("/query")
async def query_audit_logs(
    query: AuditQuery,
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100)
):
    """Advanced audit log query."""
    audit_service = request.app.state.audit_service
    
    result = await audit_service.get_logs(
        event_types=query.event_types,
        user_id=query.user_id,
        resource_type=query.resource_type,
        resource_id=query.resource_id,
        severity=query.severity,
        start_time=query.start_time,
        end_time=query.end_time,
        search_query=query.search_query,
        page=page,
        page_size=page_size
    )
    
    return result


@router.get("/user/{user_id}")
async def get_user_activity(
    user_id: str,
    request: Request,
    days: int = Query(default=30, ge=1, le=365)
):
    """Get audit activity for a specific user."""
    audit_service = request.app.state.audit_service
    
    activity = await audit_service.get_user_activity(user_id, days=days)
    
    return {
        "user_id": user_id,
        "period_days": days,
        "items": activity,
        "total": len(activity)
    }


@router.get("/security")
async def get_security_events(
    request: Request,
    hours: int = Query(default=24, ge=1, le=168)
):
    """Get recent security events."""
    audit_service = request.app.state.audit_service
    
    events = await audit_service.get_security_events(hours=hours)
    
    return {
        "period_hours": hours,
        "items": events,
        "total": len(events)
    }


@router.get("/config-changes")
async def get_config_changes(
    request: Request,
    config_key: Optional[str] = None,
    days: int = Query(default=30, ge=1, le=365)
):
    """Get configuration change history."""
    audit_service = request.app.state.audit_service
    
    changes = await audit_service.get_config_changes(
        config_key=config_key,
        days=days
    )
    
    return {
        "config_key": config_key,
        "period_days": days,
        "items": changes,
        "total": len(changes)
    }


@router.get("/statistics")
async def get_audit_statistics(
    request: Request,
    days: int = Query(default=7, ge=1, le=90)
):
    """Get audit log statistics."""
    audit_service = request.app.state.audit_service
    
    stats = await audit_service.get_statistics(days=days)
    
    return stats


@router.get("/event-types")
async def list_event_types():
    """List all audit event types."""
    return {
        "event_types": [
            {"name": et.value, "display_name": et.value.replace("_", " ").title()}
            for et in AuditEventType
        ]
    }


@router.get("/severities")
async def list_severities():
    """List all severity levels."""
    return {
        "severities": [
            {"name": s.value, "display_name": s.value.title()}
            for s in AuditSeverity
        ]
    }


@router.post("/cleanup")
async def cleanup_old_logs(request: Request):
    """Cleanup audit logs older than retention period (admin only)."""
    audit_service = request.app.state.audit_service
    
    deleted_count = await audit_service.cleanup_old_logs()
    
    return {
        "message": "Cleanup completed",
        "deleted_count": deleted_count
    }


@router.get("/export")
async def export_audit_logs(
    request: Request,
    start_time: datetime,
    end_time: datetime,
    event_type: Optional[AuditEventType] = None
):
    """Export audit logs for compliance."""
    audit_service = request.app.state.audit_service
    
    event_types = [event_type] if event_type else None
    
    result = await audit_service.get_logs(
        event_types=event_types,
        start_time=start_time,
        end_time=end_time,
        page=1,
        page_size=10000  # Large export
    )
    
    return {
        "export_time": datetime.utcnow().isoformat(),
        "period": {
            "start": start_time.isoformat(),
            "end": end_time.isoformat()
        },
        "event_type_filter": event_type.value if event_type else None,
        "items": result["items"],
        "total": result["total"]
    }
