"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Health Check Router.
"""

from datetime import datetime
from typing import Dict, Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from database import get_db
from redis_client import redis_client
from config import settings

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("")
async def health_check(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Comprehensive health check."""
    health = {
        "status": "healthy",
        "service": settings.SERVICE_NAME,
        "version": settings.SERVICE_VERSION,
        "timestamp": datetime.utcnow().isoformat(),
        "checks": {}
    }
    
    # Check database
    try:
        await db.execute(text("SELECT 1"))
        health["checks"]["database"] = {"status": "healthy"}
    except Exception as e:
        health["checks"]["database"] = {"status": "unhealthy", "error": str(e)}
        health["status"] = "degraded"
    
    # Check Redis
    try:
        if await redis_client.ping():
            health["checks"]["redis"] = {"status": "healthy"}
        else:
            health["checks"]["redis"] = {"status": "unhealthy"}
            health["status"] = "degraded"
    except Exception as e:
        health["checks"]["redis"] = {"status": "unhealthy", "error": str(e)}
        health["status"] = "degraded"
    
    return health


@router.get("/live")
async def liveness() -> Dict[str, str]:
    """Kubernetes liveness probe."""
    return {"status": "alive"}


@router.get("/ready")
async def readiness(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, str]:
    """Kubernetes readiness probe."""
    # Check database
    await db.execute(text("SELECT 1"))
    
    # Check Redis
    if not await redis_client.ping():
        raise Exception("Redis not ready")
    
    return {"status": "ready"}
