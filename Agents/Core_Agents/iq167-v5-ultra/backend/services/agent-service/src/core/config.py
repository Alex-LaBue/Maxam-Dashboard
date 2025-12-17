"""
Configuration Module

Application settings loaded from environment variables.
"""

from functools import lru_cache
from typing import List, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        env_prefix="AGENT_",
    )
    
    # Server
    host: str = "0.0.0.0"
    port: int = 8005
    workers: int = 4
    debug: bool = False
    
    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/iq167_agents"
    database_pool_size: int = 20
    database_max_overflow: int = 10
    
    # Redis
    redis_url: str = "redis://localhost:6379/2"
    redis_pool_size: int = 10
    
    # Kafka
    kafka_brokers: str = "localhost:9092"
    kafka_group_id: str = "agent-service"
    kafka_signal_topic: str = "agent.signals"
    kafka_decision_topic: str = "agent.decisions"
    kafka_event_topic: str = "agent.events"
    
    # JWT
    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    jwt_expiration_minutes: int = 60
    
    # AI Providers
    anthropic_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    
    # Agent Configuration
    agent_cycle_interval_secs: int = 60
    agent_confidence_threshold: float = 0.6
    agent_consensus_required: int = 4  # Out of 6 agents
    
    # Sentiment Agent
    sentiment_twitter_bearer_token: Optional[str] = None
    sentiment_reddit_client_id: Optional[str] = None
    sentiment_reddit_client_secret: Optional[str] = None
    sentiment_discord_webhook: Optional[str] = None
    
    # Fundamental Agent
    fundamental_defillama_api: str = "https://api.llama.fi"
    fundamental_dune_api_key: Optional[str] = None
    fundamental_messari_api_key: Optional[str] = None
    
    # Technical Agent
    technical_lookback_periods: int = 200
    technical_timeframes: List[str] = ["1m", "5m", "15m", "1h", "4h", "1d"]
    
    # Liquidity Agent
    liquidity_min_depth_usd: float = 10000.0
    liquidity_max_slippage_bps: int = 100
    
    # Portfolio Agent
    portfolio_max_position_pct: float = 0.15
    portfolio_max_concentration_pct: float = 0.25
    portfolio_rebalance_threshold_pct: float = 0.03
    
    # Risk Agent
    risk_max_var_pct: float = 0.05
    risk_max_drawdown_pct: float = 0.15
    risk_max_leverage: float = 3.0
    
    # External Services
    market_data_service_url: str = "http://localhost:8004"
    trading_service_url: str = "http://localhost:8003"
    
    # CORS
    cors_origins: List[str] = ["*"]
    
    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v
    
    @field_validator("technical_timeframes", mode="before")
    @classmethod
    def parse_timeframes(cls, v):
        if isinstance(v, str):
            return [tf.strip() for tf in v.split(",")]
        return v


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
