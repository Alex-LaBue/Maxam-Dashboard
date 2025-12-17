"""
IQ-167 V5.0 ULTRA - Feature Store Service Configuration

Manages feature definitions, transformations, storage, and serving
for all AI agents in the trading system.
"""

from typing import Dict, List, Any, Optional
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Feature Store Service settings."""
    
    # Service identification
    SERVICE_NAME: str = "feature-store-service"
    SERVICE_VERSION: str = "5.0.0"
    SERVICE_PORT: int = 8021
    METRICS_PORT: int = 9121
    DEBUG: bool = False
    
    # Database configuration (PostgreSQL/TimescaleDB for offline store)
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/iq167_features"
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 10
    DATABASE_POOL_TIMEOUT: int = 30
    
    # Redis configuration (Online store for low-latency serving)
    REDIS_URL: str = "redis://localhost:6379/13"
    REDIS_MAX_CONNECTIONS: int = 100
    REDIS_SOCKET_TIMEOUT: int = 5
    
    # ClickHouse configuration (Historical feature storage)
    CLICKHOUSE_HOST: str = "localhost"
    CLICKHOUSE_PORT: int = 9000
    CLICKHOUSE_DATABASE: str = "iq167_features"
    CLICKHOUSE_USER: str = "default"
    CLICKHOUSE_PASSWORD: str = ""
    CLICKHOUSE_ENABLED: bool = False
    
    # Feature store configuration
    DEFAULT_TTL_SECONDS: int = 86400  # 24 hours
    MAX_FEATURE_GROUPS: int = 500
    MAX_FEATURES_PER_GROUP: int = 200
    MAX_TRANSFORMATIONS: int = 100
    MAX_DATA_SOURCES: int = 50
    MAX_MATERIALIZATION_JOBS: int = 100
    
    # Online store configuration
    ONLINE_STORE_TTL_SECONDS: int = 3600  # 1 hour
    ONLINE_STORE_MAX_KEYS: int = 10_000_000
    ONLINE_STORE_BATCH_SIZE: int = 1000
    ONLINE_STORE_PIPELINE_SIZE: int = 100
    
    # Offline store configuration
    OFFLINE_STORE_RETENTION_DAYS: int = 365
    OFFLINE_STORE_PARTITION_BY: str = "month"  # day, week, month
    OFFLINE_STORE_COMPRESSION: str = "lz4"
    
    # Feature computation configuration
    COMPUTATION_TIMEOUT_SECONDS: int = 300
    COMPUTATION_MAX_RETRIES: int = 3
    COMPUTATION_BATCH_SIZE: int = 10000
    COMPUTATION_PARALLELISM: int = 4
    
    # Feature serving configuration
    SERVING_TIMEOUT_MS: int = 50
    SERVING_MAX_FEATURES_PER_REQUEST: int = 100
    SERVING_CACHE_TTL_SECONDS: int = 60
    
    # Materialization configuration
    MATERIALIZATION_INTERVAL_MINUTES: int = 15
    MATERIALIZATION_MAX_CONCURRENT: int = 5
    MATERIALIZATION_RETRY_DELAY_SECONDS: int = 60
    
    # Monitoring configuration
    ENABLE_FEATURE_STATISTICS: bool = True
    STATISTICS_SAMPLE_RATE: float = 0.1  # 10% sampling
    DRIFT_DETECTION_ENABLED: bool = True
    DRIFT_THRESHOLD_STD: float = 3.0  # 3 standard deviations
    
    # Integration configuration
    EXPERIMENT_TRACKING_URL: str = "http://localhost:8020"
    MODEL_REGISTRY_URL: str = "http://localhost:8019"
    DATA_INGESTION_URL: str = "http://localhost:8001"
    
    # S3/Object storage for feature artifacts
    S3_BUCKET: str = "iq167-features"
    S3_ENDPOINT_URL: Optional[str] = None
    S3_ACCESS_KEY: Optional[str] = None
    S3_SECRET_KEY: Optional[str] = None
    S3_REGION: str = "us-east-1"
    
    class Config:
        env_file = ".env"
        env_prefix = "FEATURE_STORE_"


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Feature value types
FEATURE_VALUE_TYPES = {
    "int32": {
        "python_type": "int",
        "numpy_dtype": "int32",
        "description": "32-bit integer",
        "default_value": 0
    },
    "int64": {
        "python_type": "int",
        "numpy_dtype": "int64",
        "description": "64-bit integer",
        "default_value": 0
    },
    "float32": {
        "python_type": "float",
        "numpy_dtype": "float32",
        "description": "32-bit floating point",
        "default_value": 0.0
    },
    "float64": {
        "python_type": "float",
        "numpy_dtype": "float64",
        "description": "64-bit floating point",
        "default_value": 0.0
    },
    "string": {
        "python_type": "str",
        "numpy_dtype": "object",
        "description": "Variable-length string",
        "default_value": ""
    },
    "bool": {
        "python_type": "bool",
        "numpy_dtype": "bool",
        "description": "Boolean value",
        "default_value": False
    },
    "timestamp": {
        "python_type": "datetime",
        "numpy_dtype": "datetime64[ns]",
        "description": "Timestamp with nanosecond precision",
        "default_value": None
    },
    "array_float32": {
        "python_type": "list",
        "numpy_dtype": "object",
        "description": "Array of 32-bit floats (embeddings)",
        "default_value": []
    },
    "array_float64": {
        "python_type": "list",
        "numpy_dtype": "object",
        "description": "Array of 64-bit floats",
        "default_value": []
    },
    "json": {
        "python_type": "dict",
        "numpy_dtype": "object",
        "description": "JSON object",
        "default_value": {}
    }
}

# Feature group types
FEATURE_GROUP_TYPES = {
    "batch": {
        "description": "Features computed in batch from offline sources",
        "update_frequency": "scheduled",
        "latency": "high",
        "use_cases": ["training", "batch_inference"]
    },
    "streaming": {
        "description": "Features computed in real-time from streaming sources",
        "update_frequency": "real-time",
        "latency": "low",
        "use_cases": ["online_inference", "real-time_decisions"]
    },
    "on_demand": {
        "description": "Features computed on-demand at request time",
        "update_frequency": "on_request",
        "latency": "variable",
        "use_cases": ["derived_features", "expensive_computations"]
    },
    "precomputed": {
        "description": "Static features that rarely change",
        "update_frequency": "manual",
        "latency": "very_low",
        "use_cases": ["entity_metadata", "configuration"]
    }
}

# Data source types
DATA_SOURCE_TYPES = {
    "database": {
        "description": "Relational database (PostgreSQL, MySQL)",
        "protocols": ["postgresql", "mysql", "sqlite"],
        "batch_capable": True,
        "streaming_capable": False
    },
    "kafka": {
        "description": "Apache Kafka streaming platform",
        "protocols": ["kafka", "confluent"],
        "batch_capable": False,
        "streaming_capable": True
    },
    "redis": {
        "description": "Redis key-value store",
        "protocols": ["redis", "redis-cluster"],
        "batch_capable": True,
        "streaming_capable": True
    },
    "s3": {
        "description": "S3-compatible object storage",
        "protocols": ["s3", "minio", "gcs"],
        "batch_capable": True,
        "streaming_capable": False
    },
    "api": {
        "description": "REST/GraphQL API",
        "protocols": ["http", "https", "websocket"],
        "batch_capable": True,
        "streaming_capable": True
    },
    "file": {
        "description": "Local or network file system",
        "protocols": ["local", "nfs", "hdfs"],
        "batch_capable": True,
        "streaming_capable": False
    },
    "clickhouse": {
        "description": "ClickHouse OLAP database",
        "protocols": ["clickhouse", "clickhouse-native"],
        "batch_capable": True,
        "streaming_capable": False
    },
    "timescaledb": {
        "description": "TimescaleDB time-series database",
        "protocols": ["timescaledb"],
        "batch_capable": True,
        "streaming_capable": True
    }
}

# Transformation types
TRANSFORMATION_TYPES = {
    "identity": {
        "description": "No transformation, pass through",
        "parameters": []
    },
    "standardize": {
        "description": "Z-score normalization (mean=0, std=1)",
        "parameters": ["mean", "std"]
    },
    "normalize": {
        "description": "Min-max normalization to [0, 1]",
        "parameters": ["min", "max"]
    },
    "log": {
        "description": "Natural logarithm transformation",
        "parameters": ["offset"]
    },
    "log1p": {
        "description": "Log(1 + x) transformation",
        "parameters": []
    },
    "sqrt": {
        "description": "Square root transformation",
        "parameters": []
    },
    "power": {
        "description": "Power transformation",
        "parameters": ["exponent"]
    },
    "boxcox": {
        "description": "Box-Cox transformation",
        "parameters": ["lambda"]
    },
    "yeojohnson": {
        "description": "Yeo-Johnson transformation",
        "parameters": ["lambda"]
    },
    "clip": {
        "description": "Clip values to range",
        "parameters": ["min", "max"]
    },
    "bucket": {
        "description": "Bucket into categories",
        "parameters": ["boundaries", "labels"]
    },
    "onehot": {
        "description": "One-hot encoding for categoricals",
        "parameters": ["categories"]
    },
    "hash": {
        "description": "Hash encoding for high-cardinality categoricals",
        "parameters": ["num_buckets"]
    },
    "embedding_lookup": {
        "description": "Lookup embedding vector",
        "parameters": ["embedding_table"]
    },
    "lag": {
        "description": "Time-lagged feature",
        "parameters": ["periods", "fill_value"]
    },
    "rolling_mean": {
        "description": "Rolling mean aggregation",
        "parameters": ["window", "min_periods"]
    },
    "rolling_std": {
        "description": "Rolling standard deviation",
        "parameters": ["window", "min_periods"]
    },
    "rolling_max": {
        "description": "Rolling maximum",
        "parameters": ["window", "min_periods"]
    },
    "rolling_min": {
        "description": "Rolling minimum",
        "parameters": ["window", "min_periods"]
    },
    "ewm": {
        "description": "Exponentially weighted moving average",
        "parameters": ["span", "alpha"]
    },
    "diff": {
        "description": "Difference from previous value",
        "parameters": ["periods"]
    },
    "pct_change": {
        "description": "Percentage change from previous value",
        "parameters": ["periods"]
    },
    "custom": {
        "description": "Custom Python function",
        "parameters": ["function_name", "module_path"]
    }
}

# Aggregation types for feature views
AGGREGATION_TYPES = {
    "sum": "Sum of values",
    "mean": "Mean of values",
    "min": "Minimum value",
    "max": "Maximum value",
    "count": "Count of values",
    "count_distinct": "Count of distinct values",
    "std": "Standard deviation",
    "var": "Variance",
    "median": "Median value",
    "percentile": "Percentile value",
    "first": "First value",
    "last": "Last value",
    "mode": "Most frequent value"
}

# Time windows for aggregations
TIME_WINDOWS = {
    "1m": {"seconds": 60, "description": "1 minute"},
    "5m": {"seconds": 300, "description": "5 minutes"},
    "15m": {"seconds": 900, "description": "15 minutes"},
    "1h": {"seconds": 3600, "description": "1 hour"},
    "4h": {"seconds": 14400, "description": "4 hours"},
    "1d": {"seconds": 86400, "description": "1 day"},
    "7d": {"seconds": 604800, "description": "7 days"},
    "30d": {"seconds": 2592000, "description": "30 days"},
    "90d": {"seconds": 7776000, "description": "90 days"},
    "365d": {"seconds": 31536000, "description": "365 days"}
}

# Agent-specific feature namespaces
AGENT_FEATURE_NAMESPACES = {
    "sentiment": {
        "prefix": "sent_",
        "default_groups": ["social_sentiment", "news_sentiment", "on_chain_sentiment"],
        "key_features": [
            "twitter_sentiment_score",
            "reddit_sentiment_score",
            "news_sentiment_score",
            "fear_greed_index",
            "social_volume_24h",
            "influencer_sentiment"
        ]
    },
    "fundamental": {
        "prefix": "fund_",
        "default_groups": ["protocol_metrics", "financial_ratios", "macro_indicators"],
        "key_features": [
            "tvl_usd",
            "tvl_change_7d",
            "protocol_revenue_30d",
            "pe_ratio",
            "price_to_book",
            "market_cap",
            "circulating_supply"
        ]
    },
    "technical": {
        "prefix": "tech_",
        "default_groups": ["price_features", "volume_features", "indicators"],
        "key_features": [
            "price_sma_20",
            "price_ema_50",
            "rsi_14",
            "macd_signal",
            "bollinger_upper",
            "volume_ma_20",
            "atr_14"
        ]
    },
    "liquidity": {
        "prefix": "liq_",
        "default_groups": ["order_book", "market_depth", "execution_metrics"],
        "key_features": [
            "bid_ask_spread",
            "depth_imbalance",
            "volume_24h",
            "trade_count_24h",
            "avg_trade_size",
            "slippage_estimate"
        ]
    },
    "portfolio": {
        "prefix": "port_",
        "default_groups": ["position_features", "risk_metrics", "performance"],
        "key_features": [
            "position_size",
            "unrealized_pnl",
            "realized_pnl",
            "portfolio_beta",
            "sharpe_ratio",
            "max_drawdown"
        ]
    },
    "risk": {
        "prefix": "risk_",
        "default_groups": ["var_metrics", "exposure_metrics", "limit_metrics"],
        "key_features": [
            "var_95",
            "cvar_95",
            "position_concentration",
            "correlation_risk",
            "liquidity_risk",
            "smart_contract_risk"
        ]
    },
    "master": {
        "prefix": "master_",
        "default_groups": ["agent_signals", "confidence_scores", "decision_features"],
        "key_features": [
            "sentiment_signal",
            "fundamental_signal",
            "technical_signal",
            "liquidity_signal",
            "composite_score",
            "confidence_level"
        ]
    }
}

# Entity types (what features are computed for)
ENTITY_TYPES = {
    "asset": {
        "description": "Trading asset (SOL, BTC, ETH, etc.)",
        "id_column": "asset_id",
        "common_features": ["price", "volume", "market_cap"]
    },
    "protocol": {
        "description": "DeFi protocol",
        "id_column": "protocol_id",
        "common_features": ["tvl", "revenue", "user_count"]
    },
    "wallet": {
        "description": "Blockchain wallet address",
        "id_column": "wallet_address",
        "common_features": ["balance", "transaction_count", "age"]
    },
    "pool": {
        "description": "Liquidity pool",
        "id_column": "pool_id",
        "common_features": ["liquidity", "volume_24h", "fee_tier"]
    },
    "user": {
        "description": "System user",
        "id_column": "user_id",
        "common_features": ["trade_count", "pnl", "risk_score"]
    },
    "order": {
        "description": "Trading order",
        "id_column": "order_id",
        "common_features": ["size", "price", "fill_ratio"]
    },
    "position": {
        "description": "Trading position",
        "id_column": "position_id",
        "common_features": ["size", "entry_price", "unrealized_pnl"]
    }
}

# Materialization job statuses
MATERIALIZATION_STATUSES = [
    "pending",
    "running",
    "completed",
    "failed",
    "cancelled"
]

# Feature view types
FEATURE_VIEW_TYPES = {
    "standard": {
        "description": "Direct mapping from feature group",
        "supports_ttl": True,
        "supports_online": True
    },
    "on_demand": {
        "description": "Computed at request time",
        "supports_ttl": False,
        "supports_online": False
    },
    "stream": {
        "description": "Continuously updated from stream",
        "supports_ttl": True,
        "supports_online": True
    }
}

# Statistics types for feature monitoring
STATISTICS_TYPES = {
    "count": "Number of values",
    "null_count": "Number of null values",
    "null_ratio": "Ratio of null values",
    "min": "Minimum value",
    "max": "Maximum value",
    "mean": "Mean value",
    "std": "Standard deviation",
    "median": "Median value",
    "p25": "25th percentile",
    "p75": "75th percentile",
    "p95": "95th percentile",
    "p99": "99th percentile",
    "unique_count": "Number of unique values",
    "unique_ratio": "Ratio of unique values"
}

# Drift detection methods
DRIFT_DETECTION_METHODS = {
    "ks_test": {
        "description": "Kolmogorov-Smirnov test",
        "for_types": ["float32", "float64", "int32", "int64"],
        "default_threshold": 0.05
    },
    "chi_square": {
        "description": "Chi-square test for categorical features",
        "for_types": ["string", "bool"],
        "default_threshold": 0.05
    },
    "psi": {
        "description": "Population Stability Index",
        "for_types": ["float32", "float64", "int32", "int64"],
        "default_threshold": 0.2
    },
    "wasserstein": {
        "description": "Wasserstein distance",
        "for_types": ["float32", "float64"],
        "default_threshold": 0.1
    },
    "jensen_shannon": {
        "description": "Jensen-Shannon divergence",
        "for_types": ["float32", "float64", "string"],
        "default_threshold": 0.1
    }
}
