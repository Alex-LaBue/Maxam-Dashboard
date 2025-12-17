"""
IQ-167 V5.0 ULTRA - Notification Service Preferences Router

User notification preferences management.
"""

import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings, NOTIFICATION_CATEGORIES, QUIET_HOURS_PRESETS
from models import UserPreferences

router = APIRouter(prefix="/preferences", tags=["Preferences"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class PreferencesCreate(BaseModel):
    """Create user preferences."""
    user_id: str
    
    # Global settings
    notifications_enabled: bool = True
    
    # Quiet hours
    quiet_hours_enabled: bool = False
    quiet_hours_start: Optional[str] = None
    quiet_hours_end: Optional[str] = None
    quiet_hours_timezone: str = "UTC"
    quiet_hours_bypass_critical: bool = True
    
    # Channel preferences
    preferred_channels: List[str] = Field(default_factory=list)
    fallback_channels: List[str] = Field(default_factory=list)
    
    # Category preferences
    enabled_categories: List[str] = Field(default_factory=list)
    disabled_categories: List[str] = Field(default_factory=list)
    
    # Digest settings
    digest_enabled: bool = False
    digest_frequency: str = "daily"
    digest_time: Optional[str] = None
    
    # Priority settings
    min_priority: str = "low"
    
    # Locale
    language: str = "en"
    locale: str = "en-US"
    timezone: str = "UTC"
    
    # Contact info
    primary_email: Optional[str] = None
    primary_phone: Optional[str] = None


class PreferencesUpdate(BaseModel):
    """Update user preferences."""
    notifications_enabled: Optional[bool] = None
    
    quiet_hours_enabled: Optional[bool] = None
    quiet_hours_start: Optional[str] = None
    quiet_hours_end: Optional[str] = None
    quiet_hours_timezone: Optional[str] = None
    quiet_hours_bypass_critical: Optional[bool] = None
    
    preferred_channels: Optional[List[str]] = None
    fallback_channels: Optional[List[str]] = None
    
    enabled_categories: Optional[List[str]] = None
    disabled_categories: Optional[List[str]] = None
    
    digest_enabled: Optional[bool] = None
    digest_frequency: Optional[str] = None
    digest_time: Optional[str] = None
    
    min_priority: Optional[str] = None
    
    language: Optional[str] = None
    locale: Optional[str] = None
    timezone: Optional[str] = None
    
    primary_email: Optional[str] = None
    primary_phone: Optional[str] = None
    
    settings: Optional[Dict[str, Any]] = None


class PreferencesResponse(BaseModel):
    """Preferences response."""
    id: str
    user_id: str
    notifications_enabled: bool
    quiet_hours_enabled: bool
    quiet_hours_start: Optional[str]
    quiet_hours_end: Optional[str]
    quiet_hours_timezone: str
    preferred_channels: List[str]
    enabled_categories: List[str]
    disabled_categories: List[str]
    digest_enabled: bool
    digest_frequency: str
    min_priority: str
    language: str
    timezone: str
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class QuietHoursCheck(BaseModel):
    """Quiet hours check request."""
    user_id: str
    priority: str = "medium"
    current_time: Optional[datetime] = None


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=PreferencesResponse, status_code=201)
async def create_preferences(
    preferences: PreferencesCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create user preferences."""
    # Check for existing preferences
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == preferences.user_id)
    )
    existing = result.scalar_one_or_none()
    
    if existing:
        raise HTTPException(status_code=400, detail="Preferences already exist for user")
    
    # Validate categories
    for cat in preferences.enabled_categories + preferences.disabled_categories:
        if cat not in NOTIFICATION_CATEGORIES:
            raise HTTPException(status_code=400, detail=f"Invalid category: {cat}")
    
    db_preferences = UserPreferences(
        id=str(uuid.uuid4()),
        user_id=preferences.user_id,
        notifications_enabled=preferences.notifications_enabled,
        quiet_hours_enabled=preferences.quiet_hours_enabled,
        quiet_hours_start=preferences.quiet_hours_start,
        quiet_hours_end=preferences.quiet_hours_end,
        quiet_hours_timezone=preferences.quiet_hours_timezone,
        quiet_hours_bypass_critical=preferences.quiet_hours_bypass_critical,
        preferred_channels=preferences.preferred_channels,
        fallback_channels=preferences.fallback_channels,
        enabled_categories=preferences.enabled_categories,
        disabled_categories=preferences.disabled_categories,
        digest_enabled=preferences.digest_enabled,
        digest_frequency=preferences.digest_frequency,
        digest_time=preferences.digest_time,
        min_priority=preferences.min_priority,
        language=preferences.language,
        locale=preferences.locale,
        timezone=preferences.timezone,
        primary_email=preferences.primary_email,
        primary_phone=preferences.primary_phone
    )
    
    db.add(db_preferences)
    await db.commit()
    await db.refresh(db_preferences)
    
    return PreferencesResponse.model_validate(db_preferences)


@router.get("/user/{user_id}", response_model=PreferencesResponse)
async def get_user_preferences(
    user_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get user preferences."""
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == user_id)
    )
    preferences = result.scalar_one_or_none()
    
    if not preferences:
        raise HTTPException(status_code=404, detail="Preferences not found")
    
    return PreferencesResponse.model_validate(preferences)


@router.put("/user/{user_id}", response_model=PreferencesResponse)
async def update_user_preferences(
    user_id: str,
    update: PreferencesUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update user preferences."""
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == user_id)
    )
    preferences = result.scalar_one_or_none()
    
    if not preferences:
        raise HTTPException(status_code=404, detail="Preferences not found")
    
    update_data = update.model_dump(exclude_unset=True)
    
    for field, value in update_data.items():
        setattr(preferences, field, value)
    
    await db.commit()
    await db.refresh(preferences)
    
    return PreferencesResponse.model_validate(preferences)


@router.delete("/user/{user_id}", status_code=204)
async def delete_user_preferences(
    user_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete user preferences."""
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == user_id)
    )
    preferences = result.scalar_one_or_none()
    
    if not preferences:
        raise HTTPException(status_code=404, detail="Preferences not found")
    
    await db.delete(preferences)
    await db.commit()


@router.get("/user/{user_id}/full")
async def get_full_preferences(
    user_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get full preferences with all settings."""
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == user_id)
    )
    preferences = result.scalar_one_or_none()
    
    if not preferences:
        raise HTTPException(status_code=404, detail="Preferences not found")
    
    return {
        "id": preferences.id,
        "user_id": preferences.user_id,
        "global": {
            "notifications_enabled": preferences.notifications_enabled
        },
        "quiet_hours": {
            "enabled": preferences.quiet_hours_enabled,
            "start": preferences.quiet_hours_start,
            "end": preferences.quiet_hours_end,
            "timezone": preferences.quiet_hours_timezone,
            "bypass_critical": preferences.quiet_hours_bypass_critical
        },
        "channels": {
            "preferred": preferences.preferred_channels,
            "fallback": preferences.fallback_channels
        },
        "categories": {
            "enabled": preferences.enabled_categories,
            "disabled": preferences.disabled_categories
        },
        "digest": {
            "enabled": preferences.digest_enabled,
            "frequency": preferences.digest_frequency,
            "time": preferences.digest_time
        },
        "priority": {
            "minimum": preferences.min_priority
        },
        "locale": {
            "language": preferences.language,
            "locale": preferences.locale,
            "timezone": preferences.timezone
        },
        "contact": {
            "email": preferences.primary_email,
            "phone": preferences.primary_phone
        },
        "settings": preferences.settings,
        "timestamps": {
            "created_at": preferences.created_at.isoformat(),
            "updated_at": preferences.updated_at.isoformat()
        }
    }


@router.post("/user/{user_id}/quiet-hours")
async def update_quiet_hours(
    user_id: str,
    enabled: bool,
    start: Optional[str] = None,
    end: Optional[str] = None,
    timezone: Optional[str] = None,
    preset: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """Update quiet hours settings."""
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == user_id)
    )
    preferences = result.scalar_one_or_none()
    
    if not preferences:
        raise HTTPException(status_code=404, detail="Preferences not found")
    
    # Apply preset if provided
    if preset and preset in QUIET_HOURS_PRESETS:
        preset_config = QUIET_HOURS_PRESETS[preset]
        preferences.quiet_hours_enabled = preset_config.get("enabled", enabled)
        preferences.quiet_hours_start = preset_config.get("start", start)
        preferences.quiet_hours_end = preset_config.get("end", end)
    else:
        preferences.quiet_hours_enabled = enabled
        if start:
            preferences.quiet_hours_start = start
        if end:
            preferences.quiet_hours_end = end
    
    if timezone:
        preferences.quiet_hours_timezone = timezone
    
    await db.commit()
    
    return {
        "status": "updated",
        "quiet_hours": {
            "enabled": preferences.quiet_hours_enabled,
            "start": preferences.quiet_hours_start,
            "end": preferences.quiet_hours_end,
            "timezone": preferences.quiet_hours_timezone
        }
    }


@router.get("/quiet-hours/presets")
async def get_quiet_hours_presets():
    """Get available quiet hours presets."""
    return QUIET_HOURS_PRESETS


@router.post("/user/{user_id}/categories/{category}/enable")
async def enable_category(
    user_id: str,
    category: str,
    db: AsyncSession = Depends(get_db)
):
    """Enable notifications for a category."""
    if category not in NOTIFICATION_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid category")
    
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == user_id)
    )
    preferences = result.scalar_one_or_none()
    
    if not preferences:
        raise HTTPException(status_code=404, detail="Preferences not found")
    
    # Remove from disabled, add to enabled
    if category in preferences.disabled_categories:
        preferences.disabled_categories = [c for c in preferences.disabled_categories if c != category]
    
    if category not in preferences.enabled_categories:
        preferences.enabled_categories = preferences.enabled_categories + [category]
    
    await db.commit()
    
    return {"status": "enabled", "category": category}


@router.post("/user/{user_id}/categories/{category}/disable")
async def disable_category(
    user_id: str,
    category: str,
    db: AsyncSession = Depends(get_db)
):
    """Disable notifications for a category."""
    if category not in NOTIFICATION_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid category")
    
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == user_id)
    )
    preferences = result.scalar_one_or_none()
    
    if not preferences:
        raise HTTPException(status_code=404, detail="Preferences not found")
    
    # Remove from enabled, add to disabled
    if category in preferences.enabled_categories:
        preferences.enabled_categories = [c for c in preferences.enabled_categories if c != category]
    
    if category not in preferences.disabled_categories:
        preferences.disabled_categories = preferences.disabled_categories + [category]
    
    await db.commit()
    
    return {"status": "disabled", "category": category}


@router.post("/check-quiet-hours")
async def check_quiet_hours(
    check: QuietHoursCheck,
    db: AsyncSession = Depends(get_db)
):
    """Check if notification should be suppressed due to quiet hours."""
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == check.user_id)
    )
    preferences = result.scalar_one_or_none()
    
    if not preferences:
        return {"in_quiet_hours": False, "reason": "No preferences found"}
    
    if not preferences.quiet_hours_enabled:
        return {"in_quiet_hours": False, "reason": "Quiet hours disabled"}
    
    # Check if priority bypasses quiet hours
    if check.priority == "critical" and preferences.quiet_hours_bypass_critical:
        return {"in_quiet_hours": False, "reason": "Critical priority bypasses quiet hours"}
    
    # Check time
    import pytz
    from datetime import time as dt_time
    
    try:
        tz = pytz.timezone(preferences.quiet_hours_timezone)
        current = check.current_time or datetime.utcnow()
        local_time = current.astimezone(tz).time()
        
        start = dt_time.fromisoformat(preferences.quiet_hours_start)
        end = dt_time.fromisoformat(preferences.quiet_hours_end)
        
        # Handle overnight quiet hours
        if start <= end:
            in_quiet = start <= local_time <= end
        else:
            in_quiet = local_time >= start or local_time <= end
        
        return {
            "in_quiet_hours": in_quiet,
            "local_time": local_time.isoformat(),
            "quiet_start": preferences.quiet_hours_start,
            "quiet_end": preferences.quiet_hours_end,
            "timezone": preferences.quiet_hours_timezone
        }
    except Exception as e:
        return {
            "in_quiet_hours": False,
            "error": str(e)
        }


@router.get("/defaults")
async def get_default_preferences():
    """Get default preference values."""
    return {
        "notifications_enabled": True,
        "quiet_hours": {
            "enabled": settings.quiet_hours_enabled,
            "start": settings.quiet_hours_start,
            "end": settings.quiet_hours_end
        },
        "digest": {
            "enabled": False,
            "frequency": "daily"
        },
        "min_priority": "low",
        "locale": {
            "language": "en",
            "locale": "en-US",
            "timezone": settings.default_timezone
        },
        "categories": list(NOTIFICATION_CATEGORIES.keys())
    }
