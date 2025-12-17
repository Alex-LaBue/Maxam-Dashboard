"""
IQ-167 V5.0 ULTRA - Notification Providers

Channel-specific delivery provider implementations.

Email Providers:
- SMTPProvider: Direct SMTP email delivery
- SendGridProvider: SendGrid API integration
- SESProvider: AWS SES integration

SMS Providers:
- TwilioProvider: Twilio SMS/MMS delivery
- SNSProvider: AWS SNS SMS delivery

Push Providers:
- FCMProvider: Firebase Cloud Messaging
- APNSProvider: Apple Push Notification Service
- WebPushProvider: Web Push notifications (VAPID)

Chat Providers:
- SlackProvider: Slack API and webhooks
- DiscordProvider: Discord bot and webhooks
- TelegramProvider: Telegram Bot API
- TeamsProvider: Microsoft Teams webhooks

Webhook Provider:
- HTTPWebhookProvider: Generic HTTP webhook delivery
"""

# Base provider interface
class BaseProvider:
    """Base class for notification providers."""
    
    async def send(self, notification, recipient):
        """Send a notification to a recipient."""
        raise NotImplementedError
    
    async def check_status(self, message_id):
        """Check delivery status of a message."""
        raise NotImplementedError
    
    async def validate_recipient(self, recipient):
        """Validate recipient format for this channel."""
        raise NotImplementedError


__all__ = ["BaseProvider"]
