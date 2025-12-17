"""
Kafka Module

Async Kafka producer and consumer for event streaming.
"""

import json
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer

from src.core.config import settings

# Global Kafka producer
_kafka_producer: Optional[AIOKafkaProducer] = None
_kafka_consumers: List[AIOKafkaConsumer] = []


async def init_kafka() -> None:
    """Initialize Kafka producer."""
    global _kafka_producer
    
    _kafka_producer = AIOKafkaProducer(
        bootstrap_servers=settings.kafka_brokers,
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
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


class RiskEventPublisher:
    """Publisher for risk-related events."""
    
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
            "source": "risk-service",
        }
        
        await self.producer.send_and_wait(
            topic or settings.kafka_risk_topic,
            value=event,
            key=key,
        )
    
    async def publish_alert(self, alert: Dict[str, Any]) -> None:
        """Publish risk alert."""
        await self.publish(
            event_type="risk.alert",
            data=alert,
            topic=settings.kafka_alert_topic,
            key=alert.get("portfolio_id"),
        )
    
    async def publish_var_update(
        self, portfolio_id: str, var_data: Dict[str, Any]
    ) -> None:
        """Publish VaR update."""
        await self.publish(
            event_type="risk.var_update",
            data=var_data,
            key=portfolio_id,
        )
    
    async def publish_limit_breach(
        self, portfolio_id: str, breach: Dict[str, Any]
    ) -> None:
        """Publish limit breach event."""
        await self.publish(
            event_type="risk.limit_breach",
            data=breach,
            topic=settings.kafka_alert_topic,
            key=portfolio_id,
        )
    
    async def publish_hedge_recommendation(
        self, portfolio_id: str, hedge: Dict[str, Any]
    ) -> None:
        """Publish hedging recommendation."""
        await self.publish(
            event_type="risk.hedge_recommendation",
            data=hedge,
            key=portfolio_id,
        )
