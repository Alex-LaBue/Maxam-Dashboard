"""
User notification preferences API endpoints.
"""
import logging
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.core.redis import redis_client
from src.models import UserNotificationPreference, NotificationCategory

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/preferences", tags=["Preferences"])


# Request/Response Models

class ChannelPreferences(BaseModel):
    """Channel preferences."""
    email_enabled: bool = True
    push_enabled: bool = True
    sms_enabled: bool = False
    in_app_enabled: bool = True
    webhook_enabled: bool = False
    slack_enabled: bool = False
    telegram_enabled: bool = False
    discord_enabled: bool = False


class QuietHoursSettings(BaseModel):
    """Quiet hours settings."""
    enabled: bool = False
    start: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")  # HH:MM
    end: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")


class DigestSettings(BaseModel):
    """Digest settings."""
    enabled: bool = False
    frequency: str = Field(default="daily", pattern=r"^(daily|weekly)$")
    time: str = Field(default="09:00", pattern=r"^\d{2}:\d{2}$")


class ContactInfo(BaseModel):
    """Contact information."""
    email_address: Optional[str] = None
    phone_number: Optional[str] = None
    slack_user_id: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    discord_user_id: Optional[str] = None


class CategoryPreference(BaseModel):
    """Category-specific preferences."""
    enabled: bool = True
    channels: Optional[List[str]] = None
    priority_threshold: Optional[str] = None


class UpdatePreferencesRequest(BaseModel):
    """Request to update preferences."""
    notifications_enabled: Optional[bool] = None
    timezone: Optional[str] = None
    channels: Optional[ChannelPreferences] = None
    quiet_hours: Optional[QuietHoursSettings] = None
    digest: Optional[DigestSettings] = None
    contact: Optional[ContactInfo] = None
    category_preferences: Optional[Dict[str, CategoryPreference]] = None
    alert_preferences: Optional[Dict[str, Dict[str, Any]]] = None


class PreferencesResponse(BaseModel):
    """Preferences response."""
    user_id: str
    notifications_enabled: bool
    timezone: str
    channels: ChannelPreferences
    quiet_hours: QuietHoursSettings
    digest: DigestSettings
    contact: ContactInfo
    category_preferences: Optional[Dict[str, Any]]
    alert_preferences: Optional[Dict[str, Any]]


# Endpoints

@router.get("/{user_id}")
async def get_preferences(
    user_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Get user notification preferences."""
    result = await session.execute(
        select(UserNotificationPreference).where(
            UserNotificationPreference.user_id == UUID(user_id)
        )
    )
    prefs = result.scalar_one_or_none()
    
    if not prefs:
        # Return default preferences
        return PreferencesResponse(
            user_id=user_id,
            notifications_enabled=True,
            timezone="UTC",
            channels=ChannelPreferences(),
            quiet_hours=QuietHoursSettings(),
            digest=DigestSettings(),
            contact=ContactInfo(),
            category_preferences=None,
            alert_preferences=None,
        )
    
    return PreferencesResponse(
        user_id=str(prefs.user_id),
        notifications_enabled=prefs.notifications_enabled,
        timezone=prefs.timezone,
        channels=ChannelPreferences(
            email_enabled=prefs.email_enabled,
            push_enabled=prefs.push_enabled,
            sms_enabled=prefs.sms_enabled,
            in_app_enabled=prefs.in_app_enabled,
            webhook_enabled=prefs.webhook_enabled,
            slack_enabled=prefs.slack_enabled,
            telegram_enabled=prefs.telegram_enabled,
            discord_enabled=prefs.discord_enabled,
        ),
        quiet_hours=QuietHoursSettings(
            enabled=prefs.quiet_hours_enabled,
            start=prefs.quiet_hours_start,
            end=prefs.quiet_hours_end,
        ),
        digest=DigestSettings(
            enabled=prefs.digest_enabled,
            frequency=prefs.digest_frequency,
            time=prefs.digest_time,
        ),
        contact=ContactInfo(
            email_address=prefs.email_address,
            phone_number=prefs.phone_number,
            slack_user_id=prefs.slack_user_id,
            telegram_chat_id=prefs.telegram_chat_id,
            discord_user_id=prefs.discord_user_id,
        ),
        category_preferences=prefs.category_preferences,
        alert_preferences=prefs.alert_preferences,
    )


@router.put("/{user_id}")
async def update_preferences(
    user_id: str,
    request: UpdatePreferencesRequest,
    session: AsyncSession = Depends(get_session),
):
    """Update user notification preferences."""
    result = await session.execute(
        select(UserNotificationPreference).where(
            UserNotificationPreference.user_id == UUID(user_id)
        )
    )
    prefs = result.scalar_one_or_none()
    
    if not prefs:
        # Create new preferences
        prefs = UserNotificationPreference(
            id=uuid4(),
            user_id=UUID(user_id),
        )
        session.add(prefs)
    
    # Update fields
    if request.notifications_enabled is not None:
        prefs.notifications_enabled = request.notifications_enabled
    
    if request.timezone is not None:
        prefs.timezone = request.timezone
    
    if request.channels:
        prefs.email_enabled = request.channels.email_enabled
        prefs.push_enabled = request.channels.push_enabled
        prefs.sms_enabled = request.channels.sms_enabled
        prefs.in_app_enabled = request.channels.in_app_enabled
        prefs.webhook_enabled = request.channels.webhook_enabled
        prefs.slack_enabled = request.channels.slack_enabled
        prefs.telegram_enabled = request.channels.telegram_enabled
        prefs.discord_enabled = request.channels.discord_enabled
    
    if request.quiet_hours:
        prefs.quiet_hours_enabled = request.quiet_hours.enabled
        prefs.quiet_hours_start = request.quiet_hours.start
        prefs.quiet_hours_end = request.quiet_hours.end
    
    if request.digest:
        prefs.digest_enabled = request.digest.enabled
        prefs.digest_frequency = request.digest.frequency
        prefs.digest_time = request.digest.time
    
    if request.contact:
        if request.contact.email_address is not None:
            prefs.email_address = request.contact.email_address
        if request.contact.phone_number is not None:
            prefs.phone_number = request.contact.phone_number
        if request.contact.slack_user_id is not None:
            prefs.slack_user_id = request.contact.slack_user_id
        if request.contact.telegram_chat_id is not None:
            prefs.telegram_chat_id = request.contact.telegram_chat_id
        if request.contact.discord_user_id is not None:
            prefs.discord_user_id = request.contact.discord_user_id
    
    if request.category_preferences is not None:
        prefs.category_preferences = {
            k: v.dict() for k, v in request.category_preferences.items()
        }
    
    if request.alert_preferences is not None:
        prefs.alert_preferences = request.alert_preferences
    
    await session.commit()
    
    # Invalidate cache
    await redis_client.invalidate_user_preferences(user_id)
    
    return {"success": True, "user_id": user_id}


@router.delete("/{user_id}")
async def delete_preferences(
    user_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Delete user notification preferences (reset to defaults)."""
    result = await session.execute(
        select(UserNotificationPreference).where(
            UserNotificationPreference.user_id == UUID(user_id)
        )
    )
    prefs = result.scalar_one_or_none()
    
    if prefs:
        await session.delete(prefs)
        await session.commit()
    
    # Invalidate cache
    await redis_client.invalidate_user_preferences(user_id)
    
    return {"success": True}


@router.put("/{user_id}/category/{category}")
async def update_category_preference(
    user_id: str,
    category: NotificationCategory,
    request: CategoryPreference,
    session: AsyncSession = Depends(get_session),
):
    """Update preference for a specific category."""
    result = await session.execute(
        select(UserNotificationPreference).where(
            UserNotificationPreference.user_id == UUID(user_id)
        )
    )
    prefs = result.scalar_one_or_none()
    
    if not prefs:
        prefs = UserNotificationPreference(
            id=uuid4(),
            user_id=UUID(user_id),
        )
        session.add(prefs)
    
    # Update category preferences
    category_prefs = prefs.category_preferences or {}
    category_prefs[category.value] = request.dict()
    prefs.category_preferences = category_prefs
    
    await session.commit()
    
    # Invalidate cache
    await redis_client.invalidate_user_preferences(user_id)
    
    return {"success": True, "category": category.value}


@router.post("/{user_id}/test")
async def test_notifications(
    user_id: str,
    channel: str,
    session: AsyncSession = Depends(get_session),
):
    """Send a test notification to verify channel configuration."""
    from src.services import notification_manager
    from src.models import NotificationChannel
    
    try:
        channel_enum = NotificationChannel(channel)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid channel: {channel}")
    
    result = await notification_manager.send(
        user_id=user_id,
        title="Test Notification",
        message="This is a test notification from IQ167.",
        channels=[channel_enum],
        data={"test": True},
    )
    
    return result
