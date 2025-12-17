"""
Backtesting Service Configuration
"""
import os
from typing import List, Optional
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Backtesting service settings."""
    
    # Service Configuration
    service_name: str = "backtesting-service"
    service_version: str = "5.0.0"
    debug: bool = Field(default=False, alias="DEBUG")
    environment: str = Field(default="development", alias="ENVIRONMENT")
    host: str = Field(default="0.0.0.0", alias="BACKTEST_HOST")
    port: int = Field(default="8009", alias="BACKTEST_PORT")
    workers: int = Field(default=4, alias="BACKTEST_WORKERS")
    
    # Database
    database_url: str = Field(
        default="postgresql://postgres:postgres@localhost:5432/backtesting",
        alias="DATABASE_URL",
    )
    database_pool_size: int = Field(default=10, alias="DATABASE_POOL_SIZE")
    database_max_overflow: int = Field(default=20, alias="DATABASE_MAX_OVERFLOW")
    
    # Redis
    redis_url: str = Field(default="redis://localhost:6379/4", alias="REDIS_URL")
    redis_prefix: str = Field(default="backtest:", alias="REDIS_PREFIX")
    
    # Kafka
    kafka_bootstrap_servers: str = Field(
        default="localhost:9092",
        alias="KAFKA_BOOTSTRAP_SERVERS",
    )
    kafka_consumer_group: str = Field(
        default="backtesting-service",
        alias="KAFKA_CONSUMER_GROUP",
    )
    
    # Market Data Service
    market_data_url: str = Field(
        default="http://localhost:8005",
        alias="MARKET_DATA_SERVICE_URL",
    )
    
    # Agent Service
    agent_service_url: str = Field(
        default="http://localhost:8006",
        alias="AGENT_SERVICE_URL",
    )
    
    # Historical Data
    data_dir: str = Field(default="/data/historical", alias="DATA_DIR")
    cache_historical_data: bool = Field(default=True, alias="CACHE_HISTORICAL_DATA")
    max_cache_size_gb: float = Field(default=10.0, alias="MAX_CACHE_SIZE_GB")
    
    # Backtesting Engine
    default_initial_capital: float = Field(default=100000.0, alias="DEFAULT_INITIAL_CAPITAL")
    default_commission_rate: float = Field(default=0.001, alias="DEFAULT_COMMISSION_RATE")  # 0.1%
    default_slippage_rate: float = Field(default=0.0005, alias="DEFAULT_SLIPPAGE_RATE")  # 0.05%
    max_concurrent_backtests: int = Field(default=10, alias="MAX_CONCURRENT_BACKTESTS")
    backtest_timeout_seconds: int = Field(default=3600, alias="BACKTEST_TIMEOUT_SECONDS")
    
    # Performance Calculation
    risk_free_rate: float = Field(default=0.05, alias="RISK_FREE_RATE")  # 5% annual
    trading_days_per_year: int = Field(default=365, alias="TRADING_DAYS_PER_YEAR")  # Crypto 24/7
    
    # Data Providers
    supported_exchanges: List[str] = Field(
        default=["binance", "coinbase", "jupiter", "raydium"],
        alias="SUPPORTED_EXCHANGES",
    )
    supported_timeframes: List[str] = Field(
        default=["1m", "5m", "15m", "1h", "4h", "1d", "1w"],
        alias="SUPPORTED_TIMEFRAMES",
    )
    
    # Results Storage
    results_retention_days: int = Field(default=90, alias="RESULTS_RETENTION_DAYS")
    max_results_per_user: int = Field(default=100, alias="MAX_RESULTS_PER_USER")
    
    # Optimization
    max_optimization_iterations: int = Field(default=1000, alias="MAX_OPTIMIZATION_ITERATIONS")
    optimization_timeout_seconds: int = Field(default=7200, alias="OPTIMIZATION_TIMEOUT_SECONDS")
    
    # Monte Carlo Simulation
    monte_carlo_runs: int = Field(default=1000, alias="MONTE_CARLO_RUNS")
    
    # Metrics
    metrics_enabled: bool = Field(default=True, alias="METRICS_ENABLED")
    metrics_port: int = Field(default=9109, alias="METRICS_PORT")
    
    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()
