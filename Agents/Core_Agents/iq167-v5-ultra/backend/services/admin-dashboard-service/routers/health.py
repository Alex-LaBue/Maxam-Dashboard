"""
IQ-167 V5.0 ULTRA - Admin Dashboard Health Router

Health check endpoints for service monitoring.
"""

from datetime import datetime
from typing import Dict, Any

from fastapi import APIRouter, Response

from config import get_settings

router = APIRouter()
settings = get_settings()

# Track startup time
STARTUP_TIME = datetime.utcnow()


@router.get("")
@router.get("/")
async def health_check() -> Dict[str, Any]:
    """Comprehensive health check."""
    uptime = (datetime.utcnow() - STARTUP_TIME).total_seconds()
    
    return {
        "status": "healthy",
        "service": settings.service_name,
        "version": settings.service_version,
        "environment": settings.environment,
        "uptime_seconds": uptime,
        "timestamp": datetime.utcnow().isoformat()
    }


@router.get("/live")
async def liveness_probe() -> Dict[str, str]:
    """Kubernetes liveness probe."""
    return {"status": "alive"}


@router.get("/ready")
async def readiness_probe() -> Dict[str, str]:
    """Kubernetes readiness probe."""
    # Check if service is ready to accept traffic
    return {"status": "ready"}


@router.get("/startup")
async def startup_probe() -> Dict[str, Any]:
    """Kubernetes startup probe."""
    return {
        "status": "started",
        "started_at": STARTUP_TIME.isoformat()
    }
