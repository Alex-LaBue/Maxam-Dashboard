"""
Health Check API

Health, readiness, and liveness probes.
"""

from datetime import datetime

from fastapi import APIRouter, Response
from sqlalchemy import text

from src.core.database import get_session_factory
from src.core.redis import get_redis
from src.models import HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Basic health check."""
    return HealthResponse(
        status="healthy",
        service="portfolio-service",
        version="5.0.0",
        timestamp=datetime.utcnow(),
    )


@router.get("/ready")
async def readiness_check(response: Response) -> dict:
    """Readiness probe - checks all dependencies."""
    checks = {
        "database": False,
        "redis": False,
    }
    
    # Check database
    try:
        session_factory = get_session_factory()
        async with session_factory() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = True
    except Exception:
        pass
    
    # Check Redis
    try:
        redis = get_redis()
        await redis.ping()
        checks["redis"] = True
    except Exception:
        pass
    
    # Determine overall status
    all_healthy = all(checks.values())
    
    if not all_healthy:
        response.status_code = 503
    
    return {
        "status": "ready" if all_healthy else "not_ready",
        "checks": checks,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/live")
async def liveness_check() -> dict:
    """Liveness probe - basic service check."""
    return {
        "status": "alive",
        "timestamp": datetime.utcnow().isoformat(),
    }
