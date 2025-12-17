"""
IQ-167 V5.0 ULTRA - Services Router

Service monitoring and management endpoints.
"""

import uuid
import httpx
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from config import get_settings, SERVICE_REGISTRY, SERVICE_CATEGORIES
from database import get_db
from models import ServiceHealth, ServiceHealthHistory

router = APIRouter()
settings = get_settings()


# =============================================================================
# Schemas
# =============================================================================

class ServiceHealthUpdate(BaseModel):
    """Service health update schema."""
    status: str = Field(..., pattern="^(healthy|degraded|unhealthy|unknown)$")
    response_time_ms: Optional[float] = None
    cpu_usage: Optional[float] = None
    memory_usage: Optional[float] = None
    disk_usage: Optional[float] = None
    error_message: Optional[str] = None


# =============================================================================
# Service Registry Endpoints
# =============================================================================

@router.get("")
async def list_services() -> Dict[str, Any]:
    """List all registered services."""
    services_by_category = {}
    
    for service_id, service_info in SERVICE_REGISTRY.items():
        category = service_info.get("category", "other")
        if category not in services_by_category:
            services_by_category[category] = []
        
        services_by_category[category].append({
            "id": service_id,
            "name": service_info["name"],
            "port": service_info["port"],
            "description": service_info["description"],
            "category": category,
            "critical": service_info.get("critical", False)
        })
    
    return {
        "services": services_by_category,
        "total": len(SERVICE_REGISTRY)
    }


@router.get("/categories")
async def list_categories() -> Dict[str, Any]:
    """List service categories."""
    return {
        "categories": [
            {
                "id": cat_id,
                "name": cat_info["name"],
                "description": cat_info["description"],
                "icon": cat_info["icon"],
                "priority": cat_info["priority"],
                "service_count": len([
                    s for s in SERVICE_REGISTRY.values()
                    if s.get("category") == cat_id
                ])
            }
            for cat_id, cat_info in sorted(
                SERVICE_CATEGORIES.items(),
                key=lambda x: x[1]["priority"]
            )
        ]
    }


@router.get("/critical")
async def list_critical_services() -> Dict[str, Any]:
    """List critical services."""
    critical = [
        {
            "id": service_id,
            "name": service_info["name"],
            "port": service_info["port"],
            "description": service_info["description"],
            "category": service_info.get("category")
        }
        for service_id, service_info in SERVICE_REGISTRY.items()
        if service_info.get("critical", False)
    ]
    
    return {
        "critical_services": critical,
        "total": len(critical)
    }


@router.get("/{service_id}")
async def get_service(service_id: str) -> Dict[str, Any]:
    """Get service details."""
    if service_id not in SERVICE_REGISTRY:
        raise HTTPException(status_code=404, detail="Service not found")
    
    service_info = SERVICE_REGISTRY[service_id]
    category_info = SERVICE_CATEGORIES.get(service_info.get("category", "other"), {})
    
    return {
        "service": {
            "id": service_id,
            "name": service_info["name"],
            "port": service_info["port"],
            "description": service_info["description"],
            "category": {
                "id": service_info.get("category"),
                "name": category_info.get("name"),
                "icon": category_info.get("icon")
            },
            "critical": service_info.get("critical", False),
            "endpoints": {
                "health": f"http://localhost:{service_info['port']}/health",
                "metrics": f"http://localhost:{service_info['port'] + 1100}/metrics",
                "docs": f"http://localhost:{service_info['port']}/docs"
            }
        }
    }


# =============================================================================
# Service Health Endpoints
# =============================================================================

@router.get("/health/all")
async def get_all_service_health(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get health status of all services."""
    result = await db.execute(select(ServiceHealth))
    health_records = result.scalars().all()
    
    health_map = {h.service_id: h for h in health_records}
    
    services_health = []
    for service_id, service_info in SERVICE_REGISTRY.items():
        health = health_map.get(service_id)
        services_health.append({
            "id": service_id,
            "name": service_info["name"],
            "port": service_info["port"],
            "category": service_info.get("category"),
            "critical": service_info.get("critical", False),
            "status": health.status if health else "unknown",
            "response_time_ms": health.response_time_ms if health else None,
            "last_check": health.last_check_at.isoformat() if health and health.last_check_at else None,
            "uptime_24h": health.uptime_percent_24h if health else None,
            "error_count_24h": health.error_count_24h if health else 0
        })
    
    # Summary
    summary = {
        "healthy": len([s for s in services_health if s["status"] == "healthy"]),
        "degraded": len([s for s in services_health if s["status"] == "degraded"]),
        "unhealthy": len([s for s in services_health if s["status"] == "unhealthy"]),
        "unknown": len([s for s in services_health if s["status"] == "unknown"])
    }
    
    return {
        "services": services_health,
        "summary": summary,
        "last_updated": datetime.utcnow().isoformat()
    }


@router.get("/health/{service_id}")
async def get_service_health(
    service_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get health status of a specific service."""
    if service_id not in SERVICE_REGISTRY:
        raise HTTPException(status_code=404, detail="Service not found")
    
    result = await db.execute(
        select(ServiceHealth).where(ServiceHealth.service_id == service_id)
    )
    health = result.scalar_one_or_none()
    
    service_info = SERVICE_REGISTRY[service_id]
    
    return {
        "service": {
            "id": service_id,
            "name": service_info["name"],
            "port": service_info["port"]
        },
        "health": {
            "status": health.status if health else "unknown",
            "response_time_ms": health.response_time_ms if health else None,
            "last_check": health.last_check_at.isoformat() if health and health.last_check_at else None,
            "cpu_usage": health.cpu_usage if health else None,
            "memory_usage": health.memory_usage if health else None,
            "disk_usage": health.disk_usage if health else None,
            "active_connections": health.active_connections if health else None,
            "request_rate": health.request_rate if health else None,
            "error_rate": health.error_rate if health else None,
            "version": health.version if health else None,
            "uptime_24h": health.uptime_percent_24h if health else None,
            "uptime_7d": health.uptime_percent_7d if health else None,
            "uptime_30d": health.uptime_percent_30d if health else None,
            "error_count_24h": health.error_count_24h if health else 0,
            "last_error": health.last_error if health else None,
            "details": health.health_details if health else None
        }
    }


@router.post("/health/{service_id}")
async def update_service_health(
    service_id: str,
    update: ServiceHealthUpdate,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Update service health status."""
    if service_id not in SERVICE_REGISTRY:
        raise HTTPException(status_code=404, detail="Service not found")
    
    service_info = SERVICE_REGISTRY[service_id]
    
    # Get or create health record
    result = await db.execute(
        select(ServiceHealth).where(ServiceHealth.service_id == service_id)
    )
    health = result.scalar_one_or_none()
    
    if not health:
        health = ServiceHealth(
            id=str(uuid.uuid4()),
            service_id=service_id,
            service_name=service_info["name"]
        )
        db.add(health)
    
    # Update fields
    health.status = update.status
    health.last_check_at = datetime.utcnow()
    
    if update.response_time_ms is not None:
        health.response_time_ms = update.response_time_ms
    if update.cpu_usage is not None:
        health.cpu_usage = update.cpu_usage
    if update.memory_usage is not None:
        health.memory_usage = update.memory_usage
    if update.disk_usage is not None:
        health.disk_usage = update.disk_usage
    if update.error_message:
        health.last_error = update.error_message
        health.error_count_24h = (health.error_count_24h or 0) + 1
    
    # Record history
    history = ServiceHealthHistory(
        id=str(uuid.uuid4()),
        service_id=service_id,
        status=update.status,
        response_time_ms=update.response_time_ms,
        cpu_usage=update.cpu_usage,
        memory_usage=update.memory_usage,
        error_rate=None,
        error_message=update.error_message
    )
    db.add(history)
    
    await db.commit()
    
    return {
        "message": "Health status updated",
        "service_id": service_id,
        "status": update.status
    }


@router.get("/health/{service_id}/history")
async def get_service_health_history(
    service_id: str,
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get service health history."""
    if service_id not in SERVICE_REGISTRY:
        raise HTTPException(status_code=404, detail="Service not found")
    
    since = datetime.utcnow() - timedelta(hours=hours)
    
    result = await db.execute(
        select(ServiceHealthHistory)
        .where(
            ServiceHealthHistory.service_id == service_id,
            ServiceHealthHistory.recorded_at >= since
        )
        .order_by(ServiceHealthHistory.recorded_at.desc())
    )
    history = result.scalars().all()
    
    return {
        "service_id": service_id,
        "time_period_hours": hours,
        "history": [
            {
                "id": str(h.id),
                "status": h.status,
                "response_time_ms": h.response_time_ms,
                "cpu_usage": h.cpu_usage,
                "memory_usage": h.memory_usage,
                "error_rate": h.error_rate,
                "error_message": h.error_message,
                "recorded_at": h.recorded_at.isoformat()
            }
            for h in history
        ],
        "total": len(history)
    }


# =============================================================================
# Service Actions
# =============================================================================

@router.post("/{service_id}/check")
async def check_service_health(
    service_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Perform an immediate health check on a service."""
    if service_id not in SERVICE_REGISTRY:
        raise HTTPException(status_code=404, detail="Service not found")
    
    service_info = SERVICE_REGISTRY[service_id]
    
    start_time = datetime.utcnow()
    status = "unknown"
    response_time_ms = None
    error_message = None
    
    try:
        async with httpx.AsyncClient(timeout=settings.health_check_timeout) as client:
            url = f"http://localhost:{service_info['port']}/health"
            response = await client.get(url)
            response_time_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
            
            if response.status_code == 200:
                status = "healthy"
            else:
                status = "degraded"
    except httpx.ConnectError:
        status = "unhealthy"
        error_message = "Connection refused"
    except httpx.TimeoutException:
        status = "unhealthy"
        error_message = "Health check timed out"
    except Exception as e:
        status = "unhealthy"
        error_message = str(e)
    
    # Update health record
    result = await db.execute(
        select(ServiceHealth).where(ServiceHealth.service_id == service_id)
    )
    health = result.scalar_one_or_none()
    
    if not health:
        health = ServiceHealth(
            id=str(uuid.uuid4()),
            service_id=service_id,
            service_name=service_info["name"]
        )
        db.add(health)
    
    health.status = status
    health.last_check_at = datetime.utcnow()
    health.response_time_ms = response_time_ms
    if error_message:
        health.last_error = error_message
    
    await db.commit()
    
    return {
        "service_id": service_id,
        "status": status,
        "response_time_ms": response_time_ms,
        "error_message": error_message,
        "checked_at": datetime.utcnow().isoformat()
    }


@router.post("/check-all")
async def check_all_services(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Perform immediate health check on all services."""
    results = []
    
    async with httpx.AsyncClient(timeout=settings.health_check_timeout) as client:
        for service_id, service_info in SERVICE_REGISTRY.items():
            start_time = datetime.utcnow()
            status = "unknown"
            response_time_ms = None
            error_message = None
            
            try:
                url = f"http://localhost:{service_info['port']}/health"
                response = await client.get(url)
                response_time_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
                
                if response.status_code == 200:
                    status = "healthy"
                else:
                    status = "degraded"
            except Exception as e:
                status = "unhealthy"
                error_message = str(e)
            
            results.append({
                "service_id": service_id,
                "name": service_info["name"],
                "status": status,
                "response_time_ms": response_time_ms,
                "error_message": error_message
            })
    
    summary = {
        "healthy": len([r for r in results if r["status"] == "healthy"]),
        "degraded": len([r for r in results if r["status"] == "degraded"]),
        "unhealthy": len([r for r in results if r["status"] == "unhealthy"])
    }
    
    return {
        "results": results,
        "summary": summary,
        "checked_at": datetime.utcnow().isoformat()
    }


# =============================================================================
# Service Statistics
# =============================================================================

@router.get("/stats/uptime")
async def get_uptime_stats(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get uptime statistics for all services."""
    result = await db.execute(select(ServiceHealth))
    health_records = result.scalars().all()
    
    uptime_stats = []
    for health in health_records:
        uptime_stats.append({
            "service_id": health.service_id,
            "service_name": health.service_name,
            "uptime_24h": health.uptime_percent_24h,
            "uptime_7d": health.uptime_percent_7d,
            "uptime_30d": health.uptime_percent_30d
        })
    
    return {
        "uptime_stats": uptime_stats,
        "timestamp": datetime.utcnow().isoformat()
    }


@router.get("/stats/performance")
async def get_performance_stats(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get performance statistics for all services."""
    result = await db.execute(select(ServiceHealth))
    health_records = result.scalars().all()
    
    perf_stats = []
    for health in health_records:
        perf_stats.append({
            "service_id": health.service_id,
            "service_name": health.service_name,
            "response_time_ms": health.response_time_ms,
            "cpu_usage": health.cpu_usage,
            "memory_usage": health.memory_usage,
            "request_rate": health.request_rate,
            "error_rate": health.error_rate
        })
    
    return {
        "performance_stats": perf_stats,
        "timestamp": datetime.utcnow().isoformat()
    }
