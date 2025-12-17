"""
IQ-167 V5.0 ULTRA - Admin Service Configuration
Pydantic settings for all service parameters.
"""

from typing import List, Optional
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Admin service configuration settings."""
    
    # Service identification
    SERVICE_NAME: str = "admin-service"
    SERVICE_VERSION: str = "5.0.0"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8011
    METRICS_PORT: int = 9111
    
    # Environment
    ENVIRONMENT: str = "development"
    DEBUG_MODE: bool = False
    LOG_LEVEL: str = "INFO"
    WORKERS: int = 4
    
    # Documentation
    ENABLE_DOCS: bool = True
    
    # CORS
    CORS_ORIGINS: List[str] = ["*"]
    
    # Database - Primary PostgreSQL
    DATABASE_URL: str = "postgresql+asyncpg://iq167:iq167pass@localhost:5432/iq167_admin"
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    DB_ECHO: bool = False
    
    # Redis
    REDIS_URL: str = "redis://localhost:6379/6"
    REDIS_MAX_CONNECTIONS: int = 20
    REDIS_DECODE_RESPONSES: bool = True
    
    # Encryption
    ENCRYPTION_KEY: str = "your-32-byte-encryption-key-here!"  # Must be 32 bytes for AES-256
    ENCRYPTION_ALGORITHM: str = "AES-256-GCM"
    
    # JWT/Authentication
    JWT_SECRET_KEY: str = "your-super-secret-jwt-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    
    # Password hashing
    PASSWORD_HASH_ALGORITHM: str = "bcrypt"
    PASSWORD_MIN_LENGTH: int = 12
    PASSWORD_REQUIRE_UPPERCASE: bool = True
    PASSWORD_REQUIRE_LOWERCASE: bool = True
    PASSWORD_REQUIRE_NUMBERS: bool = True
    PASSWORD_REQUIRE_SPECIAL: bool = True
    
    # API Keys
    API_KEY_LENGTH: int = 64
    API_KEY_PREFIX: str = "iq167_"
    API_KEY_MAX_PER_USER: int = 10
    
    # Rate limiting
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_REQUESTS: int = 100
    RATE_LIMIT_PERIOD: int = 60  # seconds
    
    # Audit logging
    AUDIT_LOG_ENABLED: bool = True
    AUDIT_LOG_RETENTION_DAYS: int = 2555  # 7 years for compliance
    AUDIT_LOG_BATCH_SIZE: int = 100
    AUDIT_LOG_FLUSH_INTERVAL: int = 5  # seconds
    
    # Configuration management
    CONFIG_CACHE_TTL: int = 300  # seconds
    CONFIG_VERSION_HISTORY: int = 100  # versions to keep
    CONFIG_VALIDATION_STRICT: bool = True
    
    # Feature flags
    FEATURE_FLAG_CACHE_TTL: int = 60  # seconds
    FEATURE_FLAG_DEFAULT: bool = False
    
    # User management
    USER_SESSION_TIMEOUT: int = 3600  # seconds
    USER_MAX_FAILED_LOGINS: int = 5
    USER_LOCKOUT_DURATION: int = 900  # seconds (15 minutes)
    USER_PASSWORD_EXPIRY_DAYS: int = 90
    
    # Exchange credentials
    EXCHANGE_CREDENTIAL_ROTATION_DAYS: int = 90
    EXCHANGE_MAX_CREDENTIALS_PER_EXCHANGE: int = 5
    
    # Maintenance
    MAINTENANCE_MODE_ENABLED: bool = False
    MAINTENANCE_ALLOWED_IPS: List[str] = []
    
    # External services
    NOTIFICATION_SERVICE_URL: str = "http://notification-service:8006"
    AUTH_SERVICE_URL: str = "http://auth-service:8012"
    
    # Kafka
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_CONFIG_TOPIC: str = "config-changes"
    KAFKA_AUDIT_TOPIC: str = "audit-events"
    KAFKA_USER_TOPIC: str = "user-events"
    
    # Backup
    BACKUP_ENABLED: bool = True
    BACKUP_ENCRYPTION: bool = True
    BACKUP_RETENTION_DAYS: int = 30
    BACKUP_S3_BUCKET: Optional[str] = None
    
    # Health check
    HEALTH_CHECK_INTERVAL: int = 30
    HEALTH_CHECK_TIMEOUT: int = 5
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
