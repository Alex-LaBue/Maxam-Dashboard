"""
Core module for notification service.
"""
from src.core.config import settings
from src.core.database import Base, get_session, get_db_session, init_db, close_db
from src.core.redis import redis_client, get_redis, RedisClient
from src.core.kafka import kafka_client, get_kafka, KafkaClient

__all__ = [
    "settings",
    "Base",
    "get_session",
    "get_db_session",
    "init_db",
    "close_db",
    "redis_client",
    "get_redis",
    "RedisClient",
    "kafka_client",
    "get_kafka",
    "KafkaClient",
]
