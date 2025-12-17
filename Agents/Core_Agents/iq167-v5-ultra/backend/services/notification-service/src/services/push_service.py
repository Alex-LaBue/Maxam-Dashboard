"""
Push notification service.
Supports Firebase Cloud Messaging (FCM) and Apple Push Notification service (APNs).
"""
import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional

import aiohttp
import jwt

from src.core.config import settings
from src.core.redis import redis_client

logger = logging.getLogger(__name__)


class PushNotificationService:
    """Push notification service with FCM and APNs support."""
    
    def __init__(self):
        self._fcm_session: Optional[aiohttp.ClientSession] = None
        self._apns_session: Optional[aiohttp.ClientSession] = None
        self._apns_token: Optional[str] = None
        self._apns_token_expiry: float = 0
    
    async def start(self) -> None:
        """Initialize push notification service."""
        if settings.firebase_enabled:
            self._fcm_session = aiohttp.ClientSession()
            logger.info("Firebase FCM enabled")
        
        if settings.apns_enabled:
            self._apns_session = aiohttp.ClientSession()
            logger.info("Apple APNs enabled")
        
        logger.info("Push notification service started")
    
    async def stop(self) -> None:
        """Cleanup push notification service."""
        if self._fcm_session:
            await self._fcm_session.close()
        if self._apns_session:
            await self._apns_session.close()
        logger.info("Push notification service stopped")
    
    async def send(
        self,
        user_id: str,
        title: str,
        body: str,
        data: Optional[Dict[str, Any]] = None,
        image_url: Optional[str] = None,
        action_url: Optional[str] = None,
        badge: Optional[int] = None,
        sound: Optional[str] = "default",
        priority: str = "high",
    ) -> Dict[str, Any]:
        """
        Send push notification to user's devices.
        
        Args:
            user_id: Target user ID
            title: Notification title
            body: Notification body
            data: Additional data payload
            image_url: Optional image URL
            action_url: Action URL when notification is tapped
            badge: Badge count (iOS)
            sound: Notification sound
            priority: Priority level (high, normal)
        
        Returns:
            Dict with results per device
        """
        # Get user's device tokens
        devices = await redis_client.get_device_tokens(user_id)
        
        if not devices:
            logger.debug(f"No devices registered for user {user_id}")
            return {"success": False, "error": "No devices registered"}
        
        results = {
            "success": True,
            "sent": 0,
            "failed": 0,
            "devices": [],
        }
        
        for device in devices:
            token = device["token"]
            platform = device["platform"]
            
            try:
                if platform == "android" and settings.firebase_enabled:
                    result = await self._send_fcm(
                        token, title, body, data, image_url, action_url, priority
                    )
                elif platform == "ios" and settings.apns_enabled:
                    result = await self._send_apns(
                        token, title, body, data, image_url, action_url,
                        badge, sound, priority
                    )
                elif platform == "web" and settings.firebase_enabled:
                    result = await self._send_fcm(
                        token, title, body, data, image_url, action_url, priority
                    )
                else:
                    result = {"success": False, "error": f"Unsupported platform: {platform}"}
                
                results["devices"].append({
                    "token": token[:20] + "...",  # Truncate for logging
                    "platform": platform,
                    "result": result,
                })
                
                if result.get("success"):
                    results["sent"] += 1
                else:
                    results["failed"] += 1
                    # Remove invalid tokens
                    if result.get("invalid_token"):
                        await redis_client.remove_device_token(user_id, token)
                        
            except Exception as e:
                logger.error(f"Push send error: {e}")
                results["failed"] += 1
                results["devices"].append({
                    "token": token[:20] + "...",
                    "platform": platform,
                    "result": {"success": False, "error": str(e)},
                })
        
        results["success"] = results["sent"] > 0
        return results
    
    async def send_to_topic(
        self,
        topic: str,
        title: str,
        body: str,
        data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Send notification to a topic (FCM only)."""
        if not settings.firebase_enabled or not self._fcm_session:
            return {"success": False, "error": "FCM not enabled"}
        
        return await self._send_fcm_topic(topic, title, body, data)
    
    async def _send_fcm(
        self,
        token: str,
        title: str,
        body: str,
        data: Optional[Dict[str, Any]] = None,
        image_url: Optional[str] = None,
        action_url: Optional[str] = None,
        priority: str = "high",
    ) -> Dict[str, Any]:
        """Send via Firebase Cloud Messaging."""
        if not self._fcm_session:
            return {"success": False, "error": "FCM session not initialized"}
        
        try:
            # Get OAuth2 access token
            access_token = await self._get_fcm_access_token()
            
            message = {
                "message": {
                    "token": token,
                    "notification": {
                        "title": title,
                        "body": body,
                    },
                    "android": {
                        "priority": priority,
                        "notification": {
                            "click_action": "OPEN_APP",
                        },
                    },
                    "webpush": {
                        "notification": {
                            "title": title,
                            "body": body,
                            "icon": "/icon.png",
                        },
                    },
                }
            }
            
            if image_url:
                message["message"]["notification"]["image"] = image_url
            
            if data:
                message["message"]["data"] = {k: str(v) for k, v in data.items()}
            
            if action_url:
                message["message"]["data"] = message["message"].get("data", {})
                message["message"]["data"]["action_url"] = action_url
            
            # Get project ID from credentials
            project_id = await self._get_firebase_project_id()
            
            async with self._fcm_session.post(
                f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send",
                json=message,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                },
            ) as response:
                if response.status == 200:
                    result = await response.json()
                    logger.debug(f"FCM sent: {result.get('name')}")
                    return {
                        "success": True,
                        "message_id": result.get("name"),
                        "provider": "fcm",
                    }
                else:
                    error_text = await response.text()
                    logger.error(f"FCM error: {response.status} - {error_text}")
                    
                    # Check for invalid token
                    invalid_token = "UNREGISTERED" in error_text or "INVALID_ARGUMENT" in error_text
                    
                    return {
                        "success": False,
                        "error": error_text,
                        "invalid_token": invalid_token,
                        "provider": "fcm",
                    }
                    
        except Exception as e:
            logger.error(f"FCM send error: {e}")
            return {"success": False, "error": str(e), "provider": "fcm"}
    
    async def _send_fcm_topic(
        self,
        topic: str,
        title: str,
        body: str,
        data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Send to FCM topic."""
        if not self._fcm_session:
            return {"success": False, "error": "FCM session not initialized"}
        
        try:
            access_token = await self._get_fcm_access_token()
            project_id = await self._get_firebase_project_id()
            
            message = {
                "message": {
                    "topic": topic,
                    "notification": {
                        "title": title,
                        "body": body,
                    },
                }
            }
            
            if data:
                message["message"]["data"] = {k: str(v) for k, v in data.items()}
            
            async with self._fcm_session.post(
                f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send",
                json=message,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                },
            ) as response:
                if response.status == 200:
                    result = await response.json()
                    return {"success": True, "message_id": result.get("name")}
                else:
                    error_text = await response.text()
                    return {"success": False, "error": error_text}
                    
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def _send_apns(
        self,
        token: str,
        title: str,
        body: str,
        data: Optional[Dict[str, Any]] = None,
        image_url: Optional[str] = None,
        action_url: Optional[str] = None,
        badge: Optional[int] = None,
        sound: Optional[str] = "default",
        priority: str = "high",
    ) -> Dict[str, Any]:
        """Send via Apple Push Notification service."""
        if not self._apns_session:
            return {"success": False, "error": "APNs session not initialized"}
        
        try:
            # Get/refresh APNs token
            apns_token = await self._get_apns_token()
            
            payload = {
                "aps": {
                    "alert": {
                        "title": title,
                        "body": body,
                    },
                    "sound": sound,
                }
            }
            
            if badge is not None:
                payload["aps"]["badge"] = badge
            
            if data:
                payload.update(data)
            
            if action_url:
                payload["action_url"] = action_url
            
            # Determine environment
            apns_host = "api.push.apple.com"  # Production
            # apns_host = "api.sandbox.push.apple.com"  # Development
            
            headers = {
                "authorization": f"bearer {apns_token}",
                "apns-topic": settings.apns_bundle_id,
                "apns-push-type": "alert",
                "apns-priority": "10" if priority == "high" else "5",
            }
            
            async with self._apns_session.post(
                f"https://{apns_host}/3/device/{token}",
                json=payload,
                headers=headers,
            ) as response:
                if response.status == 200:
                    apns_id = response.headers.get("apns-id")
                    logger.debug(f"APNs sent: {apns_id}")
                    return {
                        "success": True,
                        "message_id": apns_id,
                        "provider": "apns",
                    }
                else:
                    error_data = await response.json()
                    logger.error(f"APNs error: {response.status} - {error_data}")
                    
                    # Check for invalid token
                    reason = error_data.get("reason", "")
                    invalid_token = reason in ["BadDeviceToken", "Unregistered", "ExpiredToken"]
                    
                    return {
                        "success": False,
                        "error": reason,
                        "invalid_token": invalid_token,
                        "provider": "apns",
                    }
                    
        except Exception as e:
            logger.error(f"APNs send error: {e}")
            return {"success": False, "error": str(e), "provider": "apns"}
    
    async def _get_fcm_access_token(self) -> str:
        """Get FCM OAuth2 access token from service account."""
        # In production, use google-auth library
        # This is a simplified version
        cache_key = "fcm:access_token"
        cached = await redis_client.get(cache_key)
        if cached:
            return cached
        
        # Load credentials and get token
        # For now, return placeholder
        logger.warning("FCM access token not implemented - using placeholder")
        return "placeholder_token"
    
    async def _get_firebase_project_id(self) -> str:
        """Get Firebase project ID from credentials."""
        if settings.firebase_credentials_path:
            try:
                with open(settings.firebase_credentials_path) as f:
                    creds = json.load(f)
                    return creds.get("project_id", "")
            except Exception:
                pass
        return "iq167-project"
    
    async def _get_apns_token(self) -> str:
        """Get/refresh APNs JWT token."""
        current_time = time.time()
        
        # Refresh if expired or about to expire (within 10 minutes)
        if self._apns_token and self._apns_token_expiry > current_time + 600:
            return self._apns_token
        
        try:
            # Read key file
            with open(settings.apns_key_path, "r") as f:
                key = f.read()
            
            # Generate JWT
            headers = {
                "alg": "ES256",
                "kid": settings.apns_key_id,
            }
            
            payload = {
                "iss": settings.apns_team_id,
                "iat": int(current_time),
            }
            
            self._apns_token = jwt.encode(payload, key, algorithm="ES256", headers=headers)
            self._apns_token_expiry = current_time + 3600  # 1 hour
            
            return self._apns_token
            
        except Exception as e:
            logger.error(f"Failed to generate APNs token: {e}")
            raise
    
    async def register_device(
        self,
        user_id: str,
        token: str,
        platform: str,
    ) -> Dict[str, Any]:
        """Register a device for push notifications."""
        await redis_client.register_device_token(user_id, token, platform)
        logger.info(f"Registered device for user {user_id}: {platform}")
        return {"success": True, "platform": platform}
    
    async def unregister_device(
        self,
        user_id: str,
        token: str,
    ) -> Dict[str, Any]:
        """Unregister a device."""
        await redis_client.remove_device_token(user_id, token)
        logger.info(f"Unregistered device for user {user_id}")
        return {"success": True}


# Global push service instance
push_service = PushNotificationService()
