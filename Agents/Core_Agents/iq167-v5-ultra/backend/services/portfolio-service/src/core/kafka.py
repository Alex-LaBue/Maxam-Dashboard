"""
Kafka Module

Async Kafka producer and consumer for event streaming.
"""

import json
from datetime import datetime
from decimal import Decimal
from typing import Any, Callable, Dict, List, Optional
from uuid import UUID

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer

from src.core.config import settings


class PortfolioJSONEncoder(json.JSONEncoder):
    """Custom JSON encoder."""
    
    def default(self, obj: Any) -> Any:
        if isinstance(obj, datetime):
            return obj.isoformat()
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, UUID):
            return str(obj)
        if hasattr(obj, "model_dump"):
            return obj.model_dump(mode="json")
        return super().default(obj)


# Global Kafka producer
_kafka_producer: Optional[AIOKafkaProducer] = None
_kafka_consumers: List[AIOKafkaConsumer] = []


async def init_kafka() -> None:
    """Initialize Kafka producer."""
    global _kafka_producer
    
    _kafka_producer = AIOKafkaProducer(
        bootstrap_servers=settings.kafka_brokers,
        value_serializer=lambda v: json.dumps(v, cls=PortfolioJSONEncoder).encode("utf-8"),
        key_serializer=lambda k: k.encode("utf-8") if k else None,
        acks="all",
        enable_idempotence=True,
    )
    
    await _kafka_producer.start()


async def close_kafka() -> None:
    """Close Kafka connections."""
    global _kafka_producer, _kafka_consumers
    
    if _kafka_producer:
        await _kafka_producer.stop()
        _kafka_producer = None
    
    for consumer in _kafka_consumers:
        await consumer.stop()
    _kafka_consumers.clear()


def get_kafka_producer() -> AIOKafkaProducer:
    """Get Kafka producer."""
    if _kafka_producer is None:
        raise RuntimeError("Kafka not initialized")
    return _kafka_producer


async def create_consumer(
    topic: str,
    group_id: Optional[str] = None,
) -> AIOKafkaConsumer:
    """Create and start a Kafka consumer."""
    consumer = AIOKafkaConsumer(
        topic,
        bootstrap_servers=settings.kafka_brokers,
        group_id=group_id or settings.kafka_group_id,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        auto_offset_reset="latest",
    )
    
    await consumer.start()
    _kafka_consumers.append(consumer)
    
    return consumer


class PortfolioEventPublisher:
    """Publisher for portfolio-related events."""
    
    def __init__(self, producer: Optional[AIOKafkaProducer] = None):
        self._producer = producer
    
    @property
    def producer(self) -> AIOKafkaProducer:
        return self._producer or get_kafka_producer()
    
    async def publish(
        self,
        event_type: str,
        data: Dict[str, Any],
        topic: Optional[str] = None,
        key: Optional[str] = None,
    ) -> None:
        """Publish event to Kafka."""
        event = {
            "type": event_type,
            "data": data,
            "timestamp": datetime.utcnow().isoformat(),
            "source": "portfolio-service",
        }
        
        await self.producer.send_and_wait(
            topic or settings.kafka_portfolio_topic,
            value=event,
            key=key,
        )
    
    async def publish_position_update(
        self, portfolio_id: str, position: Dict[str, Any]
    ) -> None:
        """Publish position update event."""
        await self.publish(
            event_type="portfolio.position_update",
            data=position,
            topic=settings.kafka_position_topic,
            key=portfolio_id,
        )
    
    async def publish_nav_update(
        self, portfolio_id: str, nav_data: Dict[str, Any]
    ) -> None:
        """Publish NAV update event."""
        await self.publish(
            event_type="portfolio.nav_update",
            data=nav_data,
            key=portfolio_id,
        )
    
    async def publish_pnl_update(
        self, portfolio_id: str, pnl_data: Dict[str, Any]
    ) -> None:
        """Publish P&L update event."""
        await self.publish(
            event_type="portfolio.pnl_update",
            data=pnl_data,
            topic=settings.kafka_pnl_topic,
            key=portfolio_id,
        )
    
    async def publish_transaction(
        self, portfolio_id: str, transaction: Dict[str, Any]
    ) -> None:
        """Publish transaction event."""
        await self.publish(
            event_type="portfolio.transaction",
            data=transaction,
            key=portfolio_id,
        )
    
    async def publish_portfolio_created(
        self, portfolio_id: str, portfolio: Dict[str, Any]
    ) -> None:
        """Publish portfolio created event."""
        await self.publish(
            event_type="portfolio.created",
            data=portfolio,
            key=portfolio_id,
        )
