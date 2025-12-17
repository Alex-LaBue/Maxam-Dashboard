"""
IQ-167 V5.0 ULTRA - Data Validation Service Configuration

Comprehensive configuration for data quality monitoring, schema validation,
anomaly detection, and quality metrics tracking.
"""

import os
from typing import Dict, List, Any, Optional
from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Data Validation Service settings."""
    
    # ==========================================================================
    # Service Configuration
    # ==========================================================================
    SERVICE_NAME: str = "data-validation-service"
    SERVICE_VERSION: str = "5.0.0"
    SERVICE_PORT: int = 8022
    METRICS_PORT: int = 9122
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    
    # ==========================================================================
    # Database Configuration (PostgreSQL)
    # ==========================================================================
    DATABASE_URL: str = "postgresql+asyncpg://iq167:iq167pass@localhost:5432/iq167_validation"
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 10
    DATABASE_POOL_TIMEOUT: int = 30
    
    # ==========================================================================
    # Redis Configuration
    # ==========================================================================
    REDIS_URL: str = "redis://localhost:6379/14"
    REDIS_MAX_CONNECTIONS: int = 50
    REDIS_SOCKET_TIMEOUT: float = 5.0
    
    # ==========================================================================
    # Validation Limits
    # ==========================================================================
    MAX_SCHEMAS: int = 500
    MAX_RULES_PER_SCHEMA: int = 100
    MAX_EXPECTATIONS_PER_SUITE: int = 200
    MAX_VALIDATION_JOBS: int = 50
    MAX_ANOMALY_DETECTORS: int = 100
    MAX_DATA_SOURCES: int = 100
    
    # ==========================================================================
    # Profiling Configuration
    # ==========================================================================
    PROFILING_SAMPLE_SIZE: int = 10000
    PROFILING_MAX_UNIQUE_VALUES: int = 1000
    PROFILING_HISTOGRAM_BINS: int = 50
    PROFILING_TIMEOUT_SECONDS: int = 300
    
    # ==========================================================================
    # Anomaly Detection Configuration
    # ==========================================================================
    ANOMALY_DETECTION_ENABLED: bool = True
    ANOMALY_ZSCORE_THRESHOLD: float = 3.0
    ANOMALY_IQR_MULTIPLIER: float = 1.5
    ANOMALY_ISOLATION_FOREST_CONTAMINATION: float = 0.1
    ANOMALY_MIN_SAMPLES: int = 100
    ANOMALY_LOOKBACK_DAYS: int = 30
    
    # ==========================================================================
    # Quality Metrics Configuration
    # ==========================================================================
    QUALITY_SCORE_WEIGHTS: Dict[str, float] = {
        "completeness": 0.25,
        "accuracy": 0.25,
        "consistency": 0.20,
        "timeliness": 0.15,
        "uniqueness": 0.15
    }
    QUALITY_THRESHOLD_CRITICAL: float = 0.6
    QUALITY_THRESHOLD_WARNING: float = 0.8
    QUALITY_HISTORY_DAYS: int = 90
    
    # ==========================================================================
    # Alerting Configuration
    # ==========================================================================
    ALERTING_ENABLED: bool = True
    ALERT_COOLDOWN_MINUTES: int = 15
    ALERT_MAX_PER_HOUR: int = 20
    SLACK_WEBHOOK_URL: Optional[str] = None
    PAGERDUTY_ROUTING_KEY: Optional[str] = None
    EMAIL_SMTP_HOST: Optional[str] = None
    EMAIL_FROM: str = "data-validation@iq167.com"
    
    # ==========================================================================
    # Scheduling Configuration
    # ==========================================================================
    VALIDATION_SCHEDULE_ENABLED: bool = True
    DEFAULT_SCHEDULE_CRON: str = "0 */6 * * *"  # Every 6 hours
    PROFILING_SCHEDULE_CRON: str = "0 0 * * *"  # Daily at midnight
    
    # ==========================================================================
    # Integration URLs
    # ==========================================================================
    FEATURE_STORE_URL: str = "http://localhost:8021"
    DATA_INGESTION_URL: str = "http://localhost:8001"
    MONITORING_SERVICE_URL: str = "http://localhost:8017"
    NOTIFICATION_SERVICE_URL: str = "http://localhost:8024"
    
    # ==========================================================================
    # Storage Configuration
    # ==========================================================================
    S3_BUCKET: str = "iq167-validation-results"
    S3_REGION: str = "us-east-1"
    RESULTS_RETENTION_DAYS: int = 365
    
    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# =============================================================================
# Data Types
# =============================================================================

DATA_TYPES: Dict[str, Dict[str, Any]] = {
    "string": {
        "python_type": "str",
        "validators": ["not_null", "min_length", "max_length", "regex", "in_set"],
        "description": "Variable-length string"
    },
    "integer": {
        "python_type": "int",
        "validators": ["not_null", "min_value", "max_value", "in_range", "in_set"],
        "description": "Integer number"
    },
    "float": {
        "python_type": "float",
        "validators": ["not_null", "min_value", "max_value", "in_range", "is_finite"],
        "description": "Floating-point number"
    },
    "boolean": {
        "python_type": "bool",
        "validators": ["not_null"],
        "description": "Boolean value"
    },
    "datetime": {
        "python_type": "datetime",
        "validators": ["not_null", "min_date", "max_date", "is_future", "is_past"],
        "description": "Date and time"
    },
    "date": {
        "python_type": "date",
        "validators": ["not_null", "min_date", "max_date"],
        "description": "Date only"
    },
    "uuid": {
        "python_type": "UUID",
        "validators": ["not_null", "is_valid_uuid"],
        "description": "UUID identifier"
    },
    "json": {
        "python_type": "dict",
        "validators": ["not_null", "is_valid_json", "json_schema"],
        "description": "JSON object"
    },
    "array": {
        "python_type": "list",
        "validators": ["not_null", "min_length", "max_length", "unique_items"],
        "description": "Array/list of items"
    },
    "decimal": {
        "python_type": "Decimal",
        "validators": ["not_null", "min_value", "max_value", "precision"],
        "description": "Precise decimal number"
    }
}


# =============================================================================
# Validation Rule Types
# =============================================================================

VALIDATION_RULE_TYPES: Dict[str, Dict[str, Any]] = {
    # Null checks
    "not_null": {
        "description": "Value must not be null",
        "parameters": [],
        "applicable_types": ["all"]
    },
    "is_null": {
        "description": "Value must be null",
        "parameters": [],
        "applicable_types": ["all"]
    },
    
    # String validations
    "min_length": {
        "description": "Minimum string length",
        "parameters": ["length"],
        "applicable_types": ["string", "array"]
    },
    "max_length": {
        "description": "Maximum string length",
        "parameters": ["length"],
        "applicable_types": ["string", "array"]
    },
    "regex": {
        "description": "Must match regex pattern",
        "parameters": ["pattern"],
        "applicable_types": ["string"]
    },
    "email": {
        "description": "Must be valid email",
        "parameters": [],
        "applicable_types": ["string"]
    },
    "url": {
        "description": "Must be valid URL",
        "parameters": [],
        "applicable_types": ["string"]
    },
    
    # Numeric validations
    "min_value": {
        "description": "Minimum value",
        "parameters": ["value"],
        "applicable_types": ["integer", "float", "decimal"]
    },
    "max_value": {
        "description": "Maximum value",
        "parameters": ["value"],
        "applicable_types": ["integer", "float", "decimal"]
    },
    "in_range": {
        "description": "Value must be in range",
        "parameters": ["min", "max"],
        "applicable_types": ["integer", "float", "decimal"]
    },
    "positive": {
        "description": "Value must be positive",
        "parameters": [],
        "applicable_types": ["integer", "float", "decimal"]
    },
    "negative": {
        "description": "Value must be negative",
        "parameters": [],
        "applicable_types": ["integer", "float", "decimal"]
    },
    "is_finite": {
        "description": "Value must be finite (not NaN/Inf)",
        "parameters": [],
        "applicable_types": ["float"]
    },
    
    # Set validations
    "in_set": {
        "description": "Value must be in allowed set",
        "parameters": ["values"],
        "applicable_types": ["all"]
    },
    "not_in_set": {
        "description": "Value must not be in set",
        "parameters": ["values"],
        "applicable_types": ["all"]
    },
    
    # Date validations
    "min_date": {
        "description": "Minimum date",
        "parameters": ["date"],
        "applicable_types": ["datetime", "date"]
    },
    "max_date": {
        "description": "Maximum date",
        "parameters": ["date"],
        "applicable_types": ["datetime", "date"]
    },
    "is_future": {
        "description": "Date must be in future",
        "parameters": [],
        "applicable_types": ["datetime", "date"]
    },
    "is_past": {
        "description": "Date must be in past",
        "parameters": [],
        "applicable_types": ["datetime", "date"]
    },
    
    # Uniqueness
    "unique": {
        "description": "Values must be unique",
        "parameters": [],
        "applicable_types": ["all"]
    },
    "unique_combination": {
        "description": "Combination of columns must be unique",
        "parameters": ["columns"],
        "applicable_types": ["all"]
    },
    
    # Referential integrity
    "foreign_key": {
        "description": "Value must exist in reference table",
        "parameters": ["table", "column"],
        "applicable_types": ["all"]
    },
    
    # Custom
    "custom_sql": {
        "description": "Custom SQL validation",
        "parameters": ["sql_expression"],
        "applicable_types": ["all"]
    },
    "custom_python": {
        "description": "Custom Python validation",
        "parameters": ["function_name", "module_path"],
        "applicable_types": ["all"]
    }
}


# =============================================================================
# Great Expectations Style Expectations
# =============================================================================

EXPECTATION_TYPES: Dict[str, Dict[str, Any]] = {
    # Column existence
    "expect_column_to_exist": {
        "description": "Expect column to exist in dataset",
        "parameters": ["column"],
        "category": "schema"
    },
    "expect_table_columns_to_match_ordered_list": {
        "description": "Expect columns to match ordered list",
        "parameters": ["column_list"],
        "category": "schema"
    },
    "expect_table_columns_to_match_set": {
        "description": "Expect columns to match set",
        "parameters": ["column_set"],
        "category": "schema"
    },
    
    # Column types
    "expect_column_values_to_be_of_type": {
        "description": "Expect column values to be of type",
        "parameters": ["column", "type_"],
        "category": "type"
    },
    
    # Null checks
    "expect_column_values_to_not_be_null": {
        "description": "Expect no null values",
        "parameters": ["column", "mostly"],
        "category": "completeness"
    },
    "expect_column_values_to_be_null": {
        "description": "Expect all null values",
        "parameters": ["column", "mostly"],
        "category": "completeness"
    },
    
    # Value ranges
    "expect_column_values_to_be_between": {
        "description": "Expect values between min and max",
        "parameters": ["column", "min_value", "max_value", "mostly"],
        "category": "validity"
    },
    "expect_column_min_to_be_between": {
        "description": "Expect column min to be between",
        "parameters": ["column", "min_value", "max_value"],
        "category": "validity"
    },
    "expect_column_max_to_be_between": {
        "description": "Expect column max to be between",
        "parameters": ["column", "min_value", "max_value"],
        "category": "validity"
    },
    "expect_column_mean_to_be_between": {
        "description": "Expect column mean to be between",
        "parameters": ["column", "min_value", "max_value"],
        "category": "validity"
    },
    "expect_column_median_to_be_between": {
        "description": "Expect column median to be between",
        "parameters": ["column", "min_value", "max_value"],
        "category": "validity"
    },
    "expect_column_stdev_to_be_between": {
        "description": "Expect column stdev to be between",
        "parameters": ["column", "min_value", "max_value"],
        "category": "validity"
    },
    
    # Set membership
    "expect_column_values_to_be_in_set": {
        "description": "Expect values to be in set",
        "parameters": ["column", "value_set", "mostly"],
        "category": "validity"
    },
    "expect_column_values_to_not_be_in_set": {
        "description": "Expect values to not be in set",
        "parameters": ["column", "value_set", "mostly"],
        "category": "validity"
    },
    
    # String patterns
    "expect_column_values_to_match_regex": {
        "description": "Expect values to match regex",
        "parameters": ["column", "regex", "mostly"],
        "category": "validity"
    },
    "expect_column_values_to_not_match_regex": {
        "description": "Expect values to not match regex",
        "parameters": ["column", "regex", "mostly"],
        "category": "validity"
    },
    "expect_column_value_lengths_to_be_between": {
        "description": "Expect string lengths between",
        "parameters": ["column", "min_value", "max_value", "mostly"],
        "category": "validity"
    },
    
    # Uniqueness
    "expect_column_values_to_be_unique": {
        "description": "Expect values to be unique",
        "parameters": ["column", "mostly"],
        "category": "uniqueness"
    },
    "expect_compound_columns_to_be_unique": {
        "description": "Expect compound columns to be unique",
        "parameters": ["column_list"],
        "category": "uniqueness"
    },
    
    # Row counts
    "expect_table_row_count_to_be_between": {
        "description": "Expect row count between",
        "parameters": ["min_value", "max_value"],
        "category": "volume"
    },
    "expect_table_row_count_to_equal": {
        "description": "Expect exact row count",
        "parameters": ["value"],
        "category": "volume"
    },
    
    # Column pairs
    "expect_column_pair_values_to_be_equal": {
        "description": "Expect column pair values equal",
        "parameters": ["column_A", "column_B", "mostly"],
        "category": "consistency"
    },
    "expect_column_pair_values_A_to_be_greater_than_B": {
        "description": "Expect column A > column B",
        "parameters": ["column_A", "column_B", "mostly"],
        "category": "consistency"
    },
    
    # Distributions
    "expect_column_distinct_values_to_be_in_set": {
        "description": "Expect distinct values in set",
        "parameters": ["column", "value_set"],
        "category": "validity"
    },
    "expect_column_distinct_values_to_contain_set": {
        "description": "Expect distinct values contain set",
        "parameters": ["column", "value_set"],
        "category": "validity"
    },
    "expect_column_proportion_of_unique_values_to_be_between": {
        "description": "Expect proportion unique between",
        "parameters": ["column", "min_value", "max_value"],
        "category": "uniqueness"
    }
}


# =============================================================================
# Anomaly Detection Methods
# =============================================================================

ANOMALY_DETECTION_METHODS: Dict[str, Dict[str, Any]] = {
    "zscore": {
        "description": "Z-score based detection",
        "parameters": ["threshold"],
        "default_threshold": 3.0,
        "applicable_types": ["numeric"]
    },
    "iqr": {
        "description": "Interquartile range detection",
        "parameters": ["multiplier"],
        "default_multiplier": 1.5,
        "applicable_types": ["numeric"]
    },
    "isolation_forest": {
        "description": "Isolation Forest algorithm",
        "parameters": ["contamination", "n_estimators"],
        "default_contamination": 0.1,
        "applicable_types": ["numeric", "multivariate"]
    },
    "local_outlier_factor": {
        "description": "Local Outlier Factor algorithm",
        "parameters": ["n_neighbors", "contamination"],
        "default_n_neighbors": 20,
        "applicable_types": ["numeric", "multivariate"]
    },
    "dbscan": {
        "description": "DBSCAN clustering for anomalies",
        "parameters": ["eps", "min_samples"],
        "applicable_types": ["numeric", "multivariate"]
    },
    "moving_average": {
        "description": "Moving average deviation",
        "parameters": ["window_size", "threshold_std"],
        "default_window": 24,
        "applicable_types": ["time_series"]
    },
    "seasonal_decompose": {
        "description": "Seasonal decomposition residuals",
        "parameters": ["period", "threshold_std"],
        "applicable_types": ["time_series"]
    },
    "prophet": {
        "description": "Facebook Prophet anomaly detection",
        "parameters": ["interval_width"],
        "default_interval_width": 0.95,
        "applicable_types": ["time_series"]
    }
}


# =============================================================================
# Quality Dimensions
# =============================================================================

QUALITY_DIMENSIONS: Dict[str, Dict[str, Any]] = {
    "completeness": {
        "description": "Ratio of non-null values",
        "calculation": "non_null_count / total_count",
        "weight": 0.25,
        "metrics": ["null_ratio", "missing_ratio", "fill_rate"]
    },
    "accuracy": {
        "description": "Ratio of values conforming to rules",
        "calculation": "valid_count / non_null_count",
        "weight": 0.25,
        "metrics": ["validation_pass_rate", "error_rate", "anomaly_rate"]
    },
    "consistency": {
        "description": "Ratio of consistent values across sources",
        "calculation": "consistent_count / total_comparisons",
        "weight": 0.20,
        "metrics": ["cross_source_match_rate", "duplicate_rate", "conflict_rate"]
    },
    "timeliness": {
        "description": "Freshness of data",
        "calculation": "1 - (data_age / acceptable_age)",
        "weight": 0.15,
        "metrics": ["data_age_seconds", "update_frequency", "lag_seconds"]
    },
    "uniqueness": {
        "description": "Ratio of unique values",
        "calculation": "unique_count / total_count",
        "weight": 0.15,
        "metrics": ["unique_ratio", "duplicate_count", "cardinality"]
    }
}


# =============================================================================
# Alert Severity Levels
# =============================================================================

ALERT_SEVERITY_LEVELS: Dict[str, Dict[str, Any]] = {
    "critical": {
        "priority": 1,
        "color": "#FF0000",
        "notify_channels": ["pagerduty", "slack", "email"],
        "auto_escalate": True,
        "escalation_minutes": 15
    },
    "high": {
        "priority": 2,
        "color": "#FF6600",
        "notify_channels": ["slack", "email"],
        "auto_escalate": True,
        "escalation_minutes": 60
    },
    "medium": {
        "priority": 3,
        "color": "#FFCC00",
        "notify_channels": ["slack"],
        "auto_escalate": False,
        "escalation_minutes": None
    },
    "low": {
        "priority": 4,
        "color": "#00CC00",
        "notify_channels": ["slack"],
        "auto_escalate": False,
        "escalation_minutes": None
    },
    "info": {
        "priority": 5,
        "color": "#0066CC",
        "notify_channels": [],
        "auto_escalate": False,
        "escalation_minutes": None
    }
}


# =============================================================================
# Validation Result Status
# =============================================================================

VALIDATION_STATUSES: List[str] = [
    "pending",
    "running",
    "passed",
    "failed",
    "warning",
    "error",
    "skipped"
]


# =============================================================================
# Data Source Types for Validation
# =============================================================================

VALIDATION_SOURCE_TYPES: Dict[str, Dict[str, Any]] = {
    "database": {
        "description": "PostgreSQL/MySQL database table",
        "connection_params": ["host", "port", "database", "schema", "table"],
        "supports_profiling": True,
        "supports_sampling": True
    },
    "feature_store": {
        "description": "IQ-167 Feature Store",
        "connection_params": ["feature_group_id", "feature_view_id"],
        "supports_profiling": True,
        "supports_sampling": True
    },
    "kafka": {
        "description": "Kafka topic",
        "connection_params": ["bootstrap_servers", "topic", "group_id"],
        "supports_profiling": True,
        "supports_sampling": True
    },
    "api": {
        "description": "REST API endpoint",
        "connection_params": ["url", "method", "headers", "auth"],
        "supports_profiling": True,
        "supports_sampling": False
    },
    "s3": {
        "description": "S3 bucket files",
        "connection_params": ["bucket", "prefix", "file_format"],
        "supports_profiling": True,
        "supports_sampling": True
    },
    "dataframe": {
        "description": "In-memory DataFrame",
        "connection_params": [],
        "supports_profiling": True,
        "supports_sampling": True
    }
}


# =============================================================================
# Asset Classes for Validation
# =============================================================================

ASSET_VALIDATION_CONFIGS: Dict[str, Dict[str, Any]] = {
    "crypto": {
        "required_fields": ["symbol", "price", "volume_24h", "market_cap"],
        "price_range": {"min": 0, "max": 1000000},
        "volume_range": {"min": 0, "max": 1e15},
        "freshness_threshold_seconds": 60
    },
    "tradfi": {
        "required_fields": ["symbol", "price", "volume", "market_cap"],
        "price_range": {"min": 0, "max": 1000000},
        "volume_range": {"min": 0, "max": 1e15},
        "freshness_threshold_seconds": 300
    },
    "defi_protocol": {
        "required_fields": ["protocol_id", "tvl", "volume_24h", "fees_24h"],
        "tvl_range": {"min": 0, "max": 1e12},
        "freshness_threshold_seconds": 300
    },
    "on_chain": {
        "required_fields": ["block_number", "timestamp", "transaction_count"],
        "block_range": {"min": 0, "max": 1e12},
        "freshness_threshold_seconds": 30
    }
}
