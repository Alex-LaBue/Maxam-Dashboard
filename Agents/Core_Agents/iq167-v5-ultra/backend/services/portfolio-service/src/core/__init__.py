"""Core module exports."""

from src.core.config import settings
from src.core.database import (
    get_db,
    init_db,
    close_db,
    get_session_factory,
    Base,
    PortfolioModel,
    PositionModel,
    TransactionModel,
    TaxLotModel,
    NAVHistoryModel,
    PerformanceMetricsModel,
)
from src.core.redis import get_redis, init_redis, close_redis, PortfolioCache
from src.core.kafka import (
    get_kafka_producer,
    init_kafka,
    close_kafka,
    PortfolioEventPublisher,
)

__all__ = [
    "settings",
    "get_db",
    "init_db",
    "close_db",
    "get_session_factory",
    "Base",
    "PortfolioModel",
    "PositionModel",
    "TransactionModel",
    "TaxLotModel",
    "NAVHistoryModel",
    "PerformanceMetricsModel",
    "get_redis",
    "init_redis",
    "close_redis",
    "PortfolioCache",
    "get_kafka_producer",
    "init_kafka",
    "close_kafka",
    "PortfolioEventPublisher",
]
