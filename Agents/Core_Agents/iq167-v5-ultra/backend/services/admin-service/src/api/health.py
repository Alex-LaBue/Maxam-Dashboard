"""
IQ-167 V5.0 ULTRA - Admin Service Health Endpoints
"""

from datetime import datetime
from typing import Dict, Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

from src.core.config import settings

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    timestamp: str


class ReadinessResponse(BaseModel):
    status: str
    checks: Dict[str, bool]
    timestamp: str


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Basic health check endpoint."""
    return HealthResponse(
        status="healthy",
        service=settings.SERVICE_NAME,
        version=settings.SERVICE_VERSION,
        timestamp=datetime.utcnow().isoformat()
    )


@router.get("/ready", response_model=ReadinessResponse)
async def readiness_check(request: Request):
    """Readiness check with dependency verification."""
    checks = {
        "database": False,
        "redis": False
    }
    
    # Check Redis
    try:
        if hasattr(request.app.state, 'redis'):
            checks["redis"] = await request.app.state.redis.ping()
    except Exception:
        pass
    
    # Check Database
    try:
        from src.core.database import check_database_connection
        checks["database"] = await check_database_connection()
    except Exception:
        pass
    
    all_healthy = all(checks.values())
    
    return ReadinessResponse(
        status="ready" if all_healthy else "degraded",
        checks=checks,
        timestamp=datetime.utcnow().isoformat()
    )


@router.get("/live")
async def liveness_check():
    """Liveness check endpoint."""
    return {
        "status": "alive",
        "timestamp": datetime.utcnow().isoformat()
    }


@router.get("/metrics/service")
async def service_metrics(request: Request):
    """Service-specific metrics."""
    return {
        "service": settings.SERVICE_NAME,
        "version": settings.SERVICE_VERSION,
        "environment": settings.ENVIRONMENT,
        "uptime_check": datetime.utcnow().isoformat()
    }
