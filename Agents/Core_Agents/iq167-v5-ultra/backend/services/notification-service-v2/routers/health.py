"""
IQ-167 V5.0 ULTRA - Notification Service Health Router

Health check endpoints for service monitoring.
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
    health_status = {
        "status": "healthy",
        "service": settings.service_name,
        "version": settings.service_version,
        "timestamp": datetime.utcnow().isoformat(),
        "checks": {}
    }
    
    # Database check
    try:
        await db.execute(text("SELECT 1"))
        health_status["checks"]["database"] = {"status": "healthy"}
    except Exception as e:
        health_status["checks"]["database"] = {"status": "unhealthy", "error": str(e)}
        health_status["status"] = "degraded"
    
    # Channel checks
    health_status["checks"]["channels"] = {
        "email": "enabled" if settings.smtp_enabled else "disabled",
        "sms": "enabled" if settings.sms_enabled else "disabled",
        "push": "enabled" if settings.push_enabled else "disabled",
        "slack": "enabled" if settings.slack_enabled else "disabled",
        "discord": "enabled" if settings.discord_enabled else "disabled",
        "telegram": "enabled" if settings.telegram_enabled else "disabled",
        "webhook": "enabled" if settings.webhook_enabled else "disabled"
    }
    
    return health_status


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
        "service": settings.service_name,
        "timestamp": datetime.utcnow().isoformat()
    }
