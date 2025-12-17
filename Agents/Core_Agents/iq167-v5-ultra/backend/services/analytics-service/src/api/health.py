"""
Health check endpoints for analytics service.
"""
import logging
from datetime import datetime
from typing import Any, Dict

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.core.redis import redis_client
from src.core.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Health"])

# Track service start time
_start_time = datetime.utcnow()


@router.get("/health")
async def health_check() -> Dict[str, Any]:
    """Basic health check."""
    return {
        "status": "healthy",
        "service": settings.service_name,
        "version": settings.service_version,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/ready")
async def readiness_check(
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """Readiness check with dependency verification."""
    checks = {
        "database": False,
        "redis": False,
    }
    
    # Check database
    try:
        await session.execute(text("SELECT 1"))
        checks["database"] = True
    except Exception as e:
        logger.error(f"Database check failed: {e}")
    
    # Check Redis
    try:
        if redis_client.client:
            await redis_client.client.ping()
            checks["redis"] = True
    except Exception as e:
        logger.error(f"Redis check failed: {e}")
    
    all_healthy = all(checks.values())
    
    return {
        "status": "ready" if all_healthy else "not_ready",
        "checks": checks,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/live")
async def liveness_check() -> Dict[str, Any]:
    """Liveness check with uptime."""
    uptime = (datetime.utcnow() - _start_time).total_seconds()
    
    return {
        "status": "alive",
        "uptime_seconds": uptime,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/metrics/service")
async def service_metrics() -> Dict[str, Any]:
    """Get service metrics."""
    return {
        "service": settings.service_name,
        "version": settings.service_version,
        "environment": settings.environment,
        "uptime_seconds": (datetime.utcnow() - _start_time).total_seconds(),
        "config": {
            "snapshot_interval_minutes": settings.snapshot_interval_minutes,
            "retention_days_raw": settings.retention_days_raw,
            "retention_days_aggregated": settings.retention_days_aggregated,
        },
    }
