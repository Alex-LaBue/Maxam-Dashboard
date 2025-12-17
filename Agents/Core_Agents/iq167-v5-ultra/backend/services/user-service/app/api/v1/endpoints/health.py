"""
=============================================================================
IQ-167 V5.0 ULTRA - Health Check Endpoints
=============================================================================
© 2024-2025 Maxam Capital Management LLC
Health and readiness check endpoints
=============================================================================
"""

from datetime import datetime, timezone

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.db.database import check_database_connection
from app.db.redis import check_redis_connection
from app.schemas.user import HealthResponse, ReadyResponse

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check",
    description="Basic health check endpoint.",
)
async def health_check() -> HealthResponse:
    """Basic health check."""
    return HealthResponse(
        status="healthy",
        service=settings.SERVICE_NAME,
        version=settings.SERVICE_VERSION,
        timestamp=datetime.now(timezone.utc),
    )


@router.get(
    "/ready",
    response_model=ReadyResponse,
    summary="Readiness check",
    description="Check if service is ready to accept requests.",
)
async def readiness_check() -> JSONResponse:
    """Readiness check with dependency checks."""
    checks = {}
    all_healthy = True

    # Check database
    try:
        db_healthy = await check_database_connection()
        checks["database"] = {
            "status": "healthy" if db_healthy else "unhealthy",
        }
        if not db_healthy:
            all_healthy = False
    except Exception as e:
        checks["database"] = {
            "status": "unhealthy",
            "error": str(e),
        }
        all_healthy = False

    # Check Redis
    try:
        redis_healthy = await check_redis_connection()
        checks["redis"] = {
            "status": "healthy" if redis_healthy else "unhealthy",
        }
        if not redis_healthy:
            all_healthy = False
    except Exception as e:
        checks["redis"] = {
            "status": "unhealthy",
            "error": str(e),
        }
        all_healthy = False

    response = ReadyResponse(
        status="ready" if all_healthy else "not_ready",
        checks=checks,
    )

    return JSONResponse(
        content=response.model_dump(),
        status_code=status.HTTP_200_OK if all_healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
    )


@router.get(
    "/live",
    summary="Liveness check",
    description="Simple liveness probe.",
)
async def liveness_check() -> dict:
    """Liveness check for Kubernetes."""
    return {"status": "alive"}
