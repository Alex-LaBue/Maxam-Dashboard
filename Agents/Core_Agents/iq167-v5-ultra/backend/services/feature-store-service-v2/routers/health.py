"""
IQ-167 V5.0 ULTRA - Feature Store Service Health Router

Health check endpoints for Kubernetes probes and monitoring.
"""

from datetime import datetime
from typing import Dict, Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from database import get_db
from redis_client import get_redis, FeatureStoreRedisClient
from config import get_settings

router = APIRouter()
settings = get_settings()


@router.get("/health")
async def health_check(
    db: AsyncSession = Depends(get_db),
    redis: FeatureStoreRedisClient = Depends(get_redis)
) -> Dict[str, Any]:
    """
    Comprehensive health check.
    
    Returns status of all dependencies.
    """
    health_status = {
        "service": settings.SERVICE_NAME,
        "version": settings.SERVICE_VERSION,
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "checks": {}
    }
    
    # Check database
    try:
        await db.execute(text("SELECT 1"))
        health_status["checks"]["database"] = {
            "status": "healthy",
            "type": "postgresql"
        }
    except Exception as e:
        health_status["checks"]["database"] = {
            "status": "unhealthy",
            "error": str(e)
        }
        health_status["status"] = "unhealthy"
    
    # Check Redis (online store)
    try:
        redis_ok = await redis.ping()
        if redis_ok:
            online_stats = await redis.get_online_store_stats()
            health_status["checks"]["redis"] = {
                "status": "healthy",
                "type": "online_store",
                "used_memory": online_stats.get("used_memory_human", "unknown")
            }
        else:
            health_status["checks"]["redis"] = {
                "status": "unhealthy",
                "error": "ping failed"
            }
            health_status["status"] = "degraded"
    except Exception as e:
        health_status["checks"]["redis"] = {
            "status": "unhealthy",
            "error": str(e)
        }
        health_status["status"] = "degraded"
    
    return health_status


@router.get("/health/live")
async def liveness_probe() -> Dict[str, str]:
    """
    Kubernetes liveness probe.
    
    Returns OK if service is running.
    """
    return {"status": "ok"}


@router.get("/health/ready")
async def readiness_probe(
    db: AsyncSession = Depends(get_db),
    redis: FeatureStoreRedisClient = Depends(get_redis)
) -> Dict[str, str]:
    """
    Kubernetes readiness probe.
    
    Returns OK if service is ready to accept traffic.
    """
    # Check database
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        return {"status": "not_ready", "reason": "database unavailable"}
    
    # Check Redis
    try:
        if not await redis.ping():
            return {"status": "not_ready", "reason": "redis unavailable"}
    except Exception:
        return {"status": "not_ready", "reason": "redis unavailable"}
    
    return {"status": "ready"}
