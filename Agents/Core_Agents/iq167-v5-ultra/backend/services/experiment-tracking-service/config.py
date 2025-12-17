"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Configuration and Settings.
"""

import os
from typing import Dict, List, Any, Optional
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Application settings."""
    
    # Service Configuration
    SERVICE_NAME: str = "experiment-tracking-service"
    SERVICE_VERSION: str = "5.0.0"
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"
    
    # Server Configuration
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("SERVICE_PORT", "8020"))
    METRICS_PORT: int = int(os.getenv("METRICS_PORT", "9120"))
    WORKERS: int = int(os.getenv("WORKERS", "4"))
    
    # Database Configuration
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://postgres:postgres@localhost:5432/iq167_experiments"
    )
    DATABASE_POOL_SIZE: int = int(os.getenv("DATABASE_POOL_SIZE", "20"))
    DATABASE_MAX_OVERFLOW: int = int(os.getenv("DATABASE_MAX_OVERFLOW", "10"))
    DATABASE_POOL_TIMEOUT: int = int(os.getenv("DATABASE_POOL_TIMEOUT", "30"))
    
    # Redis Configuration
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/12")
    REDIS_MAX_CONNECTIONS: int = int(os.getenv("REDIS_MAX_CONNECTIONS", "50"))
    CACHE_TTL_SECONDS: int = int(os.getenv("CACHE_TTL_SECONDS", "300"))
    
    # Artifact Storage Configuration
    ARTIFACT_STORAGE_TYPE: str = os.getenv("ARTIFACT_STORAGE_TYPE", "local")
    ARTIFACT_STORAGE_PATH: str = os.getenv("ARTIFACT_STORAGE_PATH", "s3://iq167-experiments/")
    ARTIFACT_LOCAL_PATH: str = os.getenv("ARTIFACT_LOCAL_PATH", "/data/experiments")
    MAX_ARTIFACT_SIZE_MB: int = int(os.getenv("MAX_ARTIFACT_SIZE_MB", "5120"))
    
    # AWS/S3 Configuration
    AWS_ACCESS_KEY_ID: Optional[str] = os.getenv("AWS_ACCESS_KEY_ID")
    AWS_SECRET_ACCESS_KEY: Optional[str] = os.getenv("AWS_SECRET_ACCESS_KEY")
    AWS_REGION: str = os.getenv("AWS_REGION", "us-east-1")
    AWS_ENDPOINT_URL: Optional[str] = os.getenv("AWS_ENDPOINT_URL")
    
    # Experiment Configuration
    MAX_EXPERIMENTS_PER_PROJECT: int = int(os.getenv("MAX_EXPERIMENTS_PER_PROJECT", "1000"))
    MAX_RUNS_PER_EXPERIMENT: int = int(os.getenv("MAX_RUNS_PER_EXPERIMENT", "10000"))
    MAX_PARAMS_PER_RUN: int = int(os.getenv("MAX_PARAMS_PER_RUN", "500"))
    MAX_METRICS_PER_RUN: int = int(os.getenv("MAX_METRICS_PER_RUN", "1000"))
    MAX_TAGS_PER_ENTITY: int = int(os.getenv("MAX_TAGS_PER_ENTITY", "100"))
    
    # Run Configuration
    DEFAULT_RUN_TIMEOUT_HOURS: int = int(os.getenv("DEFAULT_RUN_TIMEOUT_HOURS", "24"))
    RUN_CLEANUP_DAYS: int = int(os.getenv("RUN_CLEANUP_DAYS", "90"))
    AUTO_END_STALE_RUNS: bool = os.getenv("AUTO_END_STALE_RUNS", "true").lower() == "true"
    STALE_RUN_HOURS: int = int(os.getenv("STALE_RUN_HOURS", "48"))
    
    # Metrics Configuration
    METRICS_RETENTION_DAYS: int = int(os.getenv("METRICS_RETENTION_DAYS", "365"))
    METRICS_SAMPLE_RATE: float = float(os.getenv("METRICS_SAMPLE_RATE", "1.0"))
    MAX_METRIC_HISTORY_SIZE: int = int(os.getenv("MAX_METRIC_HISTORY_SIZE", "100000"))
    
    # Hyperparameter Tuning
    MAX_TRIALS_PER_STUDY: int = int(os.getenv("MAX_TRIALS_PER_STUDY", "1000"))
    MAX_CONCURRENT_TRIALS: int = int(os.getenv("MAX_CONCURRENT_TRIALS", "10"))
    DEFAULT_OPTIMIZATION_DIRECTION: str = os.getenv("DEFAULT_OPTIMIZATION_DIRECTION", "minimize")
    
    # MLflow Integration
    MLFLOW_TRACKING_URI: Optional[str] = os.getenv("MLFLOW_TRACKING_URI")
    MLFLOW_ARTIFACT_URI: Optional[str] = os.getenv("MLFLOW_ARTIFACT_URI")
    MLFLOW_ENABLED: bool = os.getenv("MLFLOW_ENABLED", "false").lower() == "true"
    
    # Weights & Biases Integration
    WANDB_API_KEY: Optional[str] = os.getenv("WANDB_API_KEY")
    WANDB_PROJECT: Optional[str] = os.getenv("WANDB_PROJECT")
    WANDB_ENTITY: Optional[str] = os.getenv("WANDB_ENTITY")
    WANDB_ENABLED: bool = os.getenv("WANDB_ENABLED", "false").lower() == "true"
    
    # Model Registry Integration
    MODEL_REGISTRY_URL: str = os.getenv("MODEL_REGISTRY_URL", "http://localhost:8019")
    
    # Notification Configuration
    NOTIFICATION_ENABLED: bool = os.getenv("NOTIFICATION_ENABLED", "false").lower() == "true"
    SLACK_WEBHOOK_URL: Optional[str] = os.getenv("SLACK_WEBHOOK_URL")
    EMAIL_SMTP_HOST: Optional[str] = os.getenv("EMAIL_SMTP_HOST")
    
    # API Configuration
    API_PREFIX: str = "/api/v1"
    CORS_ORIGINS: List[str] = ["*"]
    
    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()


# ================================================================
# Experiment Types and Configurations
# ================================================================

EXPERIMENT_TYPES: Dict[str, Dict[str, Any]] = {
    "training": {
        "description": "Model training experiments",
        "default_metrics": ["loss", "accuracy", "f1_score"],
        "tracking_interval_seconds": 10
    },
    "hyperparameter_tuning": {
        "description": "Hyperparameter optimization studies",
        "default_metrics": ["objective_value", "best_value"],
        "tracking_interval_seconds": 60
    },
    "evaluation": {
        "description": "Model evaluation experiments",
        "default_metrics": ["accuracy", "precision", "recall", "f1_score", "auc"],
        "tracking_interval_seconds": 30
    },
    "ablation": {
        "description": "Ablation studies",
        "default_metrics": ["performance_delta", "baseline_diff"],
        "tracking_interval_seconds": 60
    },
    "benchmark": {
        "description": "Performance benchmarking",
        "default_metrics": ["latency_ms", "throughput_qps", "memory_mb"],
        "tracking_interval_seconds": 5
    },
    "inference": {
        "description": "Inference experiments",
        "default_metrics": ["latency_p50", "latency_p95", "latency_p99"],
        "tracking_interval_seconds": 1
    }
}


RUN_STATUSES: List[str] = [
    "scheduled",
    "running",
    "completed",
    "failed",
    "killed",
    "timeout"
]


OPTIMIZATION_DIRECTIONS: List[str] = [
    "minimize",
    "maximize"
]


SEARCH_ALGORITHMS: Dict[str, Dict[str, Any]] = {
    "grid": {
        "description": "Grid search",
        "parallel_safe": True
    },
    "random": {
        "description": "Random search",
        "parallel_safe": True
    },
    "bayesian": {
        "description": "Bayesian optimization (TPE)",
        "parallel_safe": True
    },
    "hyperband": {
        "description": "Hyperband early stopping",
        "parallel_safe": True
    },
    "population_based": {
        "description": "Population based training",
        "parallel_safe": False
    },
    "evolutionary": {
        "description": "Evolutionary algorithms (CMA-ES)",
        "parallel_safe": True
    }
}


PARAMETER_TYPES: Dict[str, Dict[str, Any]] = {
    "float": {
        "description": "Floating point parameter",
        "supports_log_scale": True
    },
    "int": {
        "description": "Integer parameter",
        "supports_log_scale": True
    },
    "categorical": {
        "description": "Categorical parameter",
        "supports_log_scale": False
    },
    "bool": {
        "description": "Boolean parameter",
        "supports_log_scale": False
    }
}


AGENT_EXPERIMENT_TYPES: Dict[str, List[str]] = {
    "sentiment": ["training", "evaluation", "hyperparameter_tuning"],
    "fundamental": ["training", "evaluation", "ablation"],
    "technical": ["training", "evaluation", "benchmark"],
    "liquidity": ["training", "evaluation", "inference"],
    "portfolio": ["training", "evaluation", "hyperparameter_tuning"],
    "risk": ["training", "evaluation", "benchmark"],
    "master": ["training", "evaluation", "ablation"]
}


METRIC_AGGREGATIONS: List[str] = [
    "min",
    "max",
    "mean",
    "median",
    "std",
    "last",
    "first"
]


# ================================================================
# Default Hyperparameter Spaces
# ================================================================

DEFAULT_HYPERPARAMETER_SPACES: Dict[str, Dict[str, Any]] = {
    "learning_rate": {
        "type": "float",
        "low": 1e-6,
        "high": 1e-1,
        "log_scale": True
    },
    "batch_size": {
        "type": "categorical",
        "choices": [16, 32, 64, 128, 256, 512]
    },
    "hidden_size": {
        "type": "categorical",
        "choices": [64, 128, 256, 512, 1024]
    },
    "num_layers": {
        "type": "int",
        "low": 1,
        "high": 12
    },
    "dropout": {
        "type": "float",
        "low": 0.0,
        "high": 0.5
    },
    "weight_decay": {
        "type": "float",
        "low": 1e-8,
        "high": 1e-2,
        "log_scale": True
    },
    "optimizer": {
        "type": "categorical",
        "choices": ["adam", "adamw", "sgd", "rmsprop"]
    },
    "scheduler": {
        "type": "categorical",
        "choices": ["cosine", "linear", "step", "exponential", "none"]
    }
}
