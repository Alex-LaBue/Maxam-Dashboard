"""
=============================================================================
IQ-167 V5.0 ULTRA - User Service Configuration
=============================================================================
© 2024-2025 Maxam Capital Management LLC
=============================================================================
"""

from functools import lru_cache
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ==========================================================================
    # Service Configuration
    # ==========================================================================
    SERVICE_NAME: str = "user-service"
    SERVICE_VERSION: str = "5.0.0"
    ENVIRONMENT: str = Field(default="development", description="Runtime environment")
    DEBUG: bool = Field(default=False, description="Enable debug mode")
    LOG_LEVEL: str = Field(default="INFO", description="Logging level")

    # ==========================================================================
    # Server Configuration
    # ==========================================================================
    HOST: str = Field(default="0.0.0.0", description="Server host")
    PORT: int = Field(default=8002, description="Server port")
    WORKERS: int = Field(default=4, description="Number of workers")
    RELOAD: bool = Field(default=False, description="Auto-reload on code changes")

    # ==========================================================================
    # Database Configuration (PostgreSQL)
    # ==========================================================================
    POSTGRES_HOST: str = Field(default="localhost", description="PostgreSQL host")
    POSTGRES_PORT: int = Field(default=5432, description="PostgreSQL port")
    POSTGRES_DB: str = Field(default="iq167", description="Database name")
    POSTGRES_USER: str = Field(default="iq167", description="Database user")
    POSTGRES_PASSWORD: str = Field(default="iq167_secure_password", description="Database password")
    POSTGRES_POOL_SIZE: int = Field(default=20, description="Connection pool size")
    POSTGRES_MAX_OVERFLOW: int = Field(default=10, description="Max overflow connections")
    POSTGRES_POOL_TIMEOUT: int = Field(default=30, description="Pool timeout in seconds")

    @property
    def DATABASE_URL(self) -> str:
        """Construct async PostgreSQL URL."""
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def SYNC_DATABASE_URL(self) -> str:
        """Construct sync PostgreSQL URL for migrations."""
        return (
            f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    # ==========================================================================
    # Redis Configuration
    # ==========================================================================
    REDIS_HOST: str = Field(default="localhost", description="Redis host")
    REDIS_PORT: int = Field(default=6379, description="Redis port")
    REDIS_PASSWORD: str = Field(default="", description="Redis password")
    REDIS_DB: int = Field(default=1, description="Redis database number")
    REDIS_CACHE_TTL: int = Field(default=300, description="Default cache TTL in seconds")

    @property
    def REDIS_URL(self) -> str:
        """Construct Redis URL."""
        if self.REDIS_PASSWORD:
            return f"redis://:{self.REDIS_PASSWORD}@{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

    # ==========================================================================
    # Auth Service Configuration
    # ==========================================================================
    AUTH_SERVICE_URL: str = Field(
        default="http://auth-service:8001",
        description="Auth service base URL"
    )
    AUTH_SERVICE_TIMEOUT: int = Field(default=10, description="Auth service timeout")

    # ==========================================================================
    # JWT Configuration
    # ==========================================================================
    JWT_SECRET: str = Field(
        default="your-super-secret-jwt-key-change-me",
        description="JWT secret key"
    )
    JWT_ALGORITHM: str = Field(default="HS256", description="JWT algorithm")
    JWT_ISSUER: str = Field(default="iq167-v5-ultra", description="JWT issuer")
    JWT_AUDIENCE: str = Field(default="iq167-api", description="JWT audience")

    # ==========================================================================
    # CORS Configuration
    # ==========================================================================
    CORS_ORIGINS: list[str] = Field(
        default=["http://localhost:5173", "http://localhost:3000"],
        description="Allowed CORS origins"
    )
    CORS_ALLOW_CREDENTIALS: bool = Field(default=True, description="Allow credentials")

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: Any) -> list[str]:
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v

    # ==========================================================================
    # Rate Limiting
    # ==========================================================================
    RATE_LIMIT_ENABLED: bool = Field(default=True, description="Enable rate limiting")
    RATE_LIMIT_PER_MINUTE: int = Field(default=100, description="Requests per minute")
    RATE_LIMIT_PER_HOUR: int = Field(default=1000, description="Requests per hour")

    # ==========================================================================
    # Pagination
    # ==========================================================================
    DEFAULT_PAGE_SIZE: int = Field(default=20, description="Default page size")
    MAX_PAGE_SIZE: int = Field(default=100, description="Maximum page size")

    # ==========================================================================
    # File Upload
    # ==========================================================================
    MAX_UPLOAD_SIZE: int = Field(default=5 * 1024 * 1024, description="Max upload size (5MB)")
    ALLOWED_UPLOAD_EXTENSIONS: list[str] = Field(
        default=["jpg", "jpeg", "png", "gif"],
        description="Allowed file extensions"
    )

    # ==========================================================================
    # Monitoring
    # ==========================================================================
    METRICS_ENABLED: bool = Field(default=True, description="Enable Prometheus metrics")
    TRACING_ENABLED: bool = Field(default=True, description="Enable OpenTelemetry tracing")
    JAEGER_HOST: str = Field(default="jaeger", description="Jaeger host")
    JAEGER_PORT: int = Field(default=6831, description="Jaeger port")


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Convenience alias
settings = get_settings()
