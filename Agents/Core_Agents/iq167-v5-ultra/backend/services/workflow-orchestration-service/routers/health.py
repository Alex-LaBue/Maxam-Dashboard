"""
IQ-167 V5.0 ULTRA - Workflow Orchestration Service Health Router

Health check and status endpoints.
"""

from datetime import datetime
from typing import Dict, Any

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from config import get_settings

router = APIRouter(prefix="/health", tags=["Health"])
settings = get_settings()


@router.get("")
async def health_check(db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    """Comprehensive health check."""
    checks = {
        "database": False,
        "scheduler": settings.SCHEDULER_ENABLED
    }
    
    # Check database
    try:
        await db.execute(text("SELECT 1"))
        checks["database"] = True
    except Exception:
        pass
    
    all_healthy = all(v for v in checks.values() if isinstance(v, bool))
    
    return {
        "status": "healthy" if all_healthy else "degraded",
        "service": settings.SERVICE_NAME,
        "version": settings.SERVICE_VERSION,
        "timestamp": datetime.utcnow().isoformat(),
        "checks": checks
    }


@router.get("/live")
async def liveness_probe() -> Dict[str, Any]:
    """Kubernetes liveness probe."""
    return {
        "status": "alive",
        "timestamp": datetime.utcnow().isoformat()
    }


@router.get("/ready")
async def readiness_probe(db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    """Kubernetes readiness probe."""
    try:
        await db.execute(text("SELECT 1"))
        return {
            "status": "ready",
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        return {
            "status": "not_ready",
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }


@router.get("/startup")
async def startup_probe() -> Dict[str, Any]:
    """Kubernetes startup probe."""
    return {
        "status": "started",
        "service": settings.SERVICE_NAME,
        "timestamp": datetime.utcnow().isoformat()
    }
