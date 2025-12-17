"""
IQ-167 V5.0 ULTRA - ML Training Service Configuration
Environment-based configuration with Pydantic settings.
"""

from typing import List, Optional, Dict, Any
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """ML Training Service configuration."""
    
    # ============================================================
    # Service Configuration
    # ============================================================
    SERVICE_NAME: str = "ml-training-service"
    SERVICE_PORT: int = 8014
    METRICS_PORT: int = 9114
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    WORKERS: int = 4
    
    # ============================================================
    # Database Configuration
    # ============================================================
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/iq167_ml"
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 10
    DATABASE_POOL_TIMEOUT: int = 30
    
    # ============================================================
    # Redis Configuration
    # ============================================================
    REDIS_URL: str = "redis://localhost:6379/9"
    REDIS_MAX_CONNECTIONS: int = 50
    
    # ============================================================
    # Kafka Configuration
    # ============================================================
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_TRAINING_TOPIC: str = "ml-training-events"
    KAFKA_EXPERIMENT_TOPIC: str = "ml-experiment-events"
    KAFKA_MODEL_TOPIC: str = "ml-model-events"
    
    # ============================================================
    # Storage Configuration
    # ============================================================
    # Model artifacts storage (S3-compatible)
    STORAGE_TYPE: str = "s3"  # s3, local, gcs, azure
    S3_BUCKET: str = "iq167-ml-artifacts"
    S3_REGION: str = "us-east-1"
    S3_ENDPOINT_URL: Optional[str] = None  # For MinIO or other S3-compatible
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    
    # Local storage fallback
    LOCAL_STORAGE_PATH: str = "/data/ml-artifacts"
    
    # ============================================================
    # MLflow Configuration
    # ============================================================
    MLFLOW_TRACKING_URI: str = "http://localhost:5000"
    MLFLOW_ARTIFACT_ROOT: str = "s3://iq167-ml-artifacts/mlflow"
    MLFLOW_EXPERIMENT_NAME: str = "iq167-trading"
    
    # ============================================================
    # Training Configuration
    # ============================================================
    MAX_CONCURRENT_JOBS: int = 10
    DEFAULT_TRAINING_TIMEOUT: int = 86400  # 24 hours
    MAX_TRAINING_TIMEOUT: int = 604800  # 7 days
    JOB_HEARTBEAT_INTERVAL: int = 60  # seconds
    JOB_CLEANUP_AGE_DAYS: int = 30
    
    # Resource limits per job
    DEFAULT_CPU_LIMIT: float = 4.0
    DEFAULT_MEMORY_LIMIT_GB: float = 16.0
    DEFAULT_GPU_COUNT: int = 0
    MAX_CPU_LIMIT: float = 32.0
    MAX_MEMORY_LIMIT_GB: float = 128.0
    MAX_GPU_COUNT: int = 8
    
    # ============================================================
    # Distributed Training
    # ============================================================
    ENABLE_DISTRIBUTED: bool = True
    RAY_ADDRESS: Optional[str] = None  # Auto-detect if None
    RAY_NUM_CPUS: int = 8
    RAY_NUM_GPUS: int = 0
    DASK_SCHEDULER_ADDRESS: Optional[str] = None
    
    # ============================================================
    # Hyperparameter Optimization
    # ============================================================
    HPO_BACKEND: str = "optuna"  # optuna, ray_tune, hyperopt
    HPO_MAX_TRIALS: int = 100
    HPO_TIMEOUT_HOURS: int = 24
    HPO_PRUNING_ENABLED: bool = True
    
    # ============================================================
    # Model Registry
    # ============================================================
    MODEL_REGISTRY_BACKEND: str = "internal"  # internal, mlflow, wandb
    MODEL_STAGING_ENABLED: bool = True
    AUTO_PROMOTE_THRESHOLD: float = 0.05  # 5% improvement threshold
    MODEL_RETENTION_DAYS: int = 365
    MAX_MODEL_VERSIONS: int = 50
    
    # ============================================================
    # Feature Store
    # ============================================================
    FEATURE_STORE_BACKEND: str = "internal"  # internal, feast, tecton
    FEATURE_CACHE_TTL: int = 3600  # 1 hour
    FEATURE_BATCH_SIZE: int = 10000
    FEATURE_COMPUTATION_TIMEOUT: int = 3600
    
    # Online feature store (Redis)
    ONLINE_STORE_TTL: int = 86400  # 24 hours
    
    # Offline feature store (S3/local)
    OFFLINE_STORE_FORMAT: str = "parquet"  # parquet, delta, iceberg
    
    # ============================================================
    # Experiment Tracking
    # ============================================================
    EXPERIMENT_RETENTION_DAYS: int = 180
    MAX_RUNS_PER_EXPERIMENT: int = 1000
    AUTO_LOG_METRICS: bool = True
    AUTO_LOG_ARTIFACTS: bool = True
    
    # ============================================================
    # Model Serving
    # ============================================================
    SERVING_BACKEND: str = "internal"  # internal, seldon, kserve, triton
    DEFAULT_REPLICAS: int = 1
    MAX_REPLICAS: int = 10
    AUTOSCALE_ENABLED: bool = True
    AUTOSCALE_MIN_REPLICAS: int = 1
    AUTOSCALE_MAX_REPLICAS: int = 5
    AUTOSCALE_TARGET_CPU: int = 70
    
    # ============================================================
    # A/B Testing
    # ============================================================
    AB_TEST_ENABLED: bool = True
    AB_TEST_MIN_SAMPLE_SIZE: int = 1000
    AB_TEST_CONFIDENCE_LEVEL: float = 0.95
    AB_TEST_MAX_DURATION_DAYS: int = 30
    
    # ============================================================
    # Monitoring & Alerting
    # ============================================================
    DRIFT_DETECTION_ENABLED: bool = True
    DRIFT_CHECK_INTERVAL: int = 3600  # 1 hour
    DRIFT_THRESHOLD: float = 0.1
    PERFORMANCE_ALERT_THRESHOLD: float = 0.1  # 10% degradation
    
    # ============================================================
    # GPU Configuration
    # ============================================================
    CUDA_VISIBLE_DEVICES: Optional[str] = None
    GPU_MEMORY_FRACTION: float = 0.9
    MIXED_PRECISION_ENABLED: bool = True
    
    # ============================================================
    # Framework Support
    # ============================================================
    SUPPORTED_FRAMEWORKS: List[str] = [
        "pytorch", "tensorflow", "sklearn", "xgboost",
        "lightgbm", "catboost", "transformers", "prophet"
    ]
    
    # ============================================================
    # Security
    # ============================================================
    ENCRYPTION_KEY: str = "your-encryption-key-change-in-production"
    API_KEY_HEADER: str = "X-API-Key"
    
    # ============================================================
    # External Services
    # ============================================================
    AUTH_SERVICE_URL: str = "http://localhost:8012"
    DATA_SERVICE_URL: str = "http://localhost:8001"
    ANALYTICS_SERVICE_URL: str = "http://localhost:8010"
    
    # ============================================================
    # CORS Configuration
    # ============================================================
    CORS_ORIGINS: List[str] = ["*"]
    
    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
