"""
IQ-167 V5.0 ULTRA - Authentication & Authorization Service Configuration
"""

from typing import List, Optional
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings with environment variable support."""
    
    # Service Configuration
    SERVICE_NAME: str = "auth-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8012
    METRICS_PORT: int = 9112
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    WORKERS: int = 4
    
    # Database Configuration
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/iq167_auth"
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    
    # Redis Configuration
    REDIS_URL: str = "redis://localhost:6379/7"
    REDIS_MAX_CONNECTIONS: int = 20
    REDIS_SOCKET_TIMEOUT: int = 5
    
    # JWT Configuration
    JWT_SECRET_KEY: str = Field(default="CHANGE_ME_IN_PRODUCTION_jwt_secret_key_32_bytes!")
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    JWT_ISSUER: str = "iq167-auth-service"
    JWT_AUDIENCE: str = "iq167-platform"
    
    # RSA Keys for asymmetric signing (optional, for OAuth2)
    JWT_PRIVATE_KEY_PATH: Optional[str] = None
    JWT_PUBLIC_KEY_PATH: Optional[str] = None
    JWT_RSA_ALGORITHM: str = "RS256"
    
    # Password Configuration
    PASSWORD_MIN_LENGTH: int = 12
    PASSWORD_REQUIRE_UPPERCASE: bool = True
    PASSWORD_REQUIRE_LOWERCASE: bool = True
    PASSWORD_REQUIRE_NUMBERS: bool = True
    PASSWORD_REQUIRE_SPECIAL: bool = True
    PASSWORD_BCRYPT_ROUNDS: int = 12
    PASSWORD_HISTORY_COUNT: int = 5
    PASSWORD_EXPIRY_DAYS: int = 90
    
    # MFA Configuration
    MFA_ISSUER_NAME: str = "IQ-167 Trading Platform"
    MFA_TOTP_DIGITS: int = 6
    MFA_TOTP_INTERVAL: int = 30
    MFA_BACKUP_CODES_COUNT: int = 10
    MFA_RECOVERY_CODE_LENGTH: int = 16
    
    # Session Configuration
    SESSION_TIMEOUT_SECONDS: int = 3600
    SESSION_ABSOLUTE_TIMEOUT_HOURS: int = 24
    SESSION_MAX_CONCURRENT: int = 5
    SESSION_COOKIE_NAME: str = "iq167_session"
    SESSION_COOKIE_SECURE: bool = True
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    
    # Token Configuration
    TOKEN_CLEANUP_INTERVAL: int = 300  # 5 minutes
    TOKEN_BLACKLIST_TTL: int = 604800  # 7 days
    REFRESH_TOKEN_ROTATION: bool = True
    REFRESH_TOKEN_REUSE_INTERVAL: int = 60  # seconds
    
    # Rate Limiting
    RATE_LIMIT_LOGIN_ATTEMPTS: int = 5
    RATE_LIMIT_LOGIN_WINDOW: int = 300  # 5 minutes
    RATE_LIMIT_MFA_ATTEMPTS: int = 5
    RATE_LIMIT_MFA_WINDOW: int = 300
    RATE_LIMIT_PASSWORD_RESET: int = 3
    RATE_LIMIT_PASSWORD_RESET_WINDOW: int = 3600  # 1 hour
    RATE_LIMIT_API: int = 100
    RATE_LIMIT_API_WINDOW: int = 60
    
    # Account Security
    ACCOUNT_LOCKOUT_THRESHOLD: int = 5
    ACCOUNT_LOCKOUT_DURATION: int = 900  # 15 minutes
    ACCOUNT_LOCKOUT_RESET_AFTER: int = 1800  # 30 minutes
    REQUIRE_EMAIL_VERIFICATION: bool = True
    EMAIL_VERIFICATION_EXPIRY: int = 86400  # 24 hours
    PASSWORD_RESET_EXPIRY: int = 3600  # 1 hour
    
    # OAuth2/OIDC Configuration
    OAUTH_ENABLED: bool = True
    OAUTH_AUTHORIZATION_CODE_EXPIRY: int = 600  # 10 minutes
    OAUTH_PKCE_REQUIRED: bool = True
    OAUTH_SUPPORTED_GRANT_TYPES: List[str] = [
        "authorization_code",
        "refresh_token",
        "client_credentials"
    ]
    OAUTH_SUPPORTED_RESPONSE_TYPES: List[str] = ["code", "token"]
    OAUTH_SUPPORTED_SCOPES: List[str] = [
        "openid", "profile", "email",
        "trading:read", "trading:write",
        "portfolio:read", "portfolio:write",
        "admin:read", "admin:write"
    ]
    
    # API Key Configuration
    API_KEY_PREFIX: str = "iq167_"
    API_KEY_LENGTH: int = 64
    API_KEY_MAX_PER_USER: int = 10
    API_KEY_DEFAULT_EXPIRY_DAYS: int = 365
    
    # CORS Configuration
    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:8080"]
    
    # External Services
    ADMIN_SERVICE_URL: str = "http://admin-service:8011"
    NOTIFICATION_SERVICE_URL: str = "http://notification-service:8006"
    
    # Kafka Configuration
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_SECURITY_EVENTS_TOPIC: str = "auth-security-events"
    KAFKA_USER_EVENTS_TOPIC: str = "user-events"
    KAFKA_AUDIT_TOPIC: str = "audit-events"
    
    # Security Headers
    SECURITY_HEADERS_ENABLED: bool = True
    CSP_POLICY: str = "default-src 'self'"
    
    # Audit Configuration
    AUDIT_ENABLED: bool = True
    AUDIT_RETENTION_DAYS: int = 2555  # 7 years
    
    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "ignore"


settings = Settings()
