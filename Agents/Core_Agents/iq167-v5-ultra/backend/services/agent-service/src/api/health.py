"""
Health Check Endpoints

Provides health, readiness, and liveness probes.
"""

from datetime import datetime
from typing import Any, Dict

from fastapi import APIRouter, Response, status

from src.core.config import settings

router = APIRouter()


@router.get("/health")
async def health_check() -> Dict[str, Any]:
    """Basic health check."""
    return {
        "status": "healthy",
        "service": "agent-service",
        "version": "5.0.0",
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/ready")
async def readiness_check(response: Response) -> Dict[str, Any]:
    """
    Readiness probe.
    
    Checks if the service is ready to accept traffic.
    """
    checks = {}
    all_healthy = True
    
    # Check database
    try:
        from src.core.database import get_session_factory
        factory = get_session_factory()
        async with factory() as session:
            await session.execute("SELECT 1")
        checks["database"] = {"status": "healthy"}
    except Exception as e:
        checks["database"] = {"status": "unhealthy", "error": str(e)}
        all_healthy = False
    
    # Check Redis
    try:
        from src.core.redis import get_redis
        redis = get_redis()
        await redis.ping()
        checks["redis"] = {"status": "healthy"}
    except Exception as e:
        checks["redis"] = {"status": "unhealthy", "error": str(e)}
        all_healthy = False
    
    # Check orchestrator
    try:
        from src.main import get_orchestrator
        orchestrator = get_orchestrator()
        checks["orchestrator"] = {
            "status": "healthy" if orchestrator.status == "running" else "degraded",
            "agent_count": orchestrator.agent_count,
        }
    except Exception as e:
        checks["orchestrator"] = {"status": "unhealthy", "error": str(e)}
        all_healthy = False
    
    if not all_healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    
    return {
        "status": "ready" if all_healthy else "not_ready",
        "checks": checks,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/live")
async def liveness_check() -> Dict[str, str]:
    """Liveness probe."""
    return {"status": "alive"}


@router.get("/metrics")
async def metrics() -> Response:
    """Prometheus metrics endpoint."""
    from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
    
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )
