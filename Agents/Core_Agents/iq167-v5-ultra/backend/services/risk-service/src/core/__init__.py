"""Core module exports."""

from src.core.config import settings
from src.core.database import get_db, init_db, close_db
from src.core.redis import get_redis, init_redis, close_redis, RiskCache
from src.core.kafka import (
    get_kafka_producer,
    init_kafka,
    close_kafka,
    RiskEventPublisher,
)

__all__ = [
    "settings",
    "get_db",
    "init_db",
    "close_db",
    "get_redis",
    "init_redis",
    "close_redis",
    "RiskCache",
    "get_kafka_producer",
    "init_kafka",
    "close_kafka",
    "RiskEventPublisher",
]
