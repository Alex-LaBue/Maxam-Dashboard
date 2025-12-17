"""
IQ-167 V5.0 ULTRA - Notification Service Database Models

Comprehensive models for notifications, templates, subscriptions,
delivery tracking, and user preferences.
"""

import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any

from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Text,
    ForeignKey, Index, UniqueConstraint, CheckConstraint, Enum as SQLEnum
)
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from sqlalchemy.orm import relationship, Mapped, mapped_column
from sqlalchemy.sql import func

from database import Base


# =============================================================================
# Notification Model
# =============================================================================

class Notification(Base):
    """
    Core notification record.
    
    Stores all notifications with their content, recipients,
    channels, and delivery status.
    """
    __tablename__ = "notifications"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Notification identification
    notification_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    
    # Content
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    html_body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Template reference
    template_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("notification_templates.id"), nullable=True)
    template_data: Mapped[Dict] = mapped_column(JSONB, default=dict)
    
    # Recipients
    user_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    recipient_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    recipient_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    recipient_device_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    recipient_channel_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    recipients: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    
    # Channels
    channels: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    primary_channel: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    
    # Priority and timing
    priority: Mapped[str] = mapped_column(String(20), default="medium", index=True)
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Status
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    
    # Delivery tracking
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    clicked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Retry tracking
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    last_attempt_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Error tracking
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    error_details: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    
    # Source tracking
    source_service: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    source_event: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    correlation_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    
    # Attachments
    attachments: Mapped[Optional[List[Dict]]] = mapped_column(JSONB, nullable=True)
    
    # Action buttons
    actions: Mapped[Optional[List[Dict]]] = mapped_column(JSONB, nullable=True)
    
    # Metadata
    metadata: Mapped[Dict] = mapped_column(JSONB, default=dict)
    tags: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    
    # Deduplication
    dedup_key: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    template = relationship("NotificationTemplate", back_populates="notifications")
    deliveries = relationship("NotificationDelivery", back_populates="notification", cascade="all, delete-orphan")
    
    # Indexes
    __table_args__ = (
        Index("ix_notifications_user_status", "user_id", "status"),
        Index("ix_notifications_type_status", "notification_type", "status"),
        Index("ix_notifications_scheduled", "scheduled_at", "status"),
        Index("ix_notifications_created", "created_at"),
    )


# =============================================================================
# Notification Template Model
# =============================================================================

class NotificationTemplate(Base):
    """
    Notification templates for consistent messaging.
    
    Supports multiple channels with channel-specific content.
    """
    __tablename__ = "notification_templates"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Template identification
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Template type
    notification_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    
    # Template version
    version: Mapped[int] = mapped_column(Integer, default=1)
    
    # Default content
    default_title: Mapped[str] = mapped_column(String(500), nullable=False)
    default_body: Mapped[str] = mapped_column(Text, nullable=False)
    default_html_body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Channel-specific templates
    email_subject: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    email_body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    email_html: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    sms_body: Mapped[Optional[str]] = mapped_column(String(1600), nullable=True)
    
    push_title: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    push_body: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    push_data: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    
    slack_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    slack_blocks: Mapped[Optional[List[Dict]]] = mapped_column(JSONB, nullable=True)
    
    discord_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    discord_embed: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    
    telegram_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    teams_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    teams_card: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    
    webhook_payload: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    
    # Template variables schema
    variables_schema: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    required_variables: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    
    # Default settings
    default_priority: Mapped[str] = mapped_column(String(20), default="medium")
    default_channels: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    default_ttl_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    
    # Ownership
    owner: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Metadata
    metadata: Mapped[Dict] = mapped_column(JSONB, default=dict)
    tags: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    notifications = relationship("Notification", back_populates="template")


# =============================================================================
# Notification Delivery Model
# =============================================================================

class NotificationDelivery(Base):
    """
    Tracks delivery attempts for each notification-channel combination.
    """
    __tablename__ = "notification_deliveries"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Foreign keys
    notification_id: Mapped[str] = mapped_column(String(36), ForeignKey("notifications.id"), nullable=False, index=True)
    
    # Channel
    channel: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    
    # Recipient
    recipient: Mapped[str] = mapped_column(String(500), nullable=False)
    recipient_type: Mapped[str] = mapped_column(String(50), default="email")
    
    # Status
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    
    # Timing
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Provider response
    provider_message_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    provider_response: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    
    # Retry tracking
    attempt_number: Mapped[int] = mapped_column(Integer, default=1)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Error tracking
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Engagement tracking
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    clicked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    click_count: Mapped[int] = mapped_column(Integer, default=0)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    notification = relationship("Notification", back_populates="deliveries")
    
    # Indexes
    __table_args__ = (
        Index("ix_delivery_notification_channel", "notification_id", "channel"),
        Index("ix_delivery_status_retry", "status", "next_retry_at"),
    )


# =============================================================================
# User Subscription Model
# =============================================================================

class UserSubscription(Base):
    """
    User notification subscriptions and channel preferences.
    """
    __tablename__ = "user_subscriptions"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # User identification
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    
    # Subscription target
    notification_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    category: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    
    # Channel preference
    channel: Mapped[str] = mapped_column(String(50), nullable=False)
    
    # Status
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    
    # Channel-specific settings
    email_address: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone_number: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    device_token: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    webhook_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    slack_channel: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    discord_channel_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    telegram_chat_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Verification
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_token: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Unique constraint
    __table_args__ = (
        UniqueConstraint("user_id", "notification_type", "category", "channel", name="uq_user_subscription"),
        Index("ix_subscription_user_channel", "user_id", "channel"),
    )


# =============================================================================
# User Preferences Model
# =============================================================================

class UserPreferences(Base):
    """
    User notification preferences and settings.
    """
    __tablename__ = "user_preferences"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # User identification
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    
    # Global settings
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    
    # Quiet hours
    quiet_hours_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    quiet_hours_start: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # HH:MM format
    quiet_hours_end: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    quiet_hours_timezone: Mapped[str] = mapped_column(String(50), default="UTC")
    quiet_hours_bypass_critical: Mapped[bool] = mapped_column(Boolean, default=True)
    
    # Channel preferences (default channels)
    preferred_channels: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    fallback_channels: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    
    # Category preferences
    enabled_categories: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    disabled_categories: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    
    # Frequency settings
    digest_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    digest_frequency: Mapped[str] = mapped_column(String(20), default="daily")  # hourly, daily, weekly
    digest_time: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # HH:MM format
    
    # Priority settings
    min_priority: Mapped[str] = mapped_column(String(20), default="low")  # Only receive >= this priority
    
    # Language and locale
    language: Mapped[str] = mapped_column(String(10), default="en")
    locale: Mapped[str] = mapped_column(String(20), default="en-US")
    timezone: Mapped[str] = mapped_column(String(50), default="UTC")
    
    # Contact info
    primary_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    primary_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    
    # Additional settings
    settings: Mapped[Dict] = mapped_column(JSONB, default=dict)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


# =============================================================================
# Device Registration Model
# =============================================================================

class DeviceRegistration(Base):
    """
    User device registrations for push notifications.
    """
    __tablename__ = "device_registrations"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # User
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    
    # Device identification
    device_id: Mapped[str] = mapped_column(String(255), nullable=False)
    device_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    device_type: Mapped[str] = mapped_column(String(50), nullable=False)  # ios, android, web
    
    # Push token
    push_token: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    push_provider: Mapped[str] = mapped_column(String(50), nullable=False)  # fcm, apns, webpush
    
    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    
    # Metadata
    app_version: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    os_version: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    
    # Last activity
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Unique constraint
    __table_args__ = (
        UniqueConstraint("user_id", "device_id", "push_provider", name="uq_device_registration"),
    )


# =============================================================================
# Webhook Endpoint Model
# =============================================================================

class WebhookEndpoint(Base):
    """
    Registered webhook endpoints for notifications.
    """
    __tablename__ = "webhook_endpoints"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Owner
    user_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    
    # Endpoint identification
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # URL configuration
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    method: Mapped[str] = mapped_column(String(10), default="POST")
    
    # Authentication
    auth_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # none, basic, bearer, hmac
    auth_config: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    
    # Secret for signing
    secret: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # Headers
    custom_headers: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    
    # Subscriptions
    notification_types: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    categories: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    
    # Status
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    
    # Health tracking
    last_success_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_failure_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    
    # Rate limiting
    rate_limit_per_minute: Mapped[int] = mapped_column(Integer, default=60)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


# =============================================================================
# Notification Queue Model
# =============================================================================

class NotificationQueue(Base):
    """
    Queue for pending notifications.
    """
    __tablename__ = "notification_queue"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Reference
    notification_id: Mapped[str] = mapped_column(String(36), ForeignKey("notifications.id"), nullable=False, index=True)
    delivery_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("notification_deliveries.id"), nullable=True)
    
    # Queue info
    queue_name: Mapped[str] = mapped_column(String(50), default="default", index=True)
    priority: Mapped[int] = mapped_column(Integer, default=3, index=True)
    
    # Status
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    
    # Timing
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    visible_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    claimed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Worker
    claimed_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Retry
    attempt_number: Mapped[int] = mapped_column(Integer, default=1)
    
    # Indexes
    __table_args__ = (
        Index("ix_queue_pending", "status", "visible_at", "priority"),
    )


# =============================================================================
# Notification Metric Model
# =============================================================================

class NotificationMetric(Base):
    """
    Aggregated notification metrics.
    """
    __tablename__ = "notification_metrics"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Metric identification
    metric_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    metric_type: Mapped[str] = mapped_column(String(50), nullable=False)
    
    # Dimensions
    channel: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    notification_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    category: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    
    # Values
    value: Mapped[float] = mapped_column(Float, nullable=False)
    count: Mapped[int] = mapped_column(Integer, default=1)
    
    # Time bucket
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    granularity: Mapped[str] = mapped_column(String(20), default="hour")  # minute, hour, day
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    
    # Indexes
    __table_args__ = (
        Index("ix_metric_period_type", "period_start", "metric_name", "channel"),
    )


# =============================================================================
# Unsubscribe Token Model
# =============================================================================

class UnsubscribeToken(Base):
    """
    One-time tokens for unsubscribe links.
    """
    __tablename__ = "unsubscribe_tokens"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Token
    token: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    
    # Target
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    notification_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    category: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    channel: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    
    # Status
    is_used: Mapped[bool] = mapped_column(Boolean, default=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Expiry
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# =============================================================================
# Notification Batch Model
# =============================================================================

class NotificationBatch(Base):
    """
    Batch notifications for bulk sending.
    """
    __tablename__ = "notification_batches"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Batch info
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Template
    template_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("notification_templates.id"), nullable=True)
    
    # Content
    notification_type: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    channels: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    
    # Scheduling
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Status
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    
    # Progress
    total_recipients: Mapped[int] = mapped_column(Integer, default=0)
    sent_count: Mapped[int] = mapped_column(Integer, default=0)
    delivered_count: Mapped[int] = mapped_column(Integer, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, default=0)
    
    # Timing
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Owner
    created_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
