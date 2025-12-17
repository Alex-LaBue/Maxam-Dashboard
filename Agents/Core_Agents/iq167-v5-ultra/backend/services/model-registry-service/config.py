"""
IQ-167 V5.0 ULTRA - Model Registry Service
Configuration settings.
"""

import os
from typing import List, Dict, Any, Optional
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Model Registry Service configuration."""
    
    # ================================================================
    # Service Configuration
    # ================================================================
    SERVICE_NAME: str = "model-registry-service"
    SERVICE_VERSION: str = "5.0.0"
    SERVICE_PORT: int = 8019
    METRICS_PORT: int = 9119
    DEBUG: bool = False
    WORKERS: int = 4
    LOG_LEVEL: str = "INFO"
    
    # ================================================================
    # Database Configuration
    # ================================================================
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/iq167_models"
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    DB_ECHO: bool = False
    
    # ================================================================
    # Redis Configuration
    # ================================================================
    REDIS_URL: str = "redis://localhost:6379/11"
    REDIS_MAX_CONNECTIONS: int = 50
    REDIS_SOCKET_TIMEOUT: float = 5.0
    REDIS_RETRY_ON_TIMEOUT: bool = True
    
    # ================================================================
    # Artifact Storage (S3-compatible)
    # ================================================================
    ARTIFACT_STORE_TYPE: str = "s3"
    ARTIFACT_BUCKET: str = "iq167-models"
    AWS_REGION: str = "us-east-1"
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    AWS_ENDPOINT_URL: Optional[str] = None
    
    # Artifact settings
    MAX_ARTIFACT_SIZE_MB: int = 5000  # 5GB max
    ARTIFACT_COMPRESSION: bool = True
    ARTIFACT_ENCRYPTION: bool = True
    
    # ================================================================
    # Model Configuration
    # ================================================================
    MAX_MODEL_VERSIONS: int = 100
    MODEL_NAME_MAX_LENGTH: int = 256
    MODEL_DESCRIPTION_MAX_LENGTH: int = 4096
    
    # Supported model frameworks
    SUPPORTED_FRAMEWORKS: List[str] = [
        "pytorch",
        "tensorflow",
        "sklearn",
        "xgboost",
        "lightgbm",
        "catboost",
        "onnx",
        "transformers",
        "custom"
    ]
    
    # Supported model types
    MODEL_TYPES: List[str] = [
        "classifier",
        "regressor",
        "ranker",
        "recommender",
        "embedding",
        "transformer",
        "ensemble",
        "reinforcement",
        "time_series",
        "anomaly_detector",
        "custom"
    ]
    
    # ================================================================
    # Agent Model Types
    # ================================================================
    AGENT_MODEL_PREFIXES: Dict[str, str] = {
        "sentiment": "sent_",
        "fundamental": "fund_",
        "technical": "tech_",
        "liquidity": "liq_",
        "portfolio": "port_",
        "risk": "risk_",
        "master": "mstr_"
    }
    
    # ================================================================
    # Deployment Configuration
    # ================================================================
    DEPLOYMENT_TYPES: List[str] = [
        "realtime",
        "batch",
        "streaming",
        "edge"
    ]
    
    DEPLOYMENT_STAGES: List[str] = [
        "development",
        "staging",
        "canary",
        "production",
        "archived"
    ]
    
    # Serving configuration
    DEFAULT_REPLICAS: int = 2
    MAX_REPLICAS: int = 20
    MIN_REPLICAS: int = 1
    DEFAULT_CPU_REQUEST: str = "500m"
    DEFAULT_MEMORY_REQUEST: str = "1Gi"
    DEFAULT_CPU_LIMIT: str = "2"
    DEFAULT_MEMORY_LIMIT: str = "4Gi"
    
    # ================================================================
    # A/B Testing Configuration
    # ================================================================
    AB_TEST_MIN_TRAFFIC_PERCENT: float = 1.0
    AB_TEST_MAX_TRAFFIC_PERCENT: float = 50.0
    AB_TEST_DEFAULT_DURATION_HOURS: int = 168  # 1 week
    AB_TEST_MIN_SAMPLE_SIZE: int = 1000
    
    # ================================================================
    # Model Serving
    # ================================================================
    INFERENCE_TIMEOUT_SECONDS: float = 30.0
    BATCH_INFERENCE_MAX_SIZE: int = 1000
    WARM_UP_REQUESTS: int = 10
    
    # Cache settings
    PREDICTION_CACHE_TTL_SECONDS: int = 60
    MODEL_CACHE_TTL_SECONDS: int = 3600
    
    # ================================================================
    # Monitoring Configuration
    # ================================================================
    METRICS_ENABLED: bool = True
    METRICS_COLLECTION_INTERVAL: int = 60
    PERFORMANCE_LOG_ENABLED: bool = True
    
    # Drift detection
    DRIFT_DETECTION_ENABLED: bool = True
    DRIFT_CHECK_INTERVAL_MINUTES: int = 60
    DRIFT_THRESHOLD: float = 0.1
    
    # ================================================================
    # Validation Configuration
    # ================================================================
    VALIDATION_ENABLED: bool = True
    VALIDATION_SAMPLE_SIZE: int = 100
    VALIDATION_TIMEOUT_SECONDS: int = 300
    
    # ================================================================
    # Security Configuration
    # ================================================================
    API_KEY_HEADER: str = "X-API-Key"
    JWT_SECRET_KEY: str = "your-secret-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    
    # ================================================================
    # External Services
    # ================================================================
    FEATURE_STORE_URL: str = "http://localhost:8018"
    ML_TRAINING_SERVICE_URL: str = "http://localhost:8017"
    
    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()


# ================================================================
# Model Stage Transitions
# ================================================================
VALID_STAGE_TRANSITIONS = {
    "development": ["staging", "archived"],
    "staging": ["canary", "production", "development", "archived"],
    "canary": ["production", "staging", "archived"],
    "production": ["archived", "canary"],
    "archived": ["development"]
}


# ================================================================
# Model Metrics
# ================================================================
CLASSIFICATION_METRICS = [
    "accuracy",
    "precision",
    "recall",
    "f1_score",
    "auc_roc",
    "auc_pr",
    "log_loss"
]

REGRESSION_METRICS = [
    "mse",
    "rmse",
    "mae",
    "mape",
    "r2_score",
    "explained_variance"
]

RANKING_METRICS = [
    "ndcg",
    "mrr",
    "map",
    "precision_at_k",
    "recall_at_k"
]

TRADING_METRICS = [
    "sharpe_ratio",
    "sortino_ratio",
    "max_drawdown",
    "win_rate",
    "profit_factor",
    "calmar_ratio",
    "alpha",
    "beta",
    "information_ratio"
]
