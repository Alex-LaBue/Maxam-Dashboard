"""
IQ-167 V5.0 ULTRA - ML Training Service Health Router
Health check and readiness endpoints.
"""

from datetime import datetime
from typing import Dict, Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db_session, check_database_connection
from redis_client import redis_manager

router = APIRouter()


@router.get("/health")
async def health_check() -> Dict[str, Any]:
    """Basic health check."""
    return {
        "status": "healthy",
        "service": "ml-training-service",
        "timestamp": datetime.utcnow().isoformat()
    }


@router.get("/ready")
async def readiness_check(
    db: AsyncSession = Depends(get_db_session)
) -> Dict[str, Any]:
    """Readiness check with dependency verification."""
    checks = {
        "database": False,
        "redis": False
    }
    
    # Check database
    try:
        checks["database"] = await check_database_connection()
    except Exception:
        pass
    
    # Check Redis
    try:
        await redis_manager.redis.ping()
        checks["redis"] = True
    except Exception:
        pass
    
    all_healthy = all(checks.values())
    
    return {
        "status": "ready" if all_healthy else "degraded",
        "checks": checks,
        "timestamp": datetime.utcnow().isoformat()
    }


@router.get("/live")
async def liveness_check() -> Dict[str, str]:
    """Kubernetes liveness probe."""
    return {"status": "alive"}
