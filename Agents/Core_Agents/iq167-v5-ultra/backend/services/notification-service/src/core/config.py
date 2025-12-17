"""
Notification Service Configuration
"""
import os
from typing import Optional, List
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Service Info
    service_name: str = "notification-service"
    service_version: str = "5.0.0"
    debug: bool = Field(default=False, env="DEBUG")
    environment: str = Field(default="development", env="ENVIRONMENT")
    
    # Server
    host: str = Field(default="0.0.0.0", env="NOTIFICATION_HOST")
    port: int = Field(default=8008, env="NOTIFICATION_PORT")
    workers: int = Field(default=4, env="NOTIFICATION_WORKERS")
    
    # Database
    database_url: str = Field(
        default="postgresql://postgres:postgres@localhost:5432/notifications",
        env="DATABASE_URL"
    )
    database_pool_size: int = Field(default=10, env="DATABASE_POOL_SIZE")
    database_max_overflow: int = Field(default=20, env="DATABASE_MAX_OVERFLOW")
    
    # Redis
    redis_url: str = Field(default="redis://localhost:6379/3", env="REDIS_URL")
    redis_prefix: str = Field(default="notification:", env="REDIS_PREFIX")
    
    # Kafka
    kafka_bootstrap_servers: str = Field(
        default="localhost:9092",
        env="KAFKA_BOOTSTRAP_SERVERS"
    )
    kafka_consumer_group: str = Field(
        default="notification-service",
        env="KAFKA_CONSUMER_GROUP"
    )
    kafka_topics: str = Field(
        default="notifications,alerts,order-events,agent-signals",
        env="KAFKA_TOPICS"
    )
    
    # Email - SMTP
    smtp_host: str = Field(default="smtp.gmail.com", env="SMTP_HOST")
    smtp_port: int = Field(default=587, env="SMTP_PORT")
    smtp_username: str = Field(default="", env="SMTP_USERNAME")
    smtp_password: str = Field(default="", env="SMTP_PASSWORD")
    smtp_from_email: str = Field(default="noreply@maxamcapital.com", env="SMTP_FROM_EMAIL")
    smtp_from_name: str = Field(default="Maxam Capital", env="SMTP_FROM_NAME")
    smtp_use_tls: bool = Field(default=True, env="SMTP_USE_TLS")
    
    # Email - SendGrid (alternative)
    sendgrid_api_key: Optional[str] = Field(default=None, env="SENDGRID_API_KEY")
    sendgrid_enabled: bool = Field(default=False, env="SENDGRID_ENABLED")
    
    # Push Notifications - Firebase
    firebase_credentials_path: Optional[str] = Field(
        default=None,
        env="FIREBASE_CREDENTIALS_PATH"
    )
    firebase_enabled: bool = Field(default=False, env="FIREBASE_ENABLED")
    
    # Push Notifications - APNs (Apple)
    apns_key_path: Optional[str] = Field(default=None, env="APNS_KEY_PATH")
    apns_key_id: Optional[str] = Field(default=None, env="APNS_KEY_ID")
    apns_team_id: Optional[str] = Field(default=None, env="APNS_TEAM_ID")
    apns_bundle_id: Optional[str] = Field(default=None, env="APNS_BUNDLE_ID")
    apns_enabled: bool = Field(default=False, env="APNS_ENABLED")
    
    # Webhooks
    webhook_timeout: int = Field(default=30, env="WEBHOOK_TIMEOUT")
    webhook_max_retries: int = Field(default=3, env="WEBHOOK_MAX_RETRIES")
    webhook_retry_delay: int = Field(default=60, env="WEBHOOK_RETRY_DELAY")
    
    # SMS - Twilio
    twilio_account_sid: Optional[str] = Field(default=None, env="TWILIO_ACCOUNT_SID")
    twilio_auth_token: Optional[str] = Field(default=None, env="TWILIO_AUTH_TOKEN")
    twilio_from_number: Optional[str] = Field(default=None, env="TWILIO_FROM_NUMBER")
    twilio_enabled: bool = Field(default=False, env="TWILIO_ENABLED")
    
    # Slack Integration
    slack_webhook_url: Optional[str] = Field(default=None, env="SLACK_WEBHOOK_URL")
    slack_bot_token: Optional[str] = Field(default=None, env="SLACK_BOT_TOKEN")
    slack_enabled: bool = Field(default=False, env="SLACK_ENABLED")
    
    # Telegram Integration
    telegram_bot_token: Optional[str] = Field(default=None, env="TELEGRAM_BOT_TOKEN")
    telegram_enabled: bool = Field(default=False, env="TELEGRAM_ENABLED")
    
    # Discord Integration
    discord_webhook_url: Optional[str] = Field(default=None, env="DISCORD_WEBHOOK_URL")
    discord_enabled: bool = Field(default=False, env="DISCORD_ENABLED")
    
    # Rate Limiting
    rate_limit_email_per_hour: int = Field(default=100, env="RATE_LIMIT_EMAIL_PER_HOUR")
    rate_limit_push_per_hour: int = Field(default=500, env="RATE_LIMIT_PUSH_PER_HOUR")
    rate_limit_sms_per_hour: int = Field(default=50, env="RATE_LIMIT_SMS_PER_HOUR")
    
    # Notification Settings
    batch_size: int = Field(default=100, env="NOTIFICATION_BATCH_SIZE")
    batch_interval: int = Field(default=5, env="NOTIFICATION_BATCH_INTERVAL")
    retention_days: int = Field(default=90, env="NOTIFICATION_RETENTION_DAYS")
    
    # Alert Thresholds
    alert_cooldown_seconds: int = Field(default=300, env="ALERT_COOLDOWN_SECONDS")
    critical_alert_channels: str = Field(
        default="email,push,sms",
        env="CRITICAL_ALERT_CHANNELS"
    )
    
    # Metrics
    metrics_enabled: bool = Field(default=True, env="METRICS_ENABLED")
    metrics_port: int = Field(default=9108, env="METRICS_PORT")
    
    @property
    def kafka_topics_list(self) -> List[str]:
        return [t.strip() for t in self.kafka_topics.split(",")]
    
    @property
    def critical_channels_list(self) -> List[str]:
        return [c.strip() for c in self.critical_alert_channels.split(",")]
    
    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()
