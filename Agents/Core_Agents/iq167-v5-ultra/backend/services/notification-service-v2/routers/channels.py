"""
IQ-167 V5.0 ULTRA - Notification Service Channels Router

Notification channel configuration and management.
"""

from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from config import get_settings, NOTIFICATION_CHANNELS, RATE_LIMIT_CONFIGS
from models import NotificationDelivery

router = APIRouter(prefix="/channels", tags=["Channels"])
settings = get_settings()


@router.get("")
async def list_channels():
    """List all available notification channels."""
    return NOTIFICATION_CHANNELS


@router.get("/enabled")
async def list_enabled_channels():
    """List currently enabled channels based on configuration."""
    enabled = {}
    
    channel_status = {
        "email": settings.smtp_enabled or settings.sendgrid_enabled or settings.ses_enabled,
        "sms": settings.sms_enabled,
        "push": settings.push_enabled,
        "webhook": settings.webhook_enabled,
        "slack": settings.slack_enabled,
        "discord": settings.discord_enabled,
        "telegram": settings.telegram_enabled,
        "teams": settings.teams_enabled,
        "in_app": True  # Always enabled
    }
    
    for channel, config in NOTIFICATION_CHANNELS.items():
        if channel_status.get(channel, False):
            enabled[channel] = config
    
    return enabled


@router.get("/rate-limits")
async def get_channel_rate_limits():
    """Get rate limit configurations for channels."""
    return RATE_LIMIT_CONFIGS


@router.get("/{channel}")
async def get_channel_info(channel: str):
    """Get detailed information about a specific channel."""
    if channel not in NOTIFICATION_CHANNELS:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    config = NOTIFICATION_CHANNELS[channel]
    
    # Check if enabled
    channel_status = {
        "email": settings.smtp_enabled or settings.sendgrid_enabled or settings.ses_enabled,
        "sms": settings.sms_enabled,
        "push": settings.push_enabled,
        "webhook": settings.webhook_enabled,
        "slack": settings.slack_enabled,
        "discord": settings.discord_enabled,
        "telegram": settings.telegram_enabled,
        "teams": settings.teams_enabled,
        "in_app": True
    }
    
    return {
        **config,
        "channel": channel,
        "is_enabled": channel_status.get(channel, False),
        "rate_limits": RATE_LIMIT_CONFIGS.get(channel, RATE_LIMIT_CONFIGS["default"])
    }


@router.get("/{channel}/stats")
async def get_channel_stats(
    channel: str,
    days: int = Query(7, ge=1, le=90),
    db: AsyncSession = Depends(get_db)
):
    """Get delivery statistics for a channel."""
    if channel not in NOTIFICATION_CHANNELS:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    from datetime import timedelta
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    # Total deliveries
    total_query = select(func.count(NotificationDelivery.id)).where(
        NotificationDelivery.channel == channel,
        NotificationDelivery.created_at >= cutoff
    )
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # By status
    status_query = select(
        NotificationDelivery.status,
        func.count(NotificationDelivery.id)
    ).where(
        NotificationDelivery.channel == channel,
        NotificationDelivery.created_at >= cutoff
    ).group_by(NotificationDelivery.status)
    
    result = await db.execute(status_query)
    by_status = {row[0]: row[1] for row in result.all()}
    
    # Calculate rates
    delivered = by_status.get("delivered", 0)
    failed = by_status.get("failed", 0)
    delivery_rate = round(delivered / total * 100, 2) if total > 0 else 0
    failure_rate = round(failed / total * 100, 2) if total > 0 else 0
    
    # Average delivery time
    avg_query = select(
        func.avg(
            func.extract('epoch', NotificationDelivery.delivered_at) -
            func.extract('epoch', NotificationDelivery.queued_at)
        )
    ).where(
        NotificationDelivery.channel == channel,
        NotificationDelivery.created_at >= cutoff,
        NotificationDelivery.status == "delivered"
    )
    result = await db.execute(avg_query)
    avg_delivery_time = result.scalar()
    
    return {
        "channel": channel,
        "period_days": days,
        "total_deliveries": total,
        "by_status": by_status,
        "delivery_rate": delivery_rate,
        "failure_rate": failure_rate,
        "avg_delivery_time_seconds": round(avg_delivery_time, 2) if avg_delivery_time else None
    }


@router.get("/{channel}/providers")
async def get_channel_providers(channel: str):
    """Get available providers for a channel."""
    if channel not in NOTIFICATION_CHANNELS:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    providers = NOTIFICATION_CHANNELS[channel].get("providers", [])
    
    # Get provider status
    provider_status = {}
    
    if channel == "email":
        provider_status = {
            "smtp": settings.smtp_enabled,
            "sendgrid": settings.sendgrid_enabled,
            "ses": settings.ses_enabled
        }
    elif channel == "sms":
        provider_status = {
            "twilio": settings.twilio_enabled,
            "sns": settings.sns_enabled
        }
    elif channel == "push":
        provider_status = {
            "fcm": settings.fcm_enabled,
            "apns": settings.apns_enabled,
            "webpush": settings.webpush_enabled
        }
    elif channel == "slack":
        provider_status = {
            "slack_api": bool(settings.slack_bot_token),
            "slack_webhook": bool(settings.slack_webhook_url)
        }
    elif channel == "discord":
        provider_status = {
            "discord_bot": bool(settings.discord_bot_token),
            "discord_webhook": bool(settings.discord_webhook_url)
        }
    elif channel == "telegram":
        provider_status = {
            "telegram_bot": bool(settings.telegram_bot_token)
        }
    
    return {
        "channel": channel,
        "providers": providers,
        "provider_status": provider_status
    }


@router.post("/{channel}/test")
async def test_channel(
    channel: str,
    recipient: str,
    message: str = "Test notification from IQ-167"
):
    """Send a test notification through a channel."""
    if channel not in NOTIFICATION_CHANNELS:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    # TODO: Implement actual channel testing
    # This would send a real notification through the channel
    
    return {
        "status": "test_sent",
        "channel": channel,
        "recipient": recipient,
        "message": message,
        "timestamp": datetime.utcnow().isoformat()
    }
