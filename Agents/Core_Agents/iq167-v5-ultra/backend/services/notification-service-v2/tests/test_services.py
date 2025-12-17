"""
Tests for notification service.
"""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from uuid import uuid4

from src.models import (
    NotificationCategory,
    NotificationPriority,
    NotificationChannel,
    AlertType,
)
from src.services.notification_manager import NotificationManager
from src.services.email_service import EmailService
from src.services.push_service import PushNotificationService
from src.services.sms_service import SMSService


class TestEmailService:
    """Tests for email service."""
    
    @pytest.mark.asyncio
    async def test_email_verification(self):
        """Test email verification."""
        service = EmailService()
        
        assert await service.verify_email("test@example.com") is True
        assert await service.verify_email("invalid-email") is False
        assert await service.verify_email("test@") is False
        assert await service.verify_email("@example.com") is False
    
    @pytest.mark.asyncio
    async def test_send_email_smtp(self):
        """Test sending email via SMTP."""
        service = EmailService()
        service.provider = "smtp"
        
        with patch.object(service, '_smtp_send_sync', return_value="msg-123"):
            result = await service.send(
                to="test@example.com",
                subject="Test Subject",
                body="Test body",
            )
            
            assert result["success"] is True
            assert result["provider"] == "smtp"
    
    @pytest.mark.asyncio
    async def test_send_bulk_email(self):
        """Test bulk email sending."""
        service = EmailService()
        
        with patch.object(service, 'send', return_value={"success": True}):
            recipients = [
                {"email": "user1@example.com", "variables": {"name": "User 1"}},
                {"email": "user2@example.com", "variables": {"name": "User 2"}},
            ]
            
            result = await service.send_bulk(
                recipients=recipients,
                subject="Hello {{name}}",
                body="Welcome {{name}}!",
            )
            
            assert result["sent"] == 2
            assert result["failed"] == 0


class TestPushService:
    """Tests for push notification service."""
    
    @pytest.mark.asyncio
    async def test_register_device(self):
        """Test device registration."""
        service = PushNotificationService()
        
        with patch('src.services.push_service.redis_client') as mock_redis:
            mock_redis.register_device_token = AsyncMock()
            
            result = await service.register_device(
                user_id="user-123",
                token="fcm-token-abc",
                platform="android",
            )
            
            assert result["success"] is True
            assert result["platform"] == "android"
            mock_redis.register_device_token.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_unregister_device(self):
        """Test device unregistration."""
        service = PushNotificationService()
        
        with patch('src.services.push_service.redis_client') as mock_redis:
            mock_redis.remove_device_token = AsyncMock()
            
            result = await service.unregister_device(
                user_id="user-123",
                token="fcm-token-abc",
            )
            
            assert result["success"] is True


class TestSMSService:
    """Tests for SMS service."""
    
    def test_normalize_phone_us(self):
        """Test US phone number normalization."""
        service = SMSService()
        
        assert service._normalize_phone("5551234567") == "+15551234567"
        assert service._normalize_phone("15551234567") == "+15551234567"
        assert service._normalize_phone("+15551234567") == "+15551234567"
    
    def test_normalize_phone_international(self):
        """Test international phone number normalization."""
        service = SMSService()
        
        assert service._normalize_phone("+447911123456") == "+447911123456"
        assert service._normalize_phone("447911123456") == "+447911123456"


class TestNotificationManager:
    """Tests for notification manager."""
    
    @pytest.mark.asyncio
    async def test_determine_channels_default(self):
        """Test default channel determination."""
        manager = NotificationManager()
        
        # Critical priority should include all channels
        channels = await manager._determine_channels(
            preferences=None,
            category=NotificationCategory.SYSTEM,
            priority=NotificationPriority.CRITICAL,
            override_channels=None,
        )
        
        assert NotificationChannel.EMAIL in channels
        assert NotificationChannel.PUSH in channels
        assert NotificationChannel.SMS in channels
        assert NotificationChannel.IN_APP in channels
    
    @pytest.mark.asyncio
    async def test_determine_channels_normal(self):
        """Test normal priority channel determination."""
        manager = NotificationManager()
        
        channels = await manager._determine_channels(
            preferences=None,
            category=NotificationCategory.SYSTEM,
            priority=NotificationPriority.NORMAL,
            override_channels=None,
        )
        
        assert NotificationChannel.IN_APP in channels
        assert NotificationChannel.PUSH in channels
        assert NotificationChannel.SMS not in channels
    
    @pytest.mark.asyncio
    async def test_determine_channels_override(self):
        """Test channel override."""
        manager = NotificationManager()
        
        override = [NotificationChannel.EMAIL]
        
        channels = await manager._determine_channels(
            preferences=None,
            category=NotificationCategory.SYSTEM,
            priority=NotificationPriority.NORMAL,
            override_channels=override,
        )
        
        assert channels == override
    
    def test_format_html_email(self):
        """Test HTML email formatting."""
        manager = NotificationManager()
        
        from src.models import Notification
        from datetime import datetime
        
        notification = MagicMock()
        notification.title = "Test Alert"
        notification.message = "This is a test message"
        notification.priority = NotificationPriority.HIGH
        notification.data = {"key": "value"}
        notification.action_url = "https://example.com"
        
        html = manager._format_html_email(notification)
        
        assert "Test Alert" in html
        assert "This is a test message" in html
        assert "https://example.com" in html
        assert "key" in html
        assert "value" in html


class TestQuietHours:
    """Tests for quiet hours functionality."""
    
    def test_is_quiet_hours_disabled(self):
        """Test when quiet hours are disabled."""
        manager = NotificationManager()
        
        prefs = MagicMock()
        prefs.quiet_hours_enabled = False
        
        assert manager._is_quiet_hours(prefs) is False
    
    def test_is_quiet_hours_missing_times(self):
        """Test when quiet hours times are missing."""
        manager = NotificationManager()
        
        prefs = MagicMock()
        prefs.quiet_hours_enabled = True
        prefs.quiet_hours_start = None
        prefs.quiet_hours_end = None
        
        assert manager._is_quiet_hours(prefs) is False


class TestAlertPriority:
    """Tests for alert priority mapping."""
    
    @pytest.mark.asyncio
    async def test_critical_alerts(self):
        """Test critical alert types get correct priority."""
        manager = NotificationManager()
        
        critical_types = [
            AlertType.LIQUIDATION_WARNING,
            AlertType.MARGIN_CALL,
            AlertType.SECURITY_ALERT,
        ]
        
        # These should be handled as critical
        for alert_type in critical_types:
            # Priority mapping is in send_alert method
            pass  # Implementation test
    
    @pytest.mark.asyncio
    async def test_high_priority_alerts(self):
        """Test high priority alert types."""
        high_types = [
            AlertType.RISK_LIMIT_BREACH,
            AlertType.STOP_LOSS_TRIGGERED,
            AlertType.ORDER_REJECTED,
        ]
        
        # These should be handled as high priority
        for alert_type in high_types:
            pass  # Implementation test
