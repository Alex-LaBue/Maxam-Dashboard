"""
Analytics & Reporting Service Configuration
"""
import os
from typing import List, Optional
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Analytics service settings."""
    
    # Service Configuration
    service_name: str = "analytics-service"
    service_version: str = "5.0.0"
    debug: bool = Field(default=False, alias="DEBUG")
    environment: str = Field(default="development", alias="ENVIRONMENT")
    host: str = Field(default="0.0.0.0", alias="ANALYTICS_HOST")
    port: int = Field(default=8010, alias="ANALYTICS_PORT")
    workers: int = Field(default=4, alias="ANALYTICS_WORKERS")
    
    # Database - Primary (PostgreSQL)
    database_url: str = Field(
        default="postgresql://postgres:postgres@localhost:5432/analytics",
        alias="DATABASE_URL",
    )
    database_pool_size: int = Field(default=10, alias="DATABASE_POOL_SIZE")
    database_max_overflow: int = Field(default=20, alias="DATABASE_MAX_OVERFLOW")
    
    # Database - Time Series (TimescaleDB/ClickHouse)
    timeseries_url: str = Field(
        default="postgresql://postgres:postgres@localhost:5432/timeseries",
        alias="TIMESERIES_URL",
    )
    
    # Redis
    redis_url: str = Field(default="redis://localhost:6379/5", alias="REDIS_URL")
    redis_prefix: str = Field(default="analytics:", alias="REDIS_PREFIX")
    
    # Kafka
    kafka_bootstrap_servers: str = Field(
        default="localhost:9092",
        alias="KAFKA_BOOTSTRAP_SERVERS",
    )
    kafka_consumer_group: str = Field(
        default="analytics-service",
        alias="KAFKA_CONSUMER_GROUP",
    )
    kafka_topics: List[str] = Field(
        default=["trades", "orders", "positions", "portfolio-updates", "agent-signals"],
        alias="KAFKA_TOPICS",
    )
    
    # External Services
    portfolio_service_url: str = Field(
        default="http://localhost:8008",
        alias="PORTFOLIO_SERVICE_URL",
    )
    trading_service_url: str = Field(
        default="http://localhost:8004",
        alias="TRADING_SERVICE_URL",
    )
    market_data_url: str = Field(
        default="http://localhost:8005",
        alias="MARKET_DATA_SERVICE_URL",
    )
    risk_service_url: str = Field(
        default="http://localhost:8007",
        alias="RISK_SERVICE_URL",
    )
    
    # Aggregation Settings
    snapshot_interval_minutes: int = Field(default=15, alias="SNAPSHOT_INTERVAL_MINUTES")
    daily_aggregation_hour: int = Field(default=0, alias="DAILY_AGGREGATION_HOUR")
    retention_days_raw: int = Field(default=30, alias="RETENTION_DAYS_RAW")
    retention_days_aggregated: int = Field(default=365, alias="RETENTION_DAYS_AGGREGATED")
    retention_days_reports: int = Field(default=2555, alias="RETENTION_DAYS_REPORTS")  # 7 years
    
    # Performance Metrics
    risk_free_rate: float = Field(default=0.05, alias="RISK_FREE_RATE")
    benchmark_symbol: str = Field(default="BTCUSDT", alias="BENCHMARK_SYMBOL")
    trading_days_per_year: int = Field(default=365, alias="TRADING_DAYS_PER_YEAR")
    
    # Report Generation
    report_output_dir: str = Field(default="/data/reports", alias="REPORT_OUTPUT_DIR")
    max_report_size_mb: int = Field(default=100, alias="MAX_REPORT_SIZE_MB")
    
    # Export Settings
    export_formats: List[str] = Field(
        default=["json", "csv", "pdf", "xlsx"],
        alias="EXPORT_FORMATS",
    )
    
    # Caching
    cache_ttl_seconds: int = Field(default=300, alias="CACHE_TTL_SECONDS")
    cache_dashboard_ttl: int = Field(default=60, alias="CACHE_DASHBOARD_TTL")
    
    # Metrics
    metrics_enabled: bool = Field(default=True, alias="METRICS_ENABLED")
    metrics_port: int = Field(default=9110, alias="METRICS_PORT")
    
    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()
