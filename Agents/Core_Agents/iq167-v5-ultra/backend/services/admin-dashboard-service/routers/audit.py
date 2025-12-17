"""
IQ-167 V5.0 ULTRA - Audit Router

Audit log viewing and management endpoints.
"""

import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, HTTPException, Query, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_

from config import get_settings, AUDIT_EVENT_TYPES
from database import get_db
from models import AuditLog

router = APIRouter()
settings = get_settings()


# =============================================================================
# Schemas
# =============================================================================

class AuditLogCreate(BaseModel):
    """Audit log creation schema."""
    event_type: str = Field(..., max_length=100)
    category: str = Field(..., max_length=50)
    severity: str = Field(default="info", pattern="^(info|warning|critical)$")
    actor_id: Optional[str] = None
    actor_type: str = Field(default="user")
    actor_name: Optional[str] = None
    target_type: Optional[str] = None
    target_id: Optional[str] = None
    target_name: Optional[str] = None
    action: str = Field(..., max_length=100)
    description: Optional[str] = None
    old_values: Optional[Dict] = None
    new_values: Optional[Dict] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    request_id: Optional[str] = None
    session_id: Optional[str] = None
    status: str = Field(default="success")
    error_message: Optional[str] = None
    metadata: Optional[Dict] = None
    tags: Optional[List[str]] = None


# =============================================================================
# Audit Log Endpoints
# =============================================================================

@router.get("")
async def list_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    event_type: Optional[str] = None,
    category: Optional[str] = None,
    severity: Optional[str] = None,
    actor_id: Optional[str] = None,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    status: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    search: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """List audit logs with filtering."""
    query = select(AuditLog)
    
    # Apply filters
    if event_type:
        query = query.where(AuditLog.event_type == event_type)
    if category:
        query = query.where(AuditLog.category == category)
    if severity:
        query = query.where(AuditLog.severity == severity)
    if actor_id:
        query = query.where(AuditLog.actor_id == actor_id)
    if target_type:
        query = query.where(AuditLog.target_type == target_type)
    if target_id:
        query = query.where(AuditLog.target_id == target_id)
    if status:
        query = query.where(AuditLog.status == status)
    if start_date:
        query = query.where(AuditLog.created_at >= start_date)
    if end_date:
        query = query.where(AuditLog.created_at <= end_date)
    if search:
        query = query.where(
            or_(
                AuditLog.description.ilike(f"%{search}%"),
                AuditLog.actor_name.ilike(f"%{search}%"),
                AuditLog.target_name.ilike(f"%{search}%")
            )
        )
    
    # Get total count
    count_result = await db.execute(
        select(func.count()).select_from(query.subquery())
    )
    total = count_result.scalar()
    
    # Apply pagination
    offset = (page - 1) * page_size
    query = query.order_by(AuditLog.created_at.desc()).offset(offset).limit(page_size)
    
    result = await db.execute(query)
    logs = result.scalars().all()
    
    return {
        "audit_logs": [
            {
                "id": str(l.id),
                "event_type": l.event_type,
                "category": l.category,
                "severity": l.severity,
                "actor_id": l.actor_id,
                "actor_type": l.actor_type,
                "actor_name": l.actor_name,
                "target_type": l.target_type,
                "target_id": l.target_id,
                "target_name": l.target_name,
                "action": l.action,
                "description": l.description,
                "status": l.status,
                "ip_address": l.ip_address,
                "created_at": l.created_at.isoformat()
            }
            for l in logs
        ],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "pages": (total + page_size - 1) // page_size
        }
    }


@router.post("")
async def create_audit_log(
    log_data: AuditLogCreate,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Create an audit log entry."""
    new_log = AuditLog(
        id=str(uuid.uuid4()),
        event_type=log_data.event_type,
        category=log_data.category,
        severity=log_data.severity,
        actor_id=log_data.actor_id,
        actor_type=log_data.actor_type,
        actor_name=log_data.actor_name,
        target_type=log_data.target_type,
        target_id=log_data.target_id,
        target_name=log_data.target_name,
        action=log_data.action,
        description=log_data.description,
        old_values=log_data.old_values,
        new_values=log_data.new_values,
        ip_address=log_data.ip_address,
        user_agent=log_data.user_agent,
        request_id=log_data.request_id,
        session_id=log_data.session_id,
        status=log_data.status,
        error_message=log_data.error_message,
        metadata=log_data.metadata or {},
        tags=log_data.tags or []
    )
    
    db.add(new_log)
    await db.commit()
    await db.refresh(new_log)
    
    return {
        "message": "Audit log created",
        "log_id": str(new_log.id)
    }


@router.get("/event-types")
async def list_event_types() -> Dict[str, Any]:
    """List available audit event types."""
    return {
        "event_types": [
            {
                "id": event_id,
                "category": event_info["category"],
                "severity": event_info["severity"]
            }
            for event_id, event_info in AUDIT_EVENT_TYPES.items()
        ]
    }


@router.get("/categories")
async def list_audit_categories(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """List audit log categories."""
    result = await db.execute(
        select(
            AuditLog.category,
            func.count(AuditLog.id)
        ).group_by(AuditLog.category)
    )
    categories = result.all()
    
    return {
        "categories": [
            {"name": cat, "count": count}
            for cat, count in categories
        ]
    }


@router.get("/{log_id}")
async def get_audit_log(
    log_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get a specific audit log entry."""
    result = await db.execute(
        select(AuditLog).where(AuditLog.id == log_id)
    )
    log = result.scalar_one_or_none()
    
    if not log:
        raise HTTPException(status_code=404, detail="Audit log not found")
    
    return {
        "audit_log": {
            "id": str(log.id),
            "event_type": log.event_type,
            "category": log.category,
            "severity": log.severity,
            "actor_id": log.actor_id,
            "actor_type": log.actor_type,
            "actor_name": log.actor_name,
            "target_type": log.target_type,
            "target_id": log.target_id,
            "target_name": log.target_name,
            "action": log.action,
            "description": log.description,
            "old_values": log.old_values,
            "new_values": log.new_values,
            "ip_address": log.ip_address,
            "user_agent": log.user_agent,
            "request_id": log.request_id,
            "session_id": log.session_id,
            "status": log.status,
            "error_message": log.error_message,
            "metadata": log.metadata,
            "tags": log.tags,
            "created_at": log.created_at.isoformat()
        }
    }


# =============================================================================
# Audit Statistics
# =============================================================================

@router.get("/stats/summary")
async def get_audit_stats(
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get audit log statistics."""
    since = datetime.utcnow() - timedelta(hours=hours)
    
    # Total events
    total_result = await db.execute(
        select(func.count(AuditLog.id)).where(AuditLog.created_at >= since)
    )
    total = total_result.scalar()
    
    # By category
    cat_result = await db.execute(
        select(
            AuditLog.category,
            func.count(AuditLog.id)
        ).where(
            AuditLog.created_at >= since
        ).group_by(AuditLog.category)
    )
    by_category = dict(cat_result.all())
    
    # By severity
    sev_result = await db.execute(
        select(
            AuditLog.severity,
            func.count(AuditLog.id)
        ).where(
            AuditLog.created_at >= since
        ).group_by(AuditLog.severity)
    )
    by_severity = dict(sev_result.all())
    
    # By status
    status_result = await db.execute(
        select(
            AuditLog.status,
            func.count(AuditLog.id)
        ).where(
            AuditLog.created_at >= since
        ).group_by(AuditLog.status)
    )
    by_status = dict(status_result.all())
    
    return {
        "stats": {
            "time_period_hours": hours,
            "total_events": total,
            "by_category": by_category,
            "by_severity": by_severity,
            "by_status": by_status
        }
    }


@router.get("/stats/actors")
async def get_actor_stats(
    hours: int = Query(24, ge=1, le=168),
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get top actors by activity."""
    since = datetime.utcnow() - timedelta(hours=hours)
    
    result = await db.execute(
        select(
            AuditLog.actor_id,
            AuditLog.actor_name,
            func.count(AuditLog.id).label("event_count")
        ).where(
            AuditLog.created_at >= since,
            AuditLog.actor_id != None
        ).group_by(
            AuditLog.actor_id,
            AuditLog.actor_name
        ).order_by(
            func.count(AuditLog.id).desc()
        ).limit(limit)
    )
    actors = result.all()
    
    return {
        "top_actors": [
            {
                "actor_id": actor_id,
                "actor_name": actor_name,
                "event_count": count
            }
            for actor_id, actor_name, count in actors
        ],
        "time_period_hours": hours
    }


@router.get("/stats/timeline")
async def get_audit_timeline(
    hours: int = Query(24, ge=1, le=168),
    interval: str = Query("hour", pattern="^(minute|hour|day)$"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get audit events timeline."""
    since = datetime.utcnow() - timedelta(hours=hours)
    
    result = await db.execute(
        select(AuditLog)
        .where(AuditLog.created_at >= since)
        .order_by(AuditLog.created_at)
    )
    logs = result.scalars().all()
    
    # Group by interval
    timeline = {}
    for log in logs:
        if interval == "minute":
            key = log.created_at.strftime("%Y-%m-%d %H:%M")
        elif interval == "hour":
            key = log.created_at.strftime("%Y-%m-%d %H:00")
        else:
            key = log.created_at.strftime("%Y-%m-%d")
        
        if key not in timeline:
            timeline[key] = {"total": 0, "by_severity": {}}
        timeline[key]["total"] += 1
        
        sev = log.severity
        if sev not in timeline[key]["by_severity"]:
            timeline[key]["by_severity"][sev] = 0
        timeline[key]["by_severity"][sev] += 1
    
    return {
        "timeline": [
            {"timestamp": k, **v}
            for k, v in sorted(timeline.items())
        ],
        "interval": interval,
        "time_period_hours": hours
    }


# =============================================================================
# Export
# =============================================================================

@router.get("/export")
async def export_audit_logs(
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    category: Optional[str] = None,
    format: str = Query("json", pattern="^(json|csv)$"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Export audit logs."""
    query = select(AuditLog)
    
    if start_date:
        query = query.where(AuditLog.created_at >= start_date)
    if end_date:
        query = query.where(AuditLog.created_at <= end_date)
    if category:
        query = query.where(AuditLog.category == category)
    
    query = query.order_by(AuditLog.created_at).limit(settings.report_max_rows)
    
    result = await db.execute(query)
    logs = result.scalars().all()
    
    export_data = [
        {
            "id": str(l.id),
            "event_type": l.event_type,
            "category": l.category,
            "severity": l.severity,
            "actor_id": l.actor_id,
            "actor_name": l.actor_name,
            "target_type": l.target_type,
            "target_id": l.target_id,
            "action": l.action,
            "description": l.description,
            "status": l.status,
            "ip_address": l.ip_address,
            "created_at": l.created_at.isoformat()
        }
        for l in logs
    ]
    
    return {
        "export": {
            "format": format,
            "total_records": len(export_data),
            "exported_at": datetime.utcnow().isoformat()
        },
        "data": export_data
    }


# =============================================================================
# Cleanup
# =============================================================================

@router.delete("/cleanup")
async def cleanup_old_logs(
    days: int = Query(90, ge=30, le=365),
    dry_run: bool = Query(True),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Clean up old audit logs."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    # Count logs to delete
    count_result = await db.execute(
        select(func.count(AuditLog.id)).where(AuditLog.created_at < cutoff)
    )
    count = count_result.scalar()
    
    if not dry_run and count > 0:
        # Note: In production, use batch delete for large datasets
        result = await db.execute(
            select(AuditLog).where(AuditLog.created_at < cutoff).limit(10000)
        )
        logs = result.scalars().all()
        
        for log in logs:
            await db.delete(log)
        
        await db.commit()
    
    return {
        "message": "Cleanup completed" if not dry_run else "Dry run completed",
        "dry_run": dry_run,
        "logs_to_delete": count,
        "cutoff_date": cutoff.isoformat()
    }
