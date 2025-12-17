"""
Device registration API endpoints for push notifications.
"""
import logging
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.core.redis import redis_client
from src.services import push_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/devices", tags=["Devices"])


# Request/Response Models

class RegisterDeviceRequest(BaseModel):
    """Request to register a device."""
    token: str = Field(..., min_length=10, max_length=500)
    platform: str = Field(..., pattern=r"^(ios|android|web)$")
    device_name: Optional[str] = Field(None, max_length=100)
    app_version: Optional[str] = Field(None, max_length=20)


class DeviceResponse(BaseModel):
    """Device response."""
    token: str
    platform: str
    registered: bool


class DeviceListResponse(BaseModel):
    """List of devices response."""
    devices: List[dict]
    total: int


# Endpoints

@router.post("/register")
async def register_device(
    user_id: str,
    request: RegisterDeviceRequest,
):
    """Register a device for push notifications."""
    result = await push_service.register_device(
        user_id=user_id,
        token=request.token,
        platform=request.platform,
    )
    
    return DeviceResponse(
        token=request.token[:20] + "..." if len(request.token) > 20 else request.token,
        platform=request.platform,
        registered=result.get("success", False),
    )


@router.delete("/unregister")
async def unregister_device(
    user_id: str,
    token: str,
):
    """Unregister a device from push notifications."""
    result = await push_service.unregister_device(
        user_id=user_id,
        token=token,
    )
    
    return {"success": result.get("success", False)}


@router.get("")
async def list_devices(
    user_id: str,
):
    """List registered devices for a user."""
    devices = await redis_client.get_device_tokens(user_id)
    
    return DeviceListResponse(
        devices=[
            {
                "token": d["token"][:20] + "..." if len(d["token"]) > 20 else d["token"],
                "platform": d["platform"],
            }
            for d in devices
        ],
        total=len(devices),
    )


@router.delete("")
async def clear_all_devices(
    user_id: str,
):
    """Unregister all devices for a user."""
    devices = await redis_client.get_device_tokens(user_id)
    
    for device in devices:
        await redis_client.remove_device_token(user_id, device["token"])
    
    return {"success": True, "cleared": len(devices)}


@router.post("/test")
async def test_push_notification(
    user_id: str,
    title: str = "Test Notification",
    message: str = "This is a test push notification from IQ167.",
):
    """Send a test push notification to all user's devices."""
    result = await push_service.send(
        user_id=user_id,
        title=title,
        body=message,
        data={"test": True},
    )
    
    return result
