"""
IQ-167 V5.0 ULTRA - Notification Service Subscriptions Router

User notification subscriptions management.
"""

import uuid
import secrets
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_, or_, delete
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings, NOTIFICATION_CHANNELS, NOTIFICATION_TYPES, NOTIFICATION_CATEGORIES
from models import UserSubscription, DeviceRegistration

router = APIRouter(prefix="/subscriptions", tags=["Subscriptions"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class SubscriptionCreate(BaseModel):
    """Create a subscription."""
    user_id: str
    notification_type: Optional[str] = None
    category: Optional[str] = None
    channel: str
    
    # Channel-specific settings
    email_address: Optional[str] = None
    phone_number: Optional[str] = None
    device_token: Optional[str] = None
    webhook_url: Optional[str] = None
    slack_channel: Optional[str] = None
    discord_channel_id: Optional[str] = None
    telegram_chat_id: Optional[str] = None


class SubscriptionUpdate(BaseModel):
    """Update a subscription."""
    is_enabled: Optional[bool] = None
    email_address: Optional[str] = None
    phone_number: Optional[str] = None
    webhook_url: Optional[str] = None
    slack_channel: Optional[str] = None


class SubscriptionResponse(BaseModel):
    """Subscription response."""
    id: str
    user_id: str
    notification_type: Optional[str]
    category: Optional[str]
    channel: str
    is_enabled: bool
    is_verified: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


class DeviceCreate(BaseModel):
    """Register a device."""
    user_id: str
    device_id: str
    device_name: Optional[str] = None
    device_type: str  # ios, android, web
    push_token: str
    push_provider: str  # fcm, apns, webpush
    app_version: Optional[str] = None
    os_version: Optional[str] = None


class DeviceResponse(BaseModel):
    """Device response."""
    id: str
    user_id: str
    device_id: str
    device_name: Optional[str]
    device_type: str
    push_provider: str
    is_active: bool
    last_seen_at: datetime
    created_at: datetime
    
    class Config:
        from_attributes = True


# =============================================================================
# Subscription Endpoints
# =============================================================================

@router.post("", response_model=SubscriptionResponse, status_code=201)
async def create_subscription(
    subscription: SubscriptionCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a user subscription."""
    # Validate channel
    if subscription.channel not in NOTIFICATION_CHANNELS:
        raise HTTPException(status_code=400, detail="Invalid channel")
    
    # Validate notification type if provided
    if subscription.notification_type and subscription.notification_type not in NOTIFICATION_TYPES:
        raise HTTPException(status_code=400, detail="Invalid notification type")
    
    # Validate category if provided
    if subscription.category and subscription.category not in NOTIFICATION_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid category")
    
    # Check for existing subscription
    query = select(UserSubscription).where(
        and_(
            UserSubscription.user_id == subscription.user_id,
            UserSubscription.channel == subscription.channel
        )
    )
    
    if subscription.notification_type:
        query = query.where(UserSubscription.notification_type == subscription.notification_type)
    
    if subscription.category:
        query = query.where(UserSubscription.category == subscription.category)
    
    result = await db.execute(query)
    existing = result.scalar_one_or_none()
    
    if existing:
        raise HTTPException(status_code=400, detail="Subscription already exists")
    
    # Generate verification token
    verification_token = secrets.token_urlsafe(32)
    
    db_subscription = UserSubscription(
        id=str(uuid.uuid4()),
        user_id=subscription.user_id,
        notification_type=subscription.notification_type,
        category=subscription.category,
        channel=subscription.channel,
        email_address=subscription.email_address,
        phone_number=subscription.phone_number,
        device_token=subscription.device_token,
        webhook_url=subscription.webhook_url,
        slack_channel=subscription.slack_channel,
        discord_channel_id=subscription.discord_channel_id,
        telegram_chat_id=subscription.telegram_chat_id,
        verification_token=verification_token,
        is_verified=False,
        is_enabled=True
    )
    
    db.add(db_subscription)
    await db.commit()
    await db.refresh(db_subscription)
    
    return SubscriptionResponse.model_validate(db_subscription)


@router.get("", response_model=List[SubscriptionResponse])
async def list_subscriptions(
    user_id: Optional[str] = None,
    channel: Optional[str] = None,
    category: Optional[str] = None,
    is_enabled: Optional[bool] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List subscriptions."""
    query = select(UserSubscription)
    
    filters = []
    
    if user_id:
        filters.append(UserSubscription.user_id == user_id)
    
    if channel:
        filters.append(UserSubscription.channel == channel)
    
    if category:
        filters.append(UserSubscription.category == category)
    
    if is_enabled is not None:
        filters.append(UserSubscription.is_enabled == is_enabled)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    subscriptions = result.scalars().all()
    
    return [SubscriptionResponse.model_validate(s) for s in subscriptions]


@router.get("/user/{user_id}", response_model=List[SubscriptionResponse])
async def get_user_subscriptions(
    user_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get all subscriptions for a user."""
    result = await db.execute(
        select(UserSubscription).where(UserSubscription.user_id == user_id)
    )
    subscriptions = result.scalars().all()
    
    return [SubscriptionResponse.model_validate(s) for s in subscriptions]


@router.get("/{subscription_id}", response_model=SubscriptionResponse)
async def get_subscription(
    subscription_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get subscription by ID."""
    result = await db.execute(
        select(UserSubscription).where(UserSubscription.id == subscription_id)
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        raise HTTPException(status_code=404, detail="Subscription not found")
    
    return SubscriptionResponse.model_validate(subscription)


@router.put("/{subscription_id}", response_model=SubscriptionResponse)
async def update_subscription(
    subscription_id: str,
    update: SubscriptionUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a subscription."""
    result = await db.execute(
        select(UserSubscription).where(UserSubscription.id == subscription_id)
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        raise HTTPException(status_code=404, detail="Subscription not found")
    
    update_data = update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(subscription, field, value)
    
    await db.commit()
    await db.refresh(subscription)
    
    return SubscriptionResponse.model_validate(subscription)


@router.delete("/{subscription_id}", status_code=204)
async def delete_subscription(
    subscription_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a subscription."""
    result = await db.execute(
        select(UserSubscription).where(UserSubscription.id == subscription_id)
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        raise HTTPException(status_code=404, detail="Subscription not found")
    
    await db.delete(subscription)
    await db.commit()


@router.post("/{subscription_id}/enable")
async def enable_subscription(
    subscription_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Enable a subscription."""
    result = await db.execute(
        select(UserSubscription).where(UserSubscription.id == subscription_id)
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        raise HTTPException(status_code=404, detail="Subscription not found")
    
    subscription.is_enabled = True
    await db.commit()
    
    return {"status": "enabled", "subscription_id": subscription_id}


@router.post("/{subscription_id}/disable")
async def disable_subscription(
    subscription_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Disable a subscription."""
    result = await db.execute(
        select(UserSubscription).where(UserSubscription.id == subscription_id)
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        raise HTTPException(status_code=404, detail="Subscription not found")
    
    subscription.is_enabled = False
    await db.commit()
    
    return {"status": "disabled", "subscription_id": subscription_id}


@router.post("/{subscription_id}/verify")
async def verify_subscription(
    subscription_id: str,
    token: str,
    db: AsyncSession = Depends(get_db)
):
    """Verify a subscription with token."""
    result = await db.execute(
        select(UserSubscription).where(UserSubscription.id == subscription_id)
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        raise HTTPException(status_code=404, detail="Subscription not found")
    
    if subscription.verification_token != token:
        raise HTTPException(status_code=400, detail="Invalid verification token")
    
    subscription.is_verified = True
    subscription.verified_at = datetime.utcnow()
    subscription.verification_token = None
    
    await db.commit()
    
    return {"status": "verified", "subscription_id": subscription_id}


# =============================================================================
# Device Registration Endpoints
# =============================================================================

@router.post("/devices", response_model=DeviceResponse, status_code=201)
async def register_device(
    device: DeviceCreate,
    db: AsyncSession = Depends(get_db)
):
    """Register a device for push notifications."""
    if device.device_type not in ["ios", "android", "web"]:
        raise HTTPException(status_code=400, detail="Invalid device type")
    
    if device.push_provider not in ["fcm", "apns", "webpush"]:
        raise HTTPException(status_code=400, detail="Invalid push provider")
    
    # Check for existing registration
    result = await db.execute(
        select(DeviceRegistration).where(
            and_(
                DeviceRegistration.user_id == device.user_id,
                DeviceRegistration.device_id == device.device_id,
                DeviceRegistration.push_provider == device.push_provider
            )
        )
    )
    existing = result.scalar_one_or_none()
    
    if existing:
        # Update existing registration
        existing.push_token = device.push_token
        existing.device_name = device.device_name
        existing.app_version = device.app_version
        existing.os_version = device.os_version
        existing.last_seen_at = datetime.utcnow()
        existing.is_active = True
        
        await db.commit()
        await db.refresh(existing)
        return DeviceResponse.model_validate(existing)
    
    db_device = DeviceRegistration(
        id=str(uuid.uuid4()),
        user_id=device.user_id,
        device_id=device.device_id,
        device_name=device.device_name,
        device_type=device.device_type,
        push_token=device.push_token,
        push_provider=device.push_provider,
        app_version=device.app_version,
        os_version=device.os_version
    )
    
    db.add(db_device)
    await db.commit()
    await db.refresh(db_device)
    
    return DeviceResponse.model_validate(db_device)


@router.get("/devices", response_model=List[DeviceResponse])
async def list_devices(
    user_id: Optional[str] = None,
    device_type: Optional[str] = None,
    is_active: Optional[bool] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List registered devices."""
    query = select(DeviceRegistration)
    
    filters = []
    
    if user_id:
        filters.append(DeviceRegistration.user_id == user_id)
    
    if device_type:
        filters.append(DeviceRegistration.device_type == device_type)
    
    if is_active is not None:
        filters.append(DeviceRegistration.is_active == is_active)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    devices = result.scalars().all()
    
    return [DeviceResponse.model_validate(d) for d in devices]


@router.get("/devices/user/{user_id}", response_model=List[DeviceResponse])
async def get_user_devices(
    user_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get all devices for a user."""
    result = await db.execute(
        select(DeviceRegistration).where(
            and_(
                DeviceRegistration.user_id == user_id,
                DeviceRegistration.is_active == True
            )
        )
    )
    devices = result.scalars().all()
    
    return [DeviceResponse.model_validate(d) for d in devices]


@router.delete("/devices/{device_id}")
async def unregister_device(
    device_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Unregister a device."""
    result = await db.execute(
        select(DeviceRegistration).where(DeviceRegistration.id == device_id)
    )
    device = result.scalar_one_or_none()
    
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    
    device.is_active = False
    await db.commit()
    
    return {"status": "unregistered", "device_id": device_id}


@router.post("/devices/{device_id}/heartbeat")
async def device_heartbeat(
    device_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Update device last seen timestamp."""
    result = await db.execute(
        select(DeviceRegistration).where(DeviceRegistration.id == device_id)
    )
    device = result.scalar_one_or_none()
    
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    
    device.last_seen_at = datetime.utcnow()
    await db.commit()
    
    return {"status": "ok", "last_seen_at": device.last_seen_at.isoformat()}
