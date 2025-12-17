"""
Portfolio Service Configuration

Environment-based configuration management.
"""

from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    model_config = SettingsConfigDict(
        env_prefix="PORTFOLIO_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )
    
    # Server Configuration
    host: str = "0.0.0.0"
    port: int = 8007
    workers: int = 4
    debug: bool = False
    
    # Database Configuration
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/iq167_portfolio"
    database_pool_size: int = 20
    database_max_overflow: int = 10
    
    # Redis Configuration
    redis_url: str = "redis://localhost:6379/4"
    redis_pool_size: int = 10
    
    # Kafka Configuration
    kafka_brokers: str = "localhost:9092"
    kafka_group_id: str = "portfolio-service"
    kafka_portfolio_topic: str = "portfolio.events"
    kafka_position_topic: str = "portfolio.positions"
    kafka_trade_topic: str = "trading.executions"
    kafka_pnl_topic: str = "portfolio.pnl"
    
    # JWT Configuration
    jwt_secret: str = "your-secret-key-at-least-32-characters"
    jwt_algorithm: str = "HS256"
    jwt_expiration_minutes: int = 60
    
    # NAV Calculation
    nav_calculation_interval_seconds: int = 60
    nav_history_retention_days: int = 365
    
    # Position Management
    default_base_currency: str = "USD"
    max_positions_per_portfolio: int = 1000
    position_sync_interval_seconds: int = 30
    
    # P&L Configuration
    pnl_calculation_method: str = "fifo"  # fifo, lifo, average
    realized_pnl_tracking: bool = True
    unrealized_pnl_tracking: bool = True
    
    # Fee Configuration
    default_trading_fee_pct: float = 0.001  # 0.1%
    default_management_fee_pct: float = 0.02  # 2% annual
    default_performance_fee_pct: float = 0.20  # 20%
    
    # External Services
    market_data_service_url: str = "http://localhost:8004"
    trading_service_url: str = "http://localhost:8003"
    risk_service_url: str = "http://localhost:8006"
    
    # Monitoring
    metrics_enabled: bool = True
    metrics_port: int = 9107
    
    # CORS
    cors_origins: List[str] = ["*"]


settings = Settings()
