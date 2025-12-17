"""
IQ-167 V5.0 ULTRA - Wallet Service Health Router
"""

from datetime import datetime
from typing import Dict, Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db_session, check_database_connection
from redis_client import redis_manager
from config import settings

router = APIRouter()


@router.get("/health")
async def health_check() -> Dict[str, Any]:
    """Basic health check endpoint."""
    return {
        "status": "healthy",
        "service": settings.SERVICE_NAME,
        "version": "5.0.0",
        "timestamp": datetime.utcnow().isoformat()
    }


@router.get("/health/detailed")
async def detailed_health_check(
    db: AsyncSession = Depends(get_db_session)
) -> Dict[str, Any]:
    """Detailed health check with dependency status."""
    checks = {
        "service": settings.SERVICE_NAME,
        "version": "5.0.0",
        "timestamp": datetime.utcnow().isoformat(),
        "dependencies": {}
    }
    
    overall_healthy = True
    
    # Database check
    try:
        db_healthy = await check_database_connection()
        checks["dependencies"]["database"] = {
            "status": "healthy" if db_healthy else "unhealthy",
            "type": "postgresql"
        }
        if not db_healthy:
            overall_healthy = False
    except Exception as e:
        checks["dependencies"]["database"] = {
            "status": "unhealthy",
            "error": str(e)
        }
        overall_healthy = False
    
    # Redis check
    try:
        await redis_manager.redis.ping()
        checks["dependencies"]["redis"] = {
            "status": "healthy",
            "type": "redis"
        }
    except Exception as e:
        checks["dependencies"]["redis"] = {
            "status": "unhealthy",
            "error": str(e)
        }
        overall_healthy = False
    
    checks["status"] = "healthy" if overall_healthy else "degraded"
    
    return checks


@router.get("/ready")
async def readiness_check(
    db: AsyncSession = Depends(get_db_session)
) -> Dict[str, Any]:
    """Kubernetes readiness probe."""
    db_ready = await check_database_connection()
    
    try:
        await redis_manager.redis.ping()
        redis_ready = True
    except:
        redis_ready = False
    
    ready = db_ready and redis_ready
    
    return {
        "ready": ready,
        "database": db_ready,
        "redis": redis_ready
    }


@router.get("/live")
async def liveness_check() -> Dict[str, str]:
    """Kubernetes liveness probe."""
    return {"status": "alive"}
