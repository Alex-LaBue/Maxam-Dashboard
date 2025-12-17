"""
Risk Service Configuration

Environment-based configuration management.
"""

from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    model_config = SettingsConfigDict(
        env_prefix="RISK_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )
    
    # Server Configuration
    host: str = "0.0.0.0"
    port: int = 8006
    workers: int = 4
    debug: bool = False
    
    # Database Configuration
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/iq167_risk"
    database_pool_size: int = 20
    database_max_overflow: int = 10
    
    # Redis Configuration
    redis_url: str = "redis://localhost:6379/3"
    redis_pool_size: int = 10
    
    # Kafka Configuration
    kafka_brokers: str = "localhost:9092"
    kafka_group_id: str = "risk-service"
    kafka_risk_topic: str = "risk.events"
    kafka_alert_topic: str = "risk.alerts"
    kafka_position_topic: str = "portfolio.positions"
    
    # JWT Configuration
    jwt_secret: str = "your-secret-key-at-least-32-characters"
    jwt_algorithm: str = "HS256"
    jwt_expiration_minutes: int = 60
    
    # Risk Limits Configuration
    max_portfolio_var_pct: float = 0.05  # 5% max VaR
    max_portfolio_cvar_pct: float = 0.08  # 8% max CVaR
    max_drawdown_pct: float = 0.15  # 15% max drawdown
    max_leverage: float = 3.0  # 3x max leverage
    max_single_position_pct: float = 0.15  # 15% max single position
    max_sector_concentration_pct: float = 0.40  # 40% max sector
    max_counterparty_exposure_pct: float = 0.25  # 25% max per counterparty
    
    # VaR Configuration
    var_confidence_level: float = 0.95  # 95% confidence
    var_holding_period_days: int = 1  # 1-day VaR
    var_lookback_days: int = 252  # 1 year of data
    var_monte_carlo_simulations: int = 10000
    
    # Alert Configuration
    alert_var_threshold_pct: float = 0.80  # Alert at 80% of limit
    alert_drawdown_threshold_pct: float = 0.70  # Alert at 70% of limit
    alert_leverage_threshold_pct: float = 0.80  # Alert at 80% of limit
    
    # Hedging Configuration
    hedging_enabled: bool = True
    hedging_threshold_var_pct: float = 0.04  # Hedge when VaR > 4%
    hedging_target_var_pct: float = 0.03  # Target 3% VaR after hedge
    
    # Stress Testing
    stress_test_enabled: bool = True
    stress_test_scenarios: List[str] = [
        "market_crash_2008",
        "covid_crash_2020",
        "crypto_winter_2022",
        "flash_crash",
        "rate_shock",
    ]
    
    # External Services
    portfolio_service_url: str = "http://localhost:8007"
    market_data_service_url: str = "http://localhost:8004"
    trading_service_url: str = "http://localhost:8003"
    
    # Monitoring
    metrics_enabled: bool = True
    metrics_port: int = 9106
    
    # CORS
    cors_origins: List[str] = ["*"]


settings = Settings()
