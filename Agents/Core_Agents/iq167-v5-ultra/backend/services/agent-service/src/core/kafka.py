"""
Kafka Module

Async Kafka producer and consumer for event streaming.
"""

import json
from typing import Any, Callable, Optional

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
import structlog

from src.core.config import settings

logger = structlog.get_logger(__name__)

# Global Kafka clients
_producer: Optional[AIOKafkaProducer] = None
_consumers: dict[str, AIOKafkaConsumer] = {}


async def init_kafka() -> None:
    """Initialize Kafka producer."""
    global _producer
    
    _producer = AIOKafkaProducer(
        bootstrap_servers=settings.kafka_brokers,
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        key_serializer=lambda k: k.encode("utf-8") if k else None,
        acks="all",
        enable_idempotence=True,
    )
    
    await _producer.start()
    logger.info("Kafka producer started", brokers=settings.kafka_brokers)


async def close_kafka() -> None:
    """Close Kafka connections."""
    global _producer, _consumers
    
    if _producer:
        await _producer.stop()
        _producer = None
    
    for consumer in _consumers.values():
        await consumer.stop()
    _consumers.clear()
    
    logger.info("Kafka connections closed")


def get_kafka_producer() -> AIOKafkaProducer:
    """Get Kafka producer."""
    if _producer is None:
        raise RuntimeError("Kafka producer not initialized")
    return _producer


async def create_consumer(
    topic: str,
    group_id: Optional[str] = None,
) -> AIOKafkaConsumer:
    """Create a Kafka consumer for a topic."""
    consumer = AIOKafkaConsumer(
        topic,
        bootstrap_servers=settings.kafka_brokers,
        group_id=group_id or settings.kafka_group_id,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        key_deserializer=lambda k: k.decode("utf-8") if k else None,
        auto_offset_reset="latest",
        enable_auto_commit=True,
    )
    
    await consumer.start()
    _consumers[topic] = consumer
    
    logger.info("Kafka consumer created", topic=topic, group_id=group_id)
    return consumer


class KafkaEventPublisher:
    """Helper class for publishing events to Kafka."""
    
    def __init__(self, default_topic: Optional[str] = None):
        self.default_topic = default_topic
    
    async def publish(
        self,
        event_type: str,
        data: dict[str, Any],
        topic: Optional[str] = None,
        key: Optional[str] = None,
    ) -> None:
        """Publish an event to Kafka."""
        producer = get_kafka_producer()
        target_topic = topic or self.default_topic
        
        if not target_topic:
            raise ValueError("No topic specified")
        
        event = {
            "type": event_type,
            "data": data,
            "timestamp": __import__("datetime").datetime.utcnow().isoformat(),
            "source": "agent-service",
        }
        
        await producer.send_and_wait(target_topic, value=event, key=key)
        
        logger.debug(
            "Event published",
            topic=target_topic,
            event_type=event_type,
            key=key,
        )
    
    async def publish_signal(self, signal: dict[str, Any]) -> None:
        """Publish a trading signal."""
        await self.publish(
            event_type="signal",
            data=signal,
            topic=settings.kafka_signal_topic,
            key=signal.get("symbol"),
        )
    
    async def publish_decision(self, decision: dict[str, Any]) -> None:
        """Publish a trading decision."""
        await self.publish(
            event_type="decision",
            data=decision,
            topic=settings.kafka_decision_topic,
            key=decision.get("symbol"),
        )
    
    async def publish_agent_event(
        self,
        agent_id: str,
        event_type: str,
        data: dict[str, Any],
    ) -> None:
        """Publish an agent event."""
        await self.publish(
            event_type=f"agent.{event_type}",
            data={"agent_id": agent_id, **data},
            topic=settings.kafka_event_topic,
            key=agent_id,
        )
