"""
SMS notification service.
Supports Twilio as the primary provider.
"""
import logging
from typing import Any, Dict, Optional

import aiohttp

from src.core.config import settings

logger = logging.getLogger(__name__)


class SMSService:
    """SMS notification service with Twilio support."""
    
    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None
    
    async def start(self) -> None:
        """Initialize SMS service."""
        if settings.twilio_enabled:
            self._session = aiohttp.ClientSession()
            logger.info("SMS service started with Twilio")
        else:
            logger.info("SMS service disabled")
    
    async def stop(self) -> None:
        """Cleanup SMS service."""
        if self._session:
            await self._session.close()
        logger.info("SMS service stopped")
    
    async def send(
        self,
        to: str,
        message: str,
        from_number: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Send an SMS message.
        
        Args:
            to: Recipient phone number (E.164 format)
            message: Message content (max 1600 chars for multi-segment)
            from_number: Sender phone number (uses default if not provided)
        
        Returns:
            Dict with status and message_sid
        """
        if not settings.twilio_enabled:
            return {"success": False, "error": "SMS service not enabled"}
        
        return await self._send_twilio(to, message, from_number)
    
    async def _send_twilio(
        self,
        to: str,
        message: str,
        from_number: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Send SMS via Twilio."""
        if not self._session:
            return {"success": False, "error": "Session not initialized"}
        
        try:
            # Normalize phone number
            to = self._normalize_phone(to)
            
            url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json"
            
            data = {
                "To": to,
                "From": from_number or settings.twilio_from_number,
                "Body": message,
            }
            
            auth = aiohttp.BasicAuth(
                settings.twilio_account_sid,
                settings.twilio_auth_token,
            )
            
            async with self._session.post(
                url,
                data=data,
                auth=auth,
            ) as response:
                result = await response.json()
                
                if response.status in (200, 201):
                    logger.info(f"SMS sent to {to}: {result.get('sid')}")
                    return {
                        "success": True,
                        "message_sid": result.get("sid"),
                        "status": result.get("status"),
                        "provider": "twilio",
                    }
                else:
                    logger.error(f"Twilio error: {result}")
                    return {
                        "success": False,
                        "error": result.get("message", "Unknown error"),
                        "error_code": result.get("code"),
                        "provider": "twilio",
                    }
                    
        except Exception as e:
            logger.error(f"SMS send error to {to}: {e}")
            return {"success": False, "error": str(e), "provider": "twilio"}
    
    async def send_bulk(
        self,
        recipients: list[Dict[str, str]],
        message_template: str,
    ) -> Dict[str, Any]:
        """
        Send bulk SMS messages.
        
        Args:
            recipients: List of {phone, variables}
            message_template: Message with {{variable}} placeholders
        
        Returns:
            Dict with counts
        """
        results = {"sent": 0, "failed": 0, "errors": []}
        
        for recipient in recipients:
            phone = recipient["phone"]
            variables = recipient.get("variables", {})
            
            # Personalize message
            message = message_template
            for key, value in variables.items():
                message = message.replace(f"{{{{{key}}}}}", str(value))
            
            result = await self.send(phone, message)
            
            if result.get("success"):
                results["sent"] += 1
            else:
                results["failed"] += 1
                results["errors"].append({
                    "phone": phone,
                    "error": result.get("error"),
                })
        
        return results
    
    def _normalize_phone(self, phone: str) -> str:
        """Normalize phone number to E.164 format."""
        # Remove non-numeric characters except +
        normalized = "".join(c for c in phone if c.isdigit() or c == "+")
        
        # Add + prefix if missing
        if not normalized.startswith("+"):
            # Assume US if no country code
            if len(normalized) == 10:
                normalized = "+1" + normalized
            else:
                normalized = "+" + normalized
        
        return normalized
    
    async def get_message_status(self, message_sid: str) -> Dict[str, Any]:
        """Get message delivery status."""
        if not self._session or not settings.twilio_enabled:
            return {"success": False, "error": "SMS service not enabled"}
        
        try:
            url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages/{message_sid}.json"
            
            auth = aiohttp.BasicAuth(
                settings.twilio_account_sid,
                settings.twilio_auth_token,
            )
            
            async with self._session.get(url, auth=auth) as response:
                if response.status == 200:
                    result = await response.json()
                    return {
                        "success": True,
                        "status": result.get("status"),
                        "error_code": result.get("error_code"),
                        "error_message": result.get("error_message"),
                    }
                else:
                    return {"success": False, "error": "Failed to get status"}
                    
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def validate_phone(self, phone: str) -> Dict[str, Any]:
        """Validate phone number using Twilio Lookup API."""
        if not self._session or not settings.twilio_enabled:
            # Basic validation
            normalized = self._normalize_phone(phone)
            return {
                "valid": len(normalized) >= 11,
                "phone": normalized,
                "provider": "local",
            }
        
        try:
            normalized = self._normalize_phone(phone)
            url = f"https://lookups.twilio.com/v1/PhoneNumbers/{normalized}"
            
            auth = aiohttp.BasicAuth(
                settings.twilio_account_sid,
                settings.twilio_auth_token,
            )
            
            async with self._session.get(url, auth=auth) as response:
                if response.status == 200:
                    result = await response.json()
                    return {
                        "valid": True,
                        "phone": result.get("phone_number"),
                        "country_code": result.get("country_code"),
                        "carrier": result.get("carrier", {}).get("name"),
                        "provider": "twilio",
                    }
                else:
                    return {
                        "valid": False,
                        "phone": normalized,
                        "provider": "twilio",
                    }
                    
        except Exception as e:
            return {"valid": False, "error": str(e)}


# Global SMS service instance
sms_service = SMSService()
