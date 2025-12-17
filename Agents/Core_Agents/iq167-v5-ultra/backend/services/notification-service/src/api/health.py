"""
Health check API endpoints.
"""
import logging
from datetime import datetime

from fastapi import APIRouter, Response

from src.core.config import settings
from src.core.redis import redis_client

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])

# Track startup time
_startup_time = datetime.utcnow()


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
    """Readiness check with dependency verification."""
    checks = {
        "database": False,
        "redis": False,
    }
    
    # Check Redis
    try:
        await redis_client.set("health_check", "ok", ttl=10)
        checks["redis"] = True
    except Exception as e:
        logger.warning(f"Redis health check failed: {e}")
    
    # Check database
    try:
        from src.core.database import engine
        async with engine.connect() as conn:
            await conn.execute("SELECT 1")
        checks["database"] = True
    except Exception as e:
        logger.warning(f"Database health check failed: {e}")
    
    all_healthy = all(checks.values())
    
    return Response(
        content={
            "status": "ready" if all_healthy else "not_ready",
            "checks": checks,
            "timestamp": datetime.utcnow().isoformat(),
        }.__str__(),
        status_code=200 if all_healthy else 503,
        media_type="application/json",
    )


@router.get("/live")
async def liveness_check():
    """Liveness check."""
    return {
        "status": "alive",
        "uptime_seconds": (datetime.utcnow() - _startup_time).total_seconds(),
    }


@router.get("/metrics")
async def metrics():
    """Service metrics."""
    # Get queue lengths
    email_queue = await redis_client.get_queue_length("email")
    push_queue = await redis_client.get_queue_length("push")
    sms_queue = await redis_client.get_queue_length("sms")
    
    return {
        "service": settings.service_name,
        "version": settings.service_version,
        "uptime_seconds": (datetime.utcnow() - _startup_time).total_seconds(),
        "queues": {
            "email": email_queue,
            "push": push_queue,
            "sms": sms_queue,
        },
        "providers": {
            "email": "sendgrid" if settings.sendgrid_enabled else "smtp",
            "push_firebase": settings.firebase_enabled,
            "push_apns": settings.apns_enabled,
            "sms_twilio": settings.twilio_enabled,
            "slack": settings.slack_enabled,
            "telegram": settings.telegram_enabled,
            "discord": settings.discord_enabled,
        },
    }
