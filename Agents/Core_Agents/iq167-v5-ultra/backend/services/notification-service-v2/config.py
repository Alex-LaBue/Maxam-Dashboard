"""
IQ-167 V5.0 ULTRA - Notification Service Configuration

Multi-channel notification delivery system with comprehensive settings
for email, SMS, push, webhooks, and chat platforms.
"""

from functools import lru_cache
from typing import Dict, List, Optional, Any
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Notification service configuration settings."""
    
    # ==========================================================================
    # Service Configuration
    # ==========================================================================
    service_name: str = "notification-service"
    service_version: str = "5.0.0"
    service_port: int = 8024
    metrics_port: int = 9124
    environment: str = "development"
    debug: bool = False
    log_level: str = "INFO"
    
    # ==========================================================================
    # Database Configuration
    # ==========================================================================
    database_url: str = "postgresql+asyncpg://iq167:iq167pass@localhost:5432/iq167_notifications"
    database_pool_size: int = 20
    database_max_overflow: int = 10
    database_pool_timeout: int = 30
    database_pool_recycle: int = 1800
    database_echo: bool = False
    
    # ==========================================================================
    # Redis Configuration
    # ==========================================================================
    redis_url: str = "redis://localhost:6379/16"
    redis_max_connections: int = 20
    redis_socket_timeout: int = 5
    redis_socket_connect_timeout: int = 5
    
    # ==========================================================================
    # Kafka Configuration
    # ==========================================================================
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_notification_topic: str = "iq167.notifications"
    kafka_delivery_topic: str = "iq167.notification.delivery"
    kafka_event_topic: str = "iq167.notification.events"
    kafka_consumer_group: str = "notification-service"
    
    # ==========================================================================
    # Email Configuration (SMTP)
    # ==========================================================================
    smtp_enabled: bool = True
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False
    smtp_from_email: str = "notifications@maxamcapital.com"
    smtp_from_name: str = "Maxam Capital"
    smtp_timeout: int = 30
    smtp_max_connections: int = 5
    
    # SendGrid (Alternative)
    sendgrid_enabled: bool = False
    sendgrid_api_key: str = ""
    sendgrid_from_email: str = "notifications@maxamcapital.com"
    
    # AWS SES (Alternative)
    ses_enabled: bool = False
    ses_region: str = "us-east-1"
    ses_access_key: str = ""
    ses_secret_key: str = ""
    ses_from_email: str = "notifications@maxamcapital.com"
    
    # ==========================================================================
    # SMS Configuration
    # ==========================================================================
    sms_enabled: bool = True
    
    # Twilio
    twilio_enabled: bool = True
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""
    twilio_messaging_service_sid: str = ""
    
    # AWS SNS (Alternative)
    sns_enabled: bool = False
    sns_region: str = "us-east-1"
    sns_access_key: str = ""
    sns_secret_key: str = ""
    
    # ==========================================================================
    # Push Notification Configuration
    # ==========================================================================
    push_enabled: bool = True
    
    # Firebase Cloud Messaging
    fcm_enabled: bool = True
    fcm_credentials_file: str = ""
    fcm_project_id: str = ""
    
    # Apple Push Notification Service
    apns_enabled: bool = False
    apns_key_id: str = ""
    apns_team_id: str = ""
    apns_key_file: str = ""
    apns_bundle_id: str = ""
    apns_use_sandbox: bool = True
    
    # Web Push
    webpush_enabled: bool = True
    webpush_vapid_private_key: str = ""
    webpush_vapid_public_key: str = ""
    webpush_vapid_claims_email: str = "admin@maxamcapital.com"
    
    # ==========================================================================
    # Webhook Configuration
    # ==========================================================================
    webhook_enabled: bool = True
    webhook_timeout: int = 30
    webhook_max_retries: int = 3
    webhook_retry_delay: int = 60
    webhook_verify_ssl: bool = True
    webhook_max_payload_size: int = 1048576  # 1MB
    webhook_signature_header: str = "X-Webhook-Signature"
    webhook_signature_algorithm: str = "sha256"
    
    # ==========================================================================
    # Slack Configuration
    # ==========================================================================
    slack_enabled: bool = True
    slack_bot_token: str = ""
    slack_app_token: str = ""
    slack_signing_secret: str = ""
    slack_default_channel: str = "#notifications"
    slack_webhook_url: str = ""
    
    # ==========================================================================
    # Discord Configuration
    # ==========================================================================
    discord_enabled: bool = True
    discord_bot_token: str = ""
    discord_webhook_url: str = ""
    discord_default_channel_id: str = ""
    
    # ==========================================================================
    # Telegram Configuration
    # ==========================================================================
    telegram_enabled: bool = True
    telegram_bot_token: str = ""
    telegram_default_chat_id: str = ""
    telegram_parse_mode: str = "HTML"
    
    # ==========================================================================
    # Microsoft Teams Configuration
    # ==========================================================================
    teams_enabled: bool = False
    teams_webhook_url: str = ""
    
    # ==========================================================================
    # Notification Engine Settings
    # ==========================================================================
    # Queue settings
    queue_enabled: bool = True
    queue_workers: int = 4
    queue_batch_size: int = 100
    queue_poll_interval: float = 1.0
    queue_max_queue_size: int = 10000
    
    # Rate limiting
    rate_limit_enabled: bool = True
    rate_limit_per_user_minute: int = 60
    rate_limit_per_user_hour: int = 500
    rate_limit_per_channel_minute: int = 1000
    rate_limit_global_minute: int = 10000
    
    # Retry settings
    retry_enabled: bool = True
    retry_max_attempts: int = 3
    retry_initial_delay: int = 60
    retry_max_delay: int = 3600
    retry_exponential_base: float = 2.0
    retry_jitter: bool = True
    
    # Delivery settings
    delivery_timeout: int = 30
    delivery_batch_size: int = 50
    delivery_parallel_limit: int = 10
    
    # Deduplication
    dedup_enabled: bool = True
    dedup_window_seconds: int = 300
    dedup_key_ttl: int = 600
    
    # ==========================================================================
    # Template Settings
    # ==========================================================================
    template_cache_enabled: bool = True
    template_cache_ttl: int = 3600
    template_max_size: int = 65536  # 64KB
    template_engine: str = "jinja2"
    template_strict_mode: bool = True
    
    # ==========================================================================
    # Preferences Settings
    # ==========================================================================
    preferences_cache_enabled: bool = True
    preferences_cache_ttl: int = 300
    default_timezone: str = "UTC"
    quiet_hours_enabled: bool = True
    quiet_hours_start: str = "22:00"
    quiet_hours_end: str = "08:00"
    
    # ==========================================================================
    # History Settings
    # ==========================================================================
    history_enabled: bool = True
    history_retention_days: int = 90
    history_archive_enabled: bool = True
    history_archive_after_days: int = 30
    
    # ==========================================================================
    # Analytics Settings
    # ==========================================================================
    analytics_enabled: bool = True
    analytics_sample_rate: float = 1.0
    analytics_aggregation_interval: int = 60
    
    # ==========================================================================
    # Security Settings
    # ==========================================================================
    api_key_enabled: bool = True
    api_key_header: str = "X-API-Key"
    encryption_enabled: bool = True
    encryption_key: str = ""
    pii_masking_enabled: bool = True
    
    class Config:
        env_file = ".env"
        env_prefix = "NOTIFICATION_"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# =============================================================================
# Notification Channels
# =============================================================================

NOTIFICATION_CHANNELS: Dict[str, Dict[str, Any]] = {
    "email": {
        "name": "Email",
        "description": "Email notifications via SMTP, SendGrid, or AWS SES",
        "supports_html": True,
        "supports_attachments": True,
        "supports_templates": True,
        "max_recipients": 50,
        "rate_limit_default": 100,
        "priority_support": True,
        "providers": ["smtp", "sendgrid", "ses"]
    },
    "sms": {
        "name": "SMS",
        "description": "SMS text messages via Twilio or AWS SNS",
        "supports_html": False,
        "supports_attachments": False,
        "supports_templates": True,
        "max_recipients": 100,
        "rate_limit_default": 50,
        "priority_support": True,
        "max_length": 1600,
        "providers": ["twilio", "sns"]
    },
    "push": {
        "name": "Push Notification",
        "description": "Mobile and web push notifications",
        "supports_html": False,
        "supports_attachments": False,
        "supports_templates": True,
        "max_recipients": 1000,
        "rate_limit_default": 500,
        "priority_support": True,
        "providers": ["fcm", "apns", "webpush"]
    },
    "webhook": {
        "name": "Webhook",
        "description": "HTTP webhook callbacks",
        "supports_html": False,
        "supports_attachments": False,
        "supports_templates": True,
        "max_recipients": 10,
        "rate_limit_default": 100,
        "priority_support": False,
        "providers": ["http"]
    },
    "slack": {
        "name": "Slack",
        "description": "Slack workspace messages",
        "supports_html": False,
        "supports_attachments": True,
        "supports_templates": True,
        "max_recipients": 50,
        "rate_limit_default": 60,
        "priority_support": False,
        "supports_blocks": True,
        "providers": ["slack_api", "slack_webhook"]
    },
    "discord": {
        "name": "Discord",
        "description": "Discord server messages",
        "supports_html": False,
        "supports_attachments": True,
        "supports_templates": True,
        "max_recipients": 50,
        "rate_limit_default": 30,
        "priority_support": False,
        "supports_embeds": True,
        "providers": ["discord_bot", "discord_webhook"]
    },
    "telegram": {
        "name": "Telegram",
        "description": "Telegram bot messages",
        "supports_html": True,
        "supports_attachments": True,
        "supports_templates": True,
        "max_recipients": 100,
        "rate_limit_default": 30,
        "priority_support": False,
        "providers": ["telegram_bot"]
    },
    "teams": {
        "name": "Microsoft Teams",
        "description": "Microsoft Teams messages",
        "supports_html": False,
        "supports_attachments": True,
        "supports_templates": True,
        "max_recipients": 50,
        "rate_limit_default": 60,
        "priority_support": False,
        "supports_cards": True,
        "providers": ["teams_webhook"]
    },
    "in_app": {
        "name": "In-App",
        "description": "In-application notifications",
        "supports_html": True,
        "supports_attachments": False,
        "supports_templates": True,
        "max_recipients": 1000,
        "rate_limit_default": 1000,
        "priority_support": True,
        "providers": ["database", "websocket"]
    }
}


# =============================================================================
# Notification Types
# =============================================================================

NOTIFICATION_TYPES: Dict[str, Dict[str, Any]] = {
    # Trading Notifications
    "trade_executed": {
        "category": "trading",
        "description": "Trade execution confirmation",
        "default_channels": ["email", "push", "in_app"],
        "priority": "high",
        "template": "trade_executed"
    },
    "trade_failed": {
        "category": "trading",
        "description": "Trade execution failure",
        "default_channels": ["email", "push", "sms", "slack"],
        "priority": "critical",
        "template": "trade_failed"
    },
    "order_filled": {
        "category": "trading",
        "description": "Order fill notification",
        "default_channels": ["push", "in_app"],
        "priority": "medium",
        "template": "order_filled"
    },
    "order_cancelled": {
        "category": "trading",
        "description": "Order cancellation notification",
        "default_channels": ["push", "in_app"],
        "priority": "medium",
        "template": "order_cancelled"
    },
    
    # Risk Notifications
    "risk_alert": {
        "category": "risk",
        "description": "Risk threshold breach alert",
        "default_channels": ["email", "sms", "push", "slack"],
        "priority": "critical",
        "template": "risk_alert"
    },
    "drawdown_warning": {
        "category": "risk",
        "description": "Portfolio drawdown warning",
        "default_channels": ["email", "push", "slack"],
        "priority": "high",
        "template": "drawdown_warning"
    },
    "position_limit": {
        "category": "risk",
        "description": "Position limit reached",
        "default_channels": ["email", "push"],
        "priority": "high",
        "template": "position_limit"
    },
    "margin_call": {
        "category": "risk",
        "description": "Margin call warning",
        "default_channels": ["email", "sms", "push", "slack"],
        "priority": "critical",
        "template": "margin_call"
    },
    
    # Market Notifications
    "price_alert": {
        "category": "market",
        "description": "Price target reached",
        "default_channels": ["push", "in_app"],
        "priority": "medium",
        "template": "price_alert"
    },
    "market_open": {
        "category": "market",
        "description": "Market open notification",
        "default_channels": ["push"],
        "priority": "low",
        "template": "market_open"
    },
    "market_close": {
        "category": "market",
        "description": "Market close notification",
        "default_channels": ["push"],
        "priority": "low",
        "template": "market_close"
    },
    "volatility_spike": {
        "category": "market",
        "description": "Market volatility spike",
        "default_channels": ["push", "slack"],
        "priority": "high",
        "template": "volatility_spike"
    },
    
    # Portfolio Notifications
    "portfolio_summary": {
        "category": "portfolio",
        "description": "Daily portfolio summary",
        "default_channels": ["email"],
        "priority": "low",
        "template": "portfolio_summary"
    },
    "rebalance_complete": {
        "category": "portfolio",
        "description": "Portfolio rebalancing complete",
        "default_channels": ["email", "push"],
        "priority": "medium",
        "template": "rebalance_complete"
    },
    "performance_report": {
        "category": "portfolio",
        "description": "Performance report ready",
        "default_channels": ["email"],
        "priority": "low",
        "template": "performance_report"
    },
    
    # System Notifications
    "system_alert": {
        "category": "system",
        "description": "System health alert",
        "default_channels": ["email", "slack", "pagerduty"],
        "priority": "critical",
        "template": "system_alert"
    },
    "api_error": {
        "category": "system",
        "description": "API error notification",
        "default_channels": ["slack"],
        "priority": "high",
        "template": "api_error"
    },
    "scheduled_maintenance": {
        "category": "system",
        "description": "Scheduled maintenance notice",
        "default_channels": ["email", "in_app"],
        "priority": "medium",
        "template": "scheduled_maintenance"
    },
    "service_degraded": {
        "category": "system",
        "description": "Service degradation alert",
        "default_channels": ["email", "slack"],
        "priority": "high",
        "template": "service_degraded"
    },
    
    # Account Notifications
    "login_alert": {
        "category": "account",
        "description": "New login detected",
        "default_channels": ["email", "push"],
        "priority": "high",
        "template": "login_alert"
    },
    "password_changed": {
        "category": "account",
        "description": "Password change confirmation",
        "default_channels": ["email"],
        "priority": "high",
        "template": "password_changed"
    },
    "api_key_created": {
        "category": "account",
        "description": "API key creation notice",
        "default_channels": ["email"],
        "priority": "medium",
        "template": "api_key_created"
    },
    "two_factor_enabled": {
        "category": "account",
        "description": "2FA enabled confirmation",
        "default_channels": ["email"],
        "priority": "high",
        "template": "two_factor_enabled"
    },
    
    # Workflow Notifications
    "workflow_started": {
        "category": "workflow",
        "description": "Workflow execution started",
        "default_channels": ["in_app"],
        "priority": "low",
        "template": "workflow_started"
    },
    "workflow_completed": {
        "category": "workflow",
        "description": "Workflow completed successfully",
        "default_channels": ["in_app", "slack"],
        "priority": "medium",
        "template": "workflow_completed"
    },
    "workflow_failed": {
        "category": "workflow",
        "description": "Workflow execution failed",
        "default_channels": ["email", "slack", "push"],
        "priority": "high",
        "template": "workflow_failed"
    }
}


# =============================================================================
# Notification Priorities
# =============================================================================

NOTIFICATION_PRIORITIES: Dict[str, Dict[str, Any]] = {
    "critical": {
        "value": 1,
        "description": "Critical - Immediate attention required",
        "bypass_quiet_hours": True,
        "retry_aggressive": True,
        "ttl_seconds": 3600,
        "channels_required": 2
    },
    "high": {
        "value": 2,
        "description": "High - Important notifications",
        "bypass_quiet_hours": True,
        "retry_aggressive": False,
        "ttl_seconds": 7200,
        "channels_required": 1
    },
    "medium": {
        "value": 3,
        "description": "Medium - Standard notifications",
        "bypass_quiet_hours": False,
        "retry_aggressive": False,
        "ttl_seconds": 86400,
        "channels_required": 1
    },
    "low": {
        "value": 4,
        "description": "Low - Non-urgent notifications",
        "bypass_quiet_hours": False,
        "retry_aggressive": False,
        "ttl_seconds": 172800,
        "channels_required": 1
    }
}


# =============================================================================
# Notification Categories
# =============================================================================

NOTIFICATION_CATEGORIES: Dict[str, Dict[str, Any]] = {
    "trading": {
        "name": "Trading",
        "description": "Trade and order notifications",
        "icon": "📈",
        "default_enabled": True
    },
    "risk": {
        "name": "Risk Management",
        "description": "Risk alerts and warnings",
        "icon": "⚠️",
        "default_enabled": True
    },
    "market": {
        "name": "Market Data",
        "description": "Market and price notifications",
        "icon": "📊",
        "default_enabled": True
    },
    "portfolio": {
        "name": "Portfolio",
        "description": "Portfolio updates and reports",
        "icon": "💼",
        "default_enabled": True
    },
    "system": {
        "name": "System",
        "description": "System and infrastructure alerts",
        "icon": "🖥️",
        "default_enabled": True
    },
    "account": {
        "name": "Account",
        "description": "Account security notifications",
        "icon": "🔐",
        "default_enabled": True
    },
    "workflow": {
        "name": "Workflow",
        "description": "Workflow execution notifications",
        "icon": "⚙️",
        "default_enabled": True
    }
}


# =============================================================================
# Delivery Statuses
# =============================================================================

DELIVERY_STATUSES: Dict[str, Dict[str, Any]] = {
    "pending": {
        "description": "Notification queued for delivery",
        "terminal": False
    },
    "processing": {
        "description": "Notification being processed",
        "terminal": False
    },
    "sent": {
        "description": "Notification sent to provider",
        "terminal": False
    },
    "delivered": {
        "description": "Notification delivered successfully",
        "terminal": True
    },
    "failed": {
        "description": "Notification delivery failed",
        "terminal": True
    },
    "bounced": {
        "description": "Notification bounced (email)",
        "terminal": True
    },
    "rejected": {
        "description": "Notification rejected by provider",
        "terminal": True
    },
    "expired": {
        "description": "Notification TTL expired",
        "terminal": True
    },
    "cancelled": {
        "description": "Notification cancelled",
        "terminal": True
    },
    "suppressed": {
        "description": "Notification suppressed (user preference)",
        "terminal": True
    }
}


# =============================================================================
# Template Variables
# =============================================================================

TEMPLATE_VARIABLES: Dict[str, Dict[str, Any]] = {
    # Common variables
    "user_name": {"type": "string", "description": "User's display name"},
    "user_email": {"type": "string", "description": "User's email address"},
    "timestamp": {"type": "datetime", "description": "Notification timestamp"},
    "notification_id": {"type": "string", "description": "Unique notification ID"},
    
    # Trading variables
    "symbol": {"type": "string", "description": "Trading symbol (e.g., SOL/USD)"},
    "side": {"type": "string", "description": "Trade side (buy/sell)"},
    "quantity": {"type": "number", "description": "Trade quantity"},
    "price": {"type": "number", "description": "Trade price"},
    "total_value": {"type": "number", "description": "Total trade value"},
    "order_id": {"type": "string", "description": "Order ID"},
    "execution_id": {"type": "string", "description": "Execution ID"},
    
    # Risk variables
    "risk_level": {"type": "string", "description": "Risk level (low/medium/high/critical)"},
    "threshold": {"type": "number", "description": "Risk threshold value"},
    "current_value": {"type": "number", "description": "Current metric value"},
    "drawdown_pct": {"type": "number", "description": "Drawdown percentage"},
    
    # Portfolio variables
    "portfolio_value": {"type": "number", "description": "Total portfolio value"},
    "daily_pnl": {"type": "number", "description": "Daily P&L"},
    "daily_return": {"type": "number", "description": "Daily return percentage"},
    
    # System variables
    "service_name": {"type": "string", "description": "Service name"},
    "error_message": {"type": "string", "description": "Error message"},
    "error_code": {"type": "string", "description": "Error code"},
    
    # Links
    "action_url": {"type": "string", "description": "Call-to-action URL"},
    "dashboard_url": {"type": "string", "description": "Dashboard URL"},
    "unsubscribe_url": {"type": "string", "description": "Unsubscribe URL"}
}


# =============================================================================
# Rate Limit Configurations
# =============================================================================

RATE_LIMIT_CONFIGS: Dict[str, Dict[str, Any]] = {
    "default": {
        "per_minute": 60,
        "per_hour": 500,
        "per_day": 5000
    },
    "email": {
        "per_minute": 30,
        "per_hour": 200,
        "per_day": 2000
    },
    "sms": {
        "per_minute": 10,
        "per_hour": 50,
        "per_day": 200
    },
    "push": {
        "per_minute": 100,
        "per_hour": 1000,
        "per_day": 10000
    },
    "slack": {
        "per_minute": 20,
        "per_hour": 200,
        "per_day": 2000
    },
    "critical": {
        "per_minute": 1000,
        "per_hour": 10000,
        "per_day": 100000
    }
}


# =============================================================================
# Quiet Hours Presets
# =============================================================================

QUIET_HOURS_PRESETS: Dict[str, Dict[str, Any]] = {
    "off": {
        "enabled": False,
        "start": None,
        "end": None
    },
    "night": {
        "enabled": True,
        "start": "22:00",
        "end": "08:00"
    },
    "evening": {
        "enabled": True,
        "start": "20:00",
        "end": "09:00"
    },
    "work_hours_only": {
        "enabled": True,
        "start": "18:00",
        "end": "09:00"
    },
    "weekends": {
        "enabled": True,
        "days": [5, 6],  # Saturday, Sunday
        "all_day": True
    }
}
