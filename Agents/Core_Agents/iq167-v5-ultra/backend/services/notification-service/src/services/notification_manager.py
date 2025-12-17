"""
Notification Manager Service.
Orchestrates notification delivery across all channels.
"""
import asyncio
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from jinja2 import Environment, BaseLoader
from sqlalchemy import select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.database import get_db_session
from src.core.redis import redis_client
from src.models import (
    Notification,
    NotificationTemplate,
    UserNotificationPreference,
    DeliveryLog,
    NotificationChannel,
    NotificationPriority,
    NotificationStatus,
    NotificationCategory,
    AlertType,
)
from src.services.email_service import email_service
from src.services.push_service import push_service
from src.services.sms_service import sms_service
from src.services.webhook_service import webhook_service
from src.services.messaging_service import messaging_service

logger = logging.getLogger(__name__)


class NotificationManager:
    """Central notification management service."""
    
    def __init__(self):
        self._jinja_env = Environment(loader=BaseLoader())
        self._running = False
    
    async def start(self) -> None:
        """Initialize notification manager."""
        await email_service.start()
        await push_service.start()
        await sms_service.start()
        await webhook_service.start()
        await messaging_service.start()
        self._running = True
        logger.info("Notification manager started")
    
    async def stop(self) -> None:
        """Cleanup notification manager."""
        self._running = False
        await email_service.stop()
        await push_service.stop()
        await sms_service.stop()
        await webhook_service.stop()
        await messaging_service.stop()
        logger.info("Notification manager stopped")
    
    async def send(
        self,
        user_id: str,
        title: str,
        message: str,
        category: NotificationCategory = NotificationCategory.SYSTEM,
        priority: NotificationPriority = NotificationPriority.NORMAL,
        alert_type: Optional[AlertType] = None,
        channels: Optional[List[NotificationChannel]] = None,
        data: Optional[Dict[str, Any]] = None,
        action_url: Optional[str] = None,
        template_id: Optional[str] = None,
        template_variables: Optional[Dict[str, Any]] = None,
        scheduled_at: Optional[datetime] = None,
        expires_at: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """
        Send a notification to a user.
        
        Args:
            user_id: Target user ID
            title: Notification title
            message: Notification message
            category: Notification category
            priority: Priority level
            alert_type: Specific alert type
            channels: Override channels (uses preferences if not specified)
            data: Additional data payload
            action_url: Action URL
            template_id: Use template for content
            template_variables: Variables for template
            scheduled_at: Schedule for later delivery
            expires_at: Expiration time
        
        Returns:
            Dict with notification ID and delivery results
        """
        async with get_db_session() as session:
            # Get user preferences
            preferences = await self._get_user_preferences(session, user_id)
            
            # Check if notifications are enabled
            if preferences and not preferences.notifications_enabled:
                return {"success": False, "error": "Notifications disabled by user"}
            
            # Check quiet hours
            if preferences and self._is_quiet_hours(preferences):
                if priority not in (NotificationPriority.HIGH, NotificationPriority.CRITICAL):
                    # Queue for later
                    scheduled_at = self._get_quiet_hours_end(preferences)
            
            # Apply template if provided
            if template_id:
                title, message = await self._apply_template(
                    session, template_id, template_variables or {}
                )
            
            # Determine channels
            delivery_channels = await self._determine_channels(
                preferences, category, priority, channels
            )
            
            if not delivery_channels:
                return {"success": False, "error": "No delivery channels available"}
            
            # Create notification record
            notification = Notification(
                id=uuid4(),
                user_id=UUID(user_id),
                title=title,
                message=message,
                data=data,
                category=category,
                alert_type=alert_type,
                priority=priority,
                channels=[c.value for c in delivery_channels],
                template_id=UUID(template_id) if template_id else None,
                status=NotificationStatus.PENDING if not scheduled_at else NotificationStatus.QUEUED,
                action_url=action_url,
                scheduled_at=scheduled_at,
                expires_at=expires_at,
            )
            session.add(notification)
            await session.flush()
            
            # If scheduled, return early
            if scheduled_at:
                await session.commit()
                return {
                    "success": True,
                    "notification_id": str(notification.id),
                    "scheduled_at": scheduled_at.isoformat(),
                }
            
            # Deliver notification
            notification.status = NotificationStatus.SENDING
            await session.flush()
            
            results = await self._deliver(
                session=session,
                notification=notification,
                preferences=preferences,
                channels=delivery_channels,
            )
            
            # Update status
            if results["sent"] > 0:
                notification.status = NotificationStatus.SENT
            else:
                notification.status = NotificationStatus.FAILED
            
            await session.commit()
            
            return {
                "success": results["sent"] > 0,
                "notification_id": str(notification.id),
                "results": results,
            }
    
    async def send_alert(
        self,
        user_id: str,
        alert_type: AlertType,
        title: str,
        message: str,
        data: Optional[Dict[str, Any]] = None,
        action_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Send a trading alert."""
        # Map alert types to priorities
        priority_map = {
            AlertType.LIQUIDATION_WARNING: NotificationPriority.CRITICAL,
            AlertType.MARGIN_CALL: NotificationPriority.CRITICAL,
            AlertType.RISK_LIMIT_BREACH: NotificationPriority.HIGH,
            AlertType.STOP_LOSS_TRIGGERED: NotificationPriority.HIGH,
            AlertType.SECURITY_ALERT: NotificationPriority.CRITICAL,
            AlertType.ORDER_REJECTED: NotificationPriority.HIGH,
        }
        priority = priority_map.get(alert_type, NotificationPriority.NORMAL)
        
        # Check cooldown
        if await redis_client.check_alert_cooldown(
            alert_type.value, user_id, settings.alert_cooldown_seconds
        ):
            logger.debug(f"Alert {alert_type} in cooldown for user {user_id}")
            return {"success": False, "error": "Alert in cooldown period"}
        
        # Determine category
        category_map = {
            AlertType.PRICE_ALERT: NotificationCategory.TRADING,
            AlertType.ORDER_FILLED: NotificationCategory.TRADING,
            AlertType.AGENT_SIGNAL: NotificationCategory.AGENT,
            AlertType.SECURITY_ALERT: NotificationCategory.SECURITY,
            AlertType.SYSTEM_ALERT: NotificationCategory.SYSTEM,
        }
        category = category_map.get(alert_type, NotificationCategory.TRADING)
        
        # For critical alerts, use all critical channels
        channels = None
        if priority == NotificationPriority.CRITICAL:
            channels = [
                NotificationChannel(c)
                for c in settings.critical_channels_list
            ]
        
        result = await self.send(
            user_id=user_id,
            title=title,
            message=message,
            category=category,
            priority=priority,
            alert_type=alert_type,
            channels=channels,
            data=data,
            action_url=action_url,
        )
        
        # Set cooldown on success
        if result.get("success"):
            await redis_client.set_alert_cooldown(
                alert_type.value, user_id, settings.alert_cooldown_seconds
            )
        
        return result
    
    async def send_batch(
        self,
        user_ids: List[str],
        title: str,
        message: str,
        category: NotificationCategory = NotificationCategory.SYSTEM,
        priority: NotificationPriority = NotificationPriority.NORMAL,
        channels: Optional[List[NotificationChannel]] = None,
        data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Send notification to multiple users."""
        results = {"sent": 0, "failed": 0, "errors": []}
        
        for user_id in user_ids:
            try:
                result = await self.send(
                    user_id=user_id,
                    title=title,
                    message=message,
                    category=category,
                    priority=priority,
                    channels=channels,
                    data=data,
                )
                
                if result.get("success"):
                    results["sent"] += 1
                else:
                    results["failed"] += 1
                    results["errors"].append({
                        "user_id": user_id,
                        "error": result.get("error"),
                    })
                    
            except Exception as e:
                results["failed"] += 1
                results["errors"].append({
                    "user_id": user_id,
                    "error": str(e),
                })
            
            # Rate limiting
            await asyncio.sleep(0.01)
        
        return results
    
    async def _deliver(
        self,
        session: AsyncSession,
        notification: Notification,
        preferences: Optional[UserNotificationPreference],
        channels: List[NotificationChannel],
    ) -> Dict[str, Any]:
        """Deliver notification through channels."""
        results = {"sent": 0, "failed": 0, "channels": []}
        
        user_id = str(notification.user_id)
        
        for channel in channels:
            delivery_result = await self._deliver_channel(
                notification=notification,
                preferences=preferences,
                channel=channel,
            )
            
            # Create delivery log
            log = DeliveryLog(
                notification_id=notification.id,
                channel=channel,
                status=NotificationStatus.SENT if delivery_result.get("success") else NotificationStatus.FAILED,
                provider=delivery_result.get("provider"),
                provider_message_id=delivery_result.get("message_id"),
                error_message=delivery_result.get("error"),
                sent_at=datetime.utcnow() if delivery_result.get("success") else None,
            )
            session.add(log)
            
            results["channels"].append({
                "channel": channel.value,
                "result": delivery_result,
            })
            
            if delivery_result.get("success"):
                results["sent"] += 1
            else:
                results["failed"] += 1
        
        return results
    
    async def _deliver_channel(
        self,
        notification: Notification,
        preferences: Optional[UserNotificationPreference],
        channel: NotificationChannel,
    ) -> Dict[str, Any]:
        """Deliver notification through specific channel."""
        user_id = str(notification.user_id)
        priority = notification.priority.value if notification.priority else "normal"
        
        try:
            if channel == NotificationChannel.EMAIL:
                if not preferences or not preferences.email_address:
                    return {"success": False, "error": "No email address"}
                
                return await email_service.send(
                    to=preferences.email_address,
                    subject=notification.title,
                    body=notification.message,
                    html_body=self._format_html_email(notification),
                )
            
            elif channel == NotificationChannel.PUSH:
                return await push_service.send(
                    user_id=user_id,
                    title=notification.title,
                    body=notification.message,
                    data=notification.data,
                    action_url=notification.action_url,
                    priority="high" if notification.priority in (
                        NotificationPriority.HIGH, NotificationPriority.CRITICAL
                    ) else "normal",
                )
            
            elif channel == NotificationChannel.SMS:
                if not preferences or not preferences.phone_number:
                    return {"success": False, "error": "No phone number"}
                
                sms_message = f"{notification.title}\n{notification.message}"
                return await sms_service.send(
                    to=preferences.phone_number,
                    message=sms_message[:1600],  # SMS limit
                )
            
            elif channel == NotificationChannel.IN_APP:
                # In-app notifications are stored in DB and delivered via WebSocket
                await redis_client.publish(
                    f"notifications:{user_id}",
                    {
                        "type": "notification",
                        "id": str(notification.id),
                        "title": notification.title,
                        "message": notification.message,
                        "category": notification.category.value,
                        "priority": priority,
                        "action_url": notification.action_url,
                        "data": notification.data,
                        "timestamp": datetime.utcnow().isoformat(),
                    },
                )
                return {"success": True, "provider": "in_app"}
            
            elif channel == NotificationChannel.WEBHOOK:
                return await webhook_service.send(
                    user_id=user_id,
                    event_type=f"notification.{notification.category.value}",
                    payload={
                        "id": str(notification.id),
                        "title": notification.title,
                        "message": notification.message,
                        "category": notification.category.value,
                        "priority": priority,
                        "alert_type": notification.alert_type.value if notification.alert_type else None,
                        "data": notification.data,
                        "action_url": notification.action_url,
                    },
                )
            
            elif channel == NotificationChannel.SLACK:
                if not preferences or not preferences.slack_user_id:
                    return await messaging_service.send_slack(
                        title=notification.title,
                        message=notification.message,
                        alert_type=priority,
                        data=notification.data,
                        action_url=notification.action_url,
                    )
                else:
                    return await messaging_service.send_slack(
                        title=notification.title,
                        message=notification.message,
                        alert_type=priority,
                        data=notification.data,
                        action_url=notification.action_url,
                        user_id=preferences.slack_user_id,
                    )
            
            elif channel == NotificationChannel.TELEGRAM:
                if not preferences or not preferences.telegram_chat_id:
                    return {"success": False, "error": "No Telegram chat ID"}
                
                return await messaging_service.send_telegram(
                    chat_id=preferences.telegram_chat_id,
                    title=notification.title,
                    message=notification.message,
                    alert_type=priority,
                    data=notification.data,
                )
            
            elif channel == NotificationChannel.DISCORD:
                return await messaging_service.send_discord(
                    title=notification.title,
                    message=notification.message,
                    alert_type=priority,
                    data=notification.data,
                    action_url=notification.action_url,
                )
            
            else:
                return {"success": False, "error": f"Unknown channel: {channel}"}
                
        except Exception as e:
            logger.error(f"Delivery error for {channel}: {e}")
            return {"success": False, "error": str(e)}
    
    async def _get_user_preferences(
        self,
        session: AsyncSession,
        user_id: str,
    ) -> Optional[UserNotificationPreference]:
        """Get user notification preferences."""
        # Check cache first
        cached = await redis_client.get_user_preferences(user_id)
        if cached:
            return UserNotificationPreference(**cached)
        
        # Query database
        result = await session.execute(
            select(UserNotificationPreference).where(
                UserNotificationPreference.user_id == UUID(user_id)
            )
        )
        preferences = result.scalar_one_or_none()
        
        # Cache preferences
        if preferences:
            await redis_client.cache_user_preferences(
                user_id,
                {
                    "notifications_enabled": preferences.notifications_enabled,
                    "quiet_hours_enabled": preferences.quiet_hours_enabled,
                    "quiet_hours_start": preferences.quiet_hours_start,
                    "quiet_hours_end": preferences.quiet_hours_end,
                    "timezone": preferences.timezone,
                    "email_enabled": preferences.email_enabled,
                    "push_enabled": preferences.push_enabled,
                    "sms_enabled": preferences.sms_enabled,
                    "in_app_enabled": preferences.in_app_enabled,
                    "webhook_enabled": preferences.webhook_enabled,
                    "slack_enabled": preferences.slack_enabled,
                    "telegram_enabled": preferences.telegram_enabled,
                    "discord_enabled": preferences.discord_enabled,
                    "email_address": preferences.email_address,
                    "phone_number": preferences.phone_number,
                    "slack_user_id": preferences.slack_user_id,
                    "telegram_chat_id": preferences.telegram_chat_id,
                    "discord_user_id": preferences.discord_user_id,
                    "category_preferences": preferences.category_preferences,
                    "alert_preferences": preferences.alert_preferences,
                },
            )
        
        return preferences
    
    async def _determine_channels(
        self,
        preferences: Optional[UserNotificationPreference],
        category: NotificationCategory,
        priority: NotificationPriority,
        override_channels: Optional[List[NotificationChannel]],
    ) -> List[NotificationChannel]:
        """Determine which channels to use for delivery."""
        if override_channels:
            return override_channels
        
        channels = []
        
        # Default channels based on priority
        if priority == NotificationPriority.CRITICAL:
            channels = [
                NotificationChannel.EMAIL,
                NotificationChannel.PUSH,
                NotificationChannel.SMS,
                NotificationChannel.IN_APP,
            ]
        elif priority == NotificationPriority.HIGH:
            channels = [
                NotificationChannel.EMAIL,
                NotificationChannel.PUSH,
                NotificationChannel.IN_APP,
            ]
        else:
            channels = [
                NotificationChannel.IN_APP,
                NotificationChannel.PUSH,
            ]
        
        # Filter by user preferences
        if preferences:
            enabled_channels = []
            for channel in channels:
                channel_enabled = getattr(
                    preferences,
                    f"{channel.value}_enabled",
                    True,
                )
                if channel_enabled:
                    enabled_channels.append(channel)
            channels = enabled_channels
            
            # Check category preferences
            if preferences.category_preferences:
                cat_prefs = preferences.category_preferences.get(category.value, {})
                if not cat_prefs.get("enabled", True):
                    return []
                if cat_prefs.get("channels"):
                    channels = [
                        NotificationChannel(c)
                        for c in cat_prefs["channels"]
                        if c in [ch.value for ch in channels]
                    ]
        
        return channels
    
    async def _apply_template(
        self,
        session: AsyncSession,
        template_id: str,
        variables: Dict[str, Any],
    ) -> tuple[str, str]:
        """Apply notification template."""
        result = await session.execute(
            select(NotificationTemplate).where(
                NotificationTemplate.id == UUID(template_id),
                NotificationTemplate.active == True,
            )
        )
        template = result.scalar_one_or_none()
        
        if not template:
            raise ValueError(f"Template not found: {template_id}")
        
        # Merge with default values
        all_vars = {**(template.default_values or {}), **variables}
        
        # Render templates
        title_tpl = self._jinja_env.from_string(template.title_template)
        body_tpl = self._jinja_env.from_string(template.body_template)
        
        title = title_tpl.render(**all_vars)
        message = body_tpl.render(**all_vars)
        
        return title, message
    
    def _is_quiet_hours(self, preferences: UserNotificationPreference) -> bool:
        """Check if current time is in quiet hours."""
        if not preferences.quiet_hours_enabled:
            return False
        
        if not preferences.quiet_hours_start or not preferences.quiet_hours_end:
            return False
        
        from datetime import time
        import pytz
        
        try:
            tz = pytz.timezone(preferences.timezone)
            now = datetime.now(tz).time()
            
            start = time.fromisoformat(preferences.quiet_hours_start)
            end = time.fromisoformat(preferences.quiet_hours_end)
            
            if start <= end:
                return start <= now <= end
            else:
                return now >= start or now <= end
                
        except Exception:
            return False
    
    def _get_quiet_hours_end(
        self,
        preferences: UserNotificationPreference,
    ) -> datetime:
        """Get datetime when quiet hours end."""
        from datetime import time, timedelta
        import pytz
        
        try:
            tz = pytz.timezone(preferences.timezone)
            now = datetime.now(tz)
            end_time = time.fromisoformat(preferences.quiet_hours_end)
            
            end_dt = datetime.combine(now.date(), end_time)
            end_dt = tz.localize(end_dt)
            
            if end_dt <= now:
                end_dt += timedelta(days=1)
            
            return end_dt.astimezone(pytz.UTC).replace(tzinfo=None)
            
        except Exception:
            return datetime.utcnow() + timedelta(hours=8)
    
    def _format_html_email(self, notification: Notification) -> str:
        """Format notification as HTML email."""
        priority_colors = {
            NotificationPriority.CRITICAL: "#dc3545",
            NotificationPriority.HIGH: "#fd7e14",
            NotificationPriority.NORMAL: "#0d6efd",
            NotificationPriority.LOW: "#198754",
        }
        color = priority_colors.get(notification.priority, "#6c757d")
        
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                .header {{ background: {color}; color: white; padding: 20px; border-radius: 5px 5px 0 0; }}
                .content {{ background: #f8f9fa; padding: 20px; border-radius: 0 0 5px 5px; }}
                .message {{ background: white; padding: 15px; border-radius: 5px; margin: 10px 0; }}
                .button {{ display: inline-block; background: {color}; color: white; padding: 10px 20px;
                          text-decoration: none; border-radius: 5px; margin-top: 15px; }}
                .footer {{ text-align: center; color: #6c757d; font-size: 12px; margin-top: 20px; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h2 style="margin:0">{notification.title}</h2>
                </div>
                <div class="content">
                    <div class="message">
                        <p>{notification.message}</p>
                    </div>
        """
        
        if notification.data:
            html += '<div class="message"><h4>Details</h4><ul>'
            for key, value in notification.data.items():
                html += f"<li><strong>{key}:</strong> {value}</li>"
            html += "</ul></div>"
        
        if notification.action_url:
            html += f'<a href="{notification.action_url}" class="button">View Details</a>'
        
        html += """
                </div>
                <div class="footer">
                    <p>IQ167 Trading System - Maxam Capital</p>
                    <p>You received this notification based on your preferences.</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        return html


# Global notification manager instance
notification_manager = NotificationManager()
