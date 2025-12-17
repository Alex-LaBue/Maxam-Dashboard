"""
Messaging integrations service.
Supports Slack, Telegram, and Discord.
"""
import logging
from typing import Any, Dict, List, Optional

import aiohttp

from src.core.config import settings

logger = logging.getLogger(__name__)


class SlackService:
    """Slack notification service."""
    
    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None
    
    async def start(self) -> None:
        """Initialize Slack service."""
        if settings.slack_enabled:
            self._session = aiohttp.ClientSession()
            logger.info("Slack service started")
    
    async def stop(self) -> None:
        """Cleanup Slack service."""
        if self._session:
            await self._session.close()
    
    async def send_webhook(
        self,
        text: str,
        blocks: Optional[List[Dict[str, Any]]] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
        webhook_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Send message via Slack webhook."""
        if not settings.slack_enabled or not self._session:
            return {"success": False, "error": "Slack not enabled"}
        
        url = webhook_url or settings.slack_webhook_url
        if not url:
            return {"success": False, "error": "No webhook URL configured"}
        
        try:
            payload = {"text": text}
            
            if blocks:
                payload["blocks"] = blocks
            
            if attachments:
                payload["attachments"] = attachments
            
            async with self._session.post(url, json=payload) as response:
                if response.status == 200:
                    return {"success": True, "provider": "slack"}
                else:
                    error_text = await response.text()
                    return {"success": False, "error": error_text}
                    
        except Exception as e:
            logger.error(f"Slack webhook error: {e}")
            return {"success": False, "error": str(e)}
    
    async def send_dm(
        self,
        user_id: str,
        text: str,
        blocks: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Send direct message to Slack user."""
        if not settings.slack_enabled or not self._session:
            return {"success": False, "error": "Slack not enabled"}
        
        if not settings.slack_bot_token:
            return {"success": False, "error": "No bot token configured"}
        
        try:
            # Open DM channel
            async with self._session.post(
                "https://slack.com/api/conversations.open",
                json={"users": user_id},
                headers={"Authorization": f"Bearer {settings.slack_bot_token}"},
            ) as response:
                result = await response.json()
                if not result.get("ok"):
                    return {"success": False, "error": result.get("error")}
                channel_id = result["channel"]["id"]
            
            # Send message
            payload = {
                "channel": channel_id,
                "text": text,
            }
            if blocks:
                payload["blocks"] = blocks
            
            async with self._session.post(
                "https://slack.com/api/chat.postMessage",
                json=payload,
                headers={"Authorization": f"Bearer {settings.slack_bot_token}"},
            ) as response:
                result = await response.json()
                if result.get("ok"):
                    return {
                        "success": True,
                        "message_ts": result.get("ts"),
                        "provider": "slack",
                    }
                else:
                    return {"success": False, "error": result.get("error")}
                    
        except Exception as e:
            logger.error(f"Slack DM error: {e}")
            return {"success": False, "error": str(e)}
    
    def format_alert_blocks(
        self,
        title: str,
        message: str,
        alert_type: str,
        data: Optional[Dict[str, Any]] = None,
        action_url: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Format notification as Slack blocks."""
        # Color based on alert type
        colors = {
            "critical": "#FF0000",
            "high": "#FF6600",
            "normal": "#0066FF",
            "low": "#00CC00",
        }
        color = colors.get(alert_type, "#666666")
        
        blocks = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": title},
            },
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": message},
            },
        ]
        
        if data:
            fields = []
            for key, value in list(data.items())[:10]:  # Max 10 fields
                fields.append({
                    "type": "mrkdwn",
                    "text": f"*{key}:*\n{value}",
                })
            if fields:
                blocks.append({
                    "type": "section",
                    "fields": fields,
                })
        
        if action_url:
            blocks.append({
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "View Details"},
                        "url": action_url,
                        "style": "primary",
                    },
                ],
            })
        
        blocks.append({"type": "divider"})
        
        return blocks


class TelegramService:
    """Telegram notification service."""
    
    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None
        self._base_url: Optional[str] = None
    
    async def start(self) -> None:
        """Initialize Telegram service."""
        if settings.telegram_enabled and settings.telegram_bot_token:
            self._session = aiohttp.ClientSession()
            self._base_url = f"https://api.telegram.org/bot{settings.telegram_bot_token}"
            logger.info("Telegram service started")
    
    async def stop(self) -> None:
        """Cleanup Telegram service."""
        if self._session:
            await self._session.close()
    
    async def send(
        self,
        chat_id: str,
        text: str,
        parse_mode: str = "HTML",
        disable_notification: bool = False,
        reply_markup: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Send Telegram message."""
        if not settings.telegram_enabled or not self._session:
            return {"success": False, "error": "Telegram not enabled"}
        
        try:
            payload = {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": parse_mode,
                "disable_notification": disable_notification,
            }
            
            if reply_markup:
                payload["reply_markup"] = reply_markup
            
            async with self._session.post(
                f"{self._base_url}/sendMessage",
                json=payload,
            ) as response:
                result = await response.json()
                
                if result.get("ok"):
                    return {
                        "success": True,
                        "message_id": result["result"]["message_id"],
                        "provider": "telegram",
                    }
                else:
                    return {
                        "success": False,
                        "error": result.get("description"),
                    }
                    
        except Exception as e:
            logger.error(f"Telegram send error: {e}")
            return {"success": False, "error": str(e)}
    
    async def send_photo(
        self,
        chat_id: str,
        photo_url: str,
        caption: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Send photo via Telegram."""
        if not settings.telegram_enabled or not self._session:
            return {"success": False, "error": "Telegram not enabled"}
        
        try:
            payload = {
                "chat_id": chat_id,
                "photo": photo_url,
            }
            if caption:
                payload["caption"] = caption
                payload["parse_mode"] = "HTML"
            
            async with self._session.post(
                f"{self._base_url}/sendPhoto",
                json=payload,
            ) as response:
                result = await response.json()
                
                if result.get("ok"):
                    return {"success": True, "message_id": result["result"]["message_id"]}
                else:
                    return {"success": False, "error": result.get("description")}
                    
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def format_alert_html(
        self,
        title: str,
        message: str,
        alert_type: str,
        data: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Format notification as Telegram HTML."""
        # Emoji based on alert type
        emojis = {
            "critical": "🚨",
            "high": "⚠️",
            "normal": "📢",
            "low": "ℹ️",
        }
        emoji = emojis.get(alert_type, "📌")
        
        text = f"{emoji} <b>{title}</b>\n\n{message}"
        
        if data:
            text += "\n\n<b>Details:</b>"
            for key, value in list(data.items())[:10]:
                text += f"\n• <b>{key}:</b> {value}"
        
        return text


class DiscordService:
    """Discord notification service."""
    
    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None
    
    async def start(self) -> None:
        """Initialize Discord service."""
        if settings.discord_enabled:
            self._session = aiohttp.ClientSession()
            logger.info("Discord service started")
    
    async def stop(self) -> None:
        """Cleanup Discord service."""
        if self._session:
            await self._session.close()
    
    async def send_webhook(
        self,
        content: str,
        embeds: Optional[List[Dict[str, Any]]] = None,
        webhook_url: Optional[str] = None,
        username: Optional[str] = None,
        avatar_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Send message via Discord webhook."""
        if not settings.discord_enabled or not self._session:
            return {"success": False, "error": "Discord not enabled"}
        
        url = webhook_url or settings.discord_webhook_url
        if not url:
            return {"success": False, "error": "No webhook URL configured"}
        
        try:
            payload = {"content": content}
            
            if embeds:
                payload["embeds"] = embeds
            
            if username:
                payload["username"] = username
            
            if avatar_url:
                payload["avatar_url"] = avatar_url
            
            async with self._session.post(url, json=payload) as response:
                if response.status in (200, 204):
                    return {"success": True, "provider": "discord"}
                else:
                    error_text = await response.text()
                    return {"success": False, "error": error_text}
                    
        except Exception as e:
            logger.error(f"Discord webhook error: {e}")
            return {"success": False, "error": str(e)}
    
    def format_alert_embed(
        self,
        title: str,
        message: str,
        alert_type: str,
        data: Optional[Dict[str, Any]] = None,
        action_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Format notification as Discord embed."""
        # Color based on alert type
        colors = {
            "critical": 0xFF0000,
            "high": 0xFF6600,
            "normal": 0x0066FF,
            "low": 0x00CC00,
        }
        color = colors.get(alert_type, 0x666666)
        
        embed = {
            "title": title,
            "description": message,
            "color": color,
            "timestamp": None,  # Will be set to current time by Discord
        }
        
        if data:
            fields = []
            for key, value in list(data.items())[:25]:  # Max 25 fields
                fields.append({
                    "name": key,
                    "value": str(value),
                    "inline": True,
                })
            embed["fields"] = fields
        
        if action_url:
            embed["url"] = action_url
        
        embed["footer"] = {"text": "IQ167 Trading System"}
        
        return embed


class MessagingService:
    """Unified messaging service for all platforms."""
    
    def __init__(self):
        self.slack = SlackService()
        self.telegram = TelegramService()
        self.discord = DiscordService()
    
    async def start(self) -> None:
        """Initialize all messaging services."""
        await self.slack.start()
        await self.telegram.start()
        await self.discord.start()
        logger.info("Messaging service started")
    
    async def stop(self) -> None:
        """Cleanup all messaging services."""
        await self.slack.stop()
        await self.telegram.stop()
        await self.discord.stop()
        logger.info("Messaging service stopped")
    
    async def send_slack(
        self,
        title: str,
        message: str,
        alert_type: str = "normal",
        data: Optional[Dict[str, Any]] = None,
        action_url: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Send notification to Slack."""
        blocks = self.slack.format_alert_blocks(
            title, message, alert_type, data, action_url
        )
        
        if user_id:
            return await self.slack.send_dm(user_id, message, blocks)
        else:
            return await self.slack.send_webhook(message, blocks)
    
    async def send_telegram(
        self,
        chat_id: str,
        title: str,
        message: str,
        alert_type: str = "normal",
        data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Send notification to Telegram."""
        text = self.telegram.format_alert_html(
            title, message, alert_type, data
        )
        return await self.telegram.send(chat_id, text)
    
    async def send_discord(
        self,
        title: str,
        message: str,
        alert_type: str = "normal",
        data: Optional[Dict[str, Any]] = None,
        action_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Send notification to Discord."""
        embed = self.discord.format_alert_embed(
            title, message, alert_type, data, action_url
        )
        return await self.discord.send_webhook("", embeds=[embed])


# Global messaging service instance
messaging_service = MessagingService()
