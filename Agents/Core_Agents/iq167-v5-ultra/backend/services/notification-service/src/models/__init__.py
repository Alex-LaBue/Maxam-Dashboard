"""
Database models for notification service.
"""
import enum
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from src.core.database import Base


class NotificationChannel(str, enum.Enum):
    """Notification delivery channels."""
    EMAIL = "email"
    PUSH = "push"
    SMS = "sms"
    IN_APP = "in_app"
    WEBHOOK = "webhook"
    SLACK = "slack"
    TELEGRAM = "telegram"
    DISCORD = "discord"


class NotificationPriority(str, enum.Enum):
    """Notification priority levels."""
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class NotificationStatus(str, enum.Enum):
    """Notification delivery status."""
    PENDING = "pending"
    QUEUED = "queued"
    SENDING = "sending"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    CANCELLED = "cancelled"


class NotificationCategory(str, enum.Enum):
    """Notification categories."""
    TRADING = "trading"
    RISK = "risk"
    SYSTEM = "system"
    AGENT = "agent"
    ACCOUNT = "account"
    SECURITY = "security"
    MARKETING = "marketing"
    REPORT = "report"


class AlertType(str, enum.Enum):
    """Alert types for trading alerts."""
    PRICE_ALERT = "price_alert"
    VOLUME_ALERT = "volume_alert"
    ORDER_FILLED = "order_filled"
    ORDER_CANCELLED = "order_cancelled"
    ORDER_REJECTED = "order_rejected"
    POSITION_OPENED = "position_opened"
    POSITION_CLOSED = "position_closed"
    STOP_LOSS_TRIGGERED = "stop_loss_triggered"
    TAKE_PROFIT_TRIGGERED = "take_profit_triggered"
    LIQUIDATION_WARNING = "liquidation_warning"
    MARGIN_CALL = "margin_call"
    RISK_LIMIT_BREACH = "risk_limit_breach"
    AGENT_SIGNAL = "agent_signal"
    SYSTEM_ALERT = "system_alert"
    SECURITY_ALERT = "security_alert"


class Notification(Base):
    """Notification model."""
    __tablename__ = "notifications"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    
    # Notification content
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    data = Column(JSON, nullable=True)  # Additional structured data
    
    # Classification
    category = Column(
        Enum(NotificationCategory),
        default=NotificationCategory.SYSTEM,
        nullable=False
    )
    alert_type = Column(Enum(AlertType), nullable=True)
    priority = Column(
        Enum(NotificationPriority),
        default=NotificationPriority.NORMAL,
        nullable=False
    )
    
    # Delivery settings
    channels = Column(JSON, nullable=False)  # List of channels to deliver to
    template_id = Column(UUID(as_uuid=True), ForeignKey("notification_templates.id"), nullable=True)
    
    # Status tracking
    status = Column(
        Enum(NotificationStatus),
        default=NotificationStatus.PENDING,
        nullable=False
    )
    
    # User interaction
    read = Column(Boolean, default=False, nullable=False)
    read_at = Column(DateTime, nullable=True)
    action_url = Column(String(512), nullable=True)
    action_taken = Column(Boolean, default=False, nullable=False)
    
    # Scheduling
    scheduled_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    template = relationship("NotificationTemplate", back_populates="notifications")
    delivery_logs = relationship("DeliveryLog", back_populates="notification", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("ix_notifications_user_created", "user_id", "created_at"),
        Index("ix_notifications_user_category", "user_id", "category"),
        Index("ix_notifications_status", "status"),
        Index("ix_notifications_scheduled", "scheduled_at"),
    )


class DeliveryLog(Base):
    """Delivery attempt log for notifications."""
    __tablename__ = "delivery_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    notification_id = Column(
        UUID(as_uuid=True),
        ForeignKey("notifications.id", ondelete="CASCADE"),
        nullable=False
    )
    
    # Delivery details
    channel = Column(Enum(NotificationChannel), nullable=False)
    status = Column(Enum(NotificationStatus), nullable=False)
    
    # Provider info
    provider = Column(String(50), nullable=True)  # e.g., "sendgrid", "firebase", "twilio"
    provider_message_id = Column(String(255), nullable=True)
    
    # Response tracking
    response_code = Column(Integer, nullable=True)
    response_message = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    
    # Retry tracking
    attempt_number = Column(Integer, default=1, nullable=False)
    retry_at = Column(DateTime, nullable=True)
    
    # Timestamps
    sent_at = Column(DateTime, nullable=True)
    delivered_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    notification = relationship("Notification", back_populates="delivery_logs")
    
    __table_args__ = (
        Index("ix_delivery_logs_notification", "notification_id"),
        Index("ix_delivery_logs_status", "status"),
        Index("ix_delivery_logs_retry", "retry_at"),
    )


class NotificationTemplate(Base):
    """Email and notification templates."""
    __tablename__ = "notification_templates"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Template identification
    name = Column(String(100), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    category = Column(Enum(NotificationCategory), nullable=False)
    
    # Template content
    subject_template = Column(String(255), nullable=True)  # For emails
    title_template = Column(String(255), nullable=False)
    body_template = Column(Text, nullable=False)
    html_template = Column(Text, nullable=True)  # HTML version for emails
    
    # Channel-specific templates
    push_template = Column(JSON, nullable=True)  # {title, body, image_url, action_url}
    sms_template = Column(Text, nullable=True)
    slack_template = Column(JSON, nullable=True)  # Slack block format
    
    # Template variables
    variables = Column(JSON, nullable=True)  # List of expected variables
    default_values = Column(JSON, nullable=True)  # Default variable values
    
    # Settings
    channels = Column(JSON, nullable=False)  # Supported channels
    priority = Column(Enum(NotificationPriority), default=NotificationPriority.NORMAL)
    
    # Status
    active = Column(Boolean, default=True, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    notifications = relationship("Notification", back_populates="template")


class UserNotificationPreference(Base):
    """User notification preferences."""
    __tablename__ = "user_notification_preferences"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), unique=True, nullable=False, index=True)
    
    # Global settings
    notifications_enabled = Column(Boolean, default=True, nullable=False)
    quiet_hours_enabled = Column(Boolean, default=False, nullable=False)
    quiet_hours_start = Column(String(5), nullable=True)  # HH:MM format
    quiet_hours_end = Column(String(5), nullable=True)
    timezone = Column(String(50), default="UTC", nullable=False)
    
    # Channel preferences (enabled/disabled per channel)
    email_enabled = Column(Boolean, default=True, nullable=False)
    push_enabled = Column(Boolean, default=True, nullable=False)
    sms_enabled = Column(Boolean, default=False, nullable=False)
    in_app_enabled = Column(Boolean, default=True, nullable=False)
    webhook_enabled = Column(Boolean, default=False, nullable=False)
    slack_enabled = Column(Boolean, default=False, nullable=False)
    telegram_enabled = Column(Boolean, default=False, nullable=False)
    discord_enabled = Column(Boolean, default=False, nullable=False)
    
    # Category preferences (JSON: {category: {enabled, channels, priority_threshold}})
    category_preferences = Column(JSON, nullable=True)
    
    # Alert preferences (JSON: {alert_type: {enabled, channels, threshold}})
    alert_preferences = Column(JSON, nullable=True)
    
    # Frequency settings
    digest_enabled = Column(Boolean, default=False, nullable=False)
    digest_frequency = Column(String(20), default="daily")  # daily, weekly
    digest_time = Column(String(5), default="09:00")  # HH:MM
    
    # Contact info
    email_address = Column(String(255), nullable=True)
    phone_number = Column(String(20), nullable=True)
    slack_user_id = Column(String(50), nullable=True)
    telegram_chat_id = Column(String(50), nullable=True)
    discord_user_id = Column(String(50), nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class WebhookEndpoint(Base):
    """User webhook endpoints for notifications."""
    __tablename__ = "webhook_endpoints"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    
    # Endpoint configuration
    name = Column(String(100), nullable=False)
    url = Column(String(512), nullable=False)
    secret = Column(String(255), nullable=True)  # For HMAC signing
    
    # Settings
    enabled = Column(Boolean, default=True, nullable=False)
    categories = Column(JSON, nullable=True)  # Filter by categories
    alert_types = Column(JSON, nullable=True)  # Filter by alert types
    
    # Headers and auth
    headers = Column(JSON, nullable=True)  # Custom headers
    auth_type = Column(String(20), nullable=True)  # none, basic, bearer, hmac
    auth_value = Column(String(255), nullable=True)  # Auth credentials
    
    # Health tracking
    last_triggered_at = Column(DateTime, nullable=True)
    last_success_at = Column(DateTime, nullable=True)
    last_failure_at = Column(DateTime, nullable=True)
    failure_count = Column(Integer, default=0, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_webhook_user_name"),
    )


class PriceAlert(Base):
    """Price alert configuration."""
    __tablename__ = "price_alerts"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    
    # Alert configuration
    symbol = Column(String(20), nullable=False)
    condition = Column(String(20), nullable=False)  # above, below, crosses_above, crosses_below
    price = Column(String(50), nullable=False)  # Store as string to preserve precision
    
    # Recurrence
    recurring = Column(Boolean, default=False, nullable=False)
    cooldown_minutes = Column(Integer, default=60, nullable=False)
    
    # Status
    enabled = Column(Boolean, default=True, nullable=False)
    triggered = Column(Boolean, default=False, nullable=False)
    triggered_at = Column(DateTime, nullable=True)
    triggered_price = Column(String(50), nullable=True)
    
    # Delivery
    channels = Column(JSON, nullable=False)  # Channels to deliver to
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)
    
    __table_args__ = (
        Index("ix_price_alerts_user_symbol", "user_id", "symbol"),
        Index("ix_price_alerts_enabled", "enabled"),
    )


class NotificationBatch(Base):
    """Batch notification jobs."""
    __tablename__ = "notification_batches"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Batch info
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    
    # Target
    user_ids = Column(JSON, nullable=True)  # Specific users or null for all
    user_filter = Column(JSON, nullable=True)  # Filter criteria
    
    # Content
    template_id = Column(UUID(as_uuid=True), ForeignKey("notification_templates.id"), nullable=True)
    title = Column(String(255), nullable=True)
    message = Column(Text, nullable=True)
    data = Column(JSON, nullable=True)
    
    # Settings
    category = Column(Enum(NotificationCategory), nullable=False)
    priority = Column(Enum(NotificationPriority), default=NotificationPriority.NORMAL)
    channels = Column(JSON, nullable=False)
    
    # Scheduling
    scheduled_at = Column(DateTime, nullable=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    
    # Progress tracking
    status = Column(String(20), default="pending", nullable=False)  # pending, running, completed, failed
    total_count = Column(Integer, default=0, nullable=False)
    sent_count = Column(Integer, default=0, nullable=False)
    failed_count = Column(Integer, default=0, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
