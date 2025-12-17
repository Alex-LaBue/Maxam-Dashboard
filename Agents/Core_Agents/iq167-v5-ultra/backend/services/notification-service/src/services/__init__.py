"""
Services module for notification service.
"""
from src.services.email_service import email_service, EmailService
from src.services.push_service import push_service, PushNotificationService
from src.services.sms_service import sms_service, SMSService
from src.services.webhook_service import webhook_service, WebhookService
from src.services.messaging_service import (
    messaging_service,
    MessagingService,
    SlackService,
    TelegramService,
    DiscordService,
)
from src.services.notification_manager import notification_manager, NotificationManager

__all__ = [
    "email_service",
    "EmailService",
    "push_service",
    "PushNotificationService",
    "sms_service",
    "SMSService",
    "webhook_service",
    "WebhookService",
    "messaging_service",
    "MessagingService",
    "SlackService",
    "TelegramService",
    "DiscordService",
    "notification_manager",
    "NotificationManager",
]
