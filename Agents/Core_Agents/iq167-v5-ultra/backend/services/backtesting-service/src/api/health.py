"""
Health check API endpoints.
"""
import logging
from datetime import datetime

from fastapi import APIRouter

from src.core.config import settings
from src.core.redis import redis_client

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])

START_TIME = datetime.utcnow()


@router.get("/health")
async def health_check():
    """Basic health check."""
    return {
        "status": "healthy",
        "service": settings.service_name,
        "version": settings.service_version,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/ready")
async def readiness_check():
    """Readiness check including dependencies."""
    checks = {
        "redis": False,
        "database": False,
    }
    
    # Check Redis
    try:
        await redis_client.client.ping()
        checks["redis"] = True
    except Exception as e:
        logger.warning(f"Redis check failed: {e}")
    
    # Check database
    try:
        from src.core.database import engine
        async with engine.connect() as conn:
            await conn.execute("SELECT 1")
        checks["database"] = True
    except Exception as e:
        logger.warning(f"Database check failed: {e}")
    
    all_healthy = all(checks.values())
    
    return {
        "status": "ready" if all_healthy else "not_ready",
        "checks": checks,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/live")
async def liveness_check():
    """Liveness check."""
    uptime = (datetime.utcnow() - START_TIME).total_seconds()
    
    return {
        "status": "alive",
        "uptime_seconds": uptime,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/metrics/queue")
async def queue_metrics():
    """Get backtest queue metrics."""
    queue_length = await redis_client.get_queue_length()
    running_count = await redis_client.get_running_count()
    
    return {
        "queue_length": queue_length,
        "running_backtests": running_count,
        "max_concurrent": settings.max_concurrent_backtests,
        "capacity_available": settings.max_concurrent_backtests - running_count,
    }
