"""
IQ-167 V5.0 ULTRA - Admin Service Maintenance Endpoints
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, or_

from src.models import MaintenanceWindow, MaintenanceType, ServiceHealth

router = APIRouter()


# ==================== Request/Response Models ====================

class MaintenanceCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    maintenance_type: MaintenanceType
    scheduled_start: datetime
    scheduled_end: datetime
    affected_services: List[str] = []
    allowed_ips: List[str] = []
    notification_channels: List[str] = []


class MaintenanceUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    scheduled_start: Optional[datetime] = None
    scheduled_end: Optional[datetime] = None
    affected_services: Optional[List[str]] = None
    allowed_ips: Optional[List[str]] = None
    notes: Optional[str] = None


class MaintenanceModeRequest(BaseModel):
    enabled: bool
    message: Optional[str] = None
    allowed_ips: List[str] = []


# ==================== Maintenance Window Endpoints ====================

@router.get("/windows")
async def list_maintenance_windows(
    request: Request,
    include_completed: bool = False,
    include_cancelled: bool = False
):
    """List maintenance windows."""
    async with request.app.state.db_session_factory() as session:
        query = select(MaintenanceWindow)
        
        conditions = []
        if not include_completed:
            conditions.append(MaintenanceWindow.is_completed == False)
        if not include_cancelled:
            conditions.append(MaintenanceWindow.is_cancelled == False)
        
        if conditions:
            query = query.where(and_(*conditions))
        
        query = query.order_by(MaintenanceWindow.scheduled_start)
        
        result = await session.execute(query)
        windows = result.scalars().all()
        
        return {
            "items": [_serialize_window(w) for w in windows],
            "total": len(windows)
        }


@router.post("/windows")
async def create_maintenance_window(
    window: MaintenanceCreate,
    request: Request
):
    """Schedule a maintenance window."""
    user_id = getattr(request.state, 'user_id', None)
    
    if window.scheduled_end <= window.scheduled_start:
        raise HTTPException(status_code=400, detail="End time must be after start time")
    
    async with request.app.state.db_session_factory() as session:
        maintenance = MaintenanceWindow(
            title=window.title,
            description=window.description,
            maintenance_type=window.maintenance_type,
            scheduled_start=window.scheduled_start,
            scheduled_end=window.scheduled_end,
            affected_services=window.affected_services,
            allowed_ips=window.allowed_ips,
            notification_channels=window.notification_channels,
            created_by=user_id
        )
        session.add(maintenance)
        await session.commit()
        await session.refresh(maintenance)
        
        return _serialize_window(maintenance)


@router.get("/windows/{window_id}")
async def get_maintenance_window(
    window_id: str,
    request: Request
):
    """Get a specific maintenance window."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(MaintenanceWindow).where(MaintenanceWindow.id == window_id)
        )
        window = result.scalar_one_or_none()
        
        if not window:
            raise HTTPException(status_code=404, detail="Maintenance window not found")
        
        return _serialize_window(window)


@router.put("/windows/{window_id}")
async def update_maintenance_window(
    window_id: str,
    update: MaintenanceUpdate,
    request: Request
):
    """Update a maintenance window."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(MaintenanceWindow).where(MaintenanceWindow.id == window_id)
        )
        window = result.scalar_one_or_none()
        
        if not window:
            raise HTTPException(status_code=404, detail="Maintenance window not found")
        
        if window.is_active:
            raise HTTPException(status_code=400, detail="Cannot modify active maintenance window")
        
        update_data = update.model_dump(exclude_none=True)
        for field, value in update_data.items():
            if hasattr(window, field):
                setattr(window, field, value)
        
        window.updated_at = datetime.utcnow()
        
        await session.commit()
        await session.refresh(window)
        
        return _serialize_window(window)


@router.post("/windows/{window_id}/start")
async def start_maintenance(
    window_id: str,
    request: Request
):
    """Start a maintenance window."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(MaintenanceWindow).where(MaintenanceWindow.id == window_id)
        )
        window = result.scalar_one_or_none()
        
        if not window:
            raise HTTPException(status_code=404, detail="Maintenance window not found")
        
        window.is_active = True
        window.actual_start = datetime.utcnow()
        
        await session.commit()
        
        # Enable maintenance mode in Redis
        await request.app.state.redis.set_maintenance_mode(
            enabled=True,
            message=window.description or f"Maintenance: {window.title}",
            allowed_ips=window.allowed_ips
        )
        
        return {
            "message": "Maintenance started",
            "window_id": window_id,
            "started_at": window.actual_start.isoformat()
        }


@router.post("/windows/{window_id}/complete")
async def complete_maintenance(
    window_id: str,
    request: Request
):
    """Complete a maintenance window."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(MaintenanceWindow).where(MaintenanceWindow.id == window_id)
        )
        window = result.scalar_one_or_none()
        
        if not window:
            raise HTTPException(status_code=404, detail="Maintenance window not found")
        
        window.is_active = False
        window.is_completed = True
        window.actual_end = datetime.utcnow()
        
        await session.commit()
        
        # Disable maintenance mode
        await request.app.state.redis.set_maintenance_mode(enabled=False)
        
        return {
            "message": "Maintenance completed",
            "window_id": window_id,
            "completed_at": window.actual_end.isoformat()
        }


@router.post("/windows/{window_id}/cancel")
async def cancel_maintenance(
    window_id: str,
    request: Request
):
    """Cancel a maintenance window."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(MaintenanceWindow).where(MaintenanceWindow.id == window_id)
        )
        window = result.scalar_one_or_none()
        
        if not window:
            raise HTTPException(status_code=404, detail="Maintenance window not found")
        
        if window.is_active:
            # Disable maintenance mode if active
            await request.app.state.redis.set_maintenance_mode(enabled=False)
        
        window.is_active = False
        window.is_cancelled = True
        
        await session.commit()
        
        return {"message": "Maintenance cancelled", "window_id": window_id}


# ==================== Maintenance Mode Endpoints ====================

@router.get("/mode")
async def get_maintenance_mode(request: Request):
    """Get current maintenance mode status."""
    mode = await request.app.state.redis.get_maintenance_mode()
    return mode


@router.post("/mode")
async def set_maintenance_mode(
    mode: MaintenanceModeRequest,
    request: Request
):
    """Set maintenance mode (immediate, no scheduled window)."""
    await request.app.state.redis.set_maintenance_mode(
        enabled=mode.enabled,
        message=mode.message,
        allowed_ips=mode.allowed_ips
    )
    
    return {
        "message": f"Maintenance mode {'enabled' if mode.enabled else 'disabled'}",
        "enabled": mode.enabled
    }


# ==================== Service Health Endpoints ====================

@router.get("/health")
async def list_service_health(request: Request):
    """Get health status of all services."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(ServiceHealth).order_by(ServiceHealth.service_name)
        )
        services = result.scalars().all()
        
        return {
            "items": [_serialize_health(s) for s in services],
            "total": len(services),
            "timestamp": datetime.utcnow().isoformat()
        }


@router.get("/health/{service_name}")
async def get_service_health(
    service_name: str,
    request: Request
):
    """Get health status of a specific service."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(ServiceHealth).where(ServiceHealth.service_name == service_name)
        )
        service = result.scalar_one_or_none()
        
        if not service:
            raise HTTPException(status_code=404, detail="Service not found")
        
        return _serialize_health(service)


@router.post("/health/{service_name}")
async def update_service_health(
    service_name: str,
    request: Request,
    is_healthy: bool,
    status_message: Optional[str] = None,
    response_time_ms: Optional[int] = None
):
    """Update health status of a service."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(ServiceHealth).where(ServiceHealth.service_name == service_name)
        )
        service = result.scalar_one_or_none()
        
        if not service:
            # Create new
            service = ServiceHealth(
                service_name=service_name,
                is_healthy=is_healthy,
                status_message=status_message,
                response_time_ms=response_time_ms,
                last_check_at=datetime.utcnow()
            )
            session.add(service)
        else:
            service.is_healthy = is_healthy
            service.status_message = status_message
            if response_time_ms:
                service.response_time_ms = response_time_ms
            service.last_check_at = datetime.utcnow()
            if is_healthy:
                service.last_healthy_at = datetime.utcnow()
        
        await session.commit()
        await session.refresh(service)
        
        return _serialize_health(service)


def _serialize_window(window: MaintenanceWindow) -> Dict[str, Any]:
    """Serialize maintenance window for API response."""
    return {
        "id": str(window.id),
        "title": window.title,
        "description": window.description,
        "maintenance_type": window.maintenance_type.value,
        "scheduled_start": window.scheduled_start.isoformat(),
        "scheduled_end": window.scheduled_end.isoformat(),
        "actual_start": window.actual_start.isoformat() if window.actual_start else None,
        "actual_end": window.actual_end.isoformat() if window.actual_end else None,
        "is_active": window.is_active,
        "is_completed": window.is_completed,
        "is_cancelled": window.is_cancelled,
        "affected_services": window.affected_services,
        "allowed_ips": window.allowed_ips,
        "notification_sent": window.notification_sent,
        "notification_channels": window.notification_channels,
        "notes": window.notes,
        "created_at": window.created_at.isoformat()
    }


def _serialize_health(service: ServiceHealth) -> Dict[str, Any]:
    """Serialize service health for API response."""
    return {
        "id": str(service.id),
        "service_name": service.service_name,
        "service_version": service.service_version,
        "service_url": service.service_url,
        "is_healthy": service.is_healthy,
        "status_message": service.status_message,
        "response_time_ms": service.response_time_ms,
        "error_rate": service.error_rate,
        "request_count": service.request_count,
        "dependencies": service.dependencies,
        "last_check_at": service.last_check_at.isoformat() if service.last_check_at else None,
        "last_healthy_at": service.last_healthy_at.isoformat() if service.last_healthy_at else None
    }
