"""
IQ-167 V5.0 ULTRA - Feature Store Service
Configuration settings.
"""

import os
from typing import List, Optional
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Feature Store Service configuration."""
    
    # Service settings
    SERVICE_NAME: str = "feature-store-service"
    SERVICE_PORT: int = 8018
    METRICS_PORT: int = 9118
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    WORKERS: int = 4
    
    # Database settings
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/iq167_features"
    )
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 10
    DATABASE_POOL_TIMEOUT: int = 30
    
    # Redis settings (Online Store)
    REDIS_URL: str = "redis://localhost:6379/10"
    REDIS_MAX_CONNECTIONS: int = 50
    REDIS_SOCKET_TIMEOUT: float = 5.0
    REDIS_SOCKET_CONNECT_TIMEOUT: float = 5.0
    
    # Online store settings
    ONLINE_STORE_TTL_SECONDS: int = 86400  # 24 hours default
    ONLINE_STORE_MAX_BATCH_SIZE: int = 1000
    ONLINE_STORE_COMPRESSION: bool = True
    
    # Offline store settings (S3)
    OFFLINE_STORE_TYPE: str = "s3"  # s3, gcs, local
    OFFLINE_STORE_PATH: str = "s3://iq167-features/"
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    AWS_REGION: str = "us-east-1"
    
    # Feature settings
    MAX_FEATURES_PER_SET: int = 500
    MAX_FEATURE_VALUE_SIZE_BYTES: int = 65536  # 64KB
    FEATURE_NAME_MAX_LENGTH: int = 256
    FEATURE_DESCRIPTION_MAX_LENGTH: int = 2048
    
    # Materialization settings
    MATERIALIZATION_BATCH_SIZE: int = 10000
    MATERIALIZATION_PARALLELISM: int = 4
    MATERIALIZATION_RETRY_COUNT: int = 3
    MATERIALIZATION_RETRY_DELAY_SECONDS: int = 60
    
    # Transformation settings
    TRANSFORMATION_TIMEOUT_SECONDS: int = 300
    TRANSFORMATION_MEMORY_LIMIT_MB: int = 4096
    
    # Cache settings
    CACHE_TTL_SECONDS: int = 300
    CACHE_MAX_SIZE: int = 10000
    
    # CORS settings
    CORS_ORIGINS: List[str] = ["*"]
    
    # Kafka settings
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_CONSUMER_GROUP: str = "feature-store-service"
    KAFKA_FEATURE_UPDATES_TOPIC: str = "feature-updates"
    KAFKA_MATERIALIZATION_TOPIC: str = "feature-materialization"
    
    # Authentication
    AUTH_ENABLED: bool = False
    AUTH_SERVICE_URL: str = "http://localhost:8014"
    JWT_SECRET_KEY: str = "your-secret-key-change-in-production"
    
    # Monitoring
    PROMETHEUS_ENABLED: bool = True
    TRACING_ENABLED: bool = True
    JAEGER_AGENT_HOST: str = "localhost"
    JAEGER_AGENT_PORT: int = 6831
    
    # Data sources
    DATA_SOURCES: dict = {
        "market_data": "http://localhost:8002",
        "sentiment": "http://localhost:8003",
        "fundamental": "http://localhost:8005",
        "technical": "http://localhost:8004",
        "liquidity": "http://localhost:8006",
        "risk": "http://localhost:8008"
    }
    
    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()


# Feature types
FEATURE_TYPES = {
    "INT64": "int64",
    "FLOAT32": "float32",
    "FLOAT64": "float64",
    "STRING": "string",
    "BYTES": "bytes",
    "BOOL": "bool",
    "TIMESTAMP": "timestamp",
    "ARRAY_INT64": "array[int64]",
    "ARRAY_FLOAT64": "array[float64]",
    "ARRAY_STRING": "array[string]",
    "EMBEDDING": "embedding",
    "JSON": "json"
}

# Value types for validation
VALUE_TYPES = {
    "int64": int,
    "float32": float,
    "float64": float,
    "string": str,
    "bytes": bytes,
    "bool": bool,
    "timestamp": str,
    "array[int64]": list,
    "array[float64]": list,
    "array[string]": list,
    "embedding": list,
    "json": dict
}

# Agent feature prefixes
AGENT_FEATURE_PREFIXES = {
    "sentiment": "sent_",
    "technical": "tech_",
    "fundamental": "fund_",
    "liquidity": "liq_",
    "portfolio": "port_",
    "risk": "risk_",
    "master": "mstr_"
}
