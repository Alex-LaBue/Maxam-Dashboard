"""
Kafka consumer for notification events.
"""
import asyncio
import json
import logging
from typing import Any, Callable, Dict, List, Optional

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from aiokafka.errors import KafkaError

from src.core.config import settings

logger = logging.getLogger(__name__)


class KafkaClient:
    """Async Kafka client for consuming and producing messages."""
    
    def __init__(self):
        self._consumer: Optional[AIOKafkaConsumer] = None
        self._producer: Optional[AIOKafkaProducer] = None
        self._handlers: Dict[str, List[Callable]] = {}
        self._running = False
    
    async def start_consumer(self) -> None:
        """Start Kafka consumer."""
        self._consumer = AIOKafkaConsumer(
            *settings.kafka_topics_list,
            bootstrap_servers=settings.kafka_bootstrap_servers,
            group_id=settings.kafka_consumer_group,
            auto_offset_reset="latest",
            enable_auto_commit=True,
            value_deserializer=lambda m: json.loads(m.decode("utf-8")),
        )
        await self._consumer.start()
        logger.info(
            f"Kafka consumer started, subscribed to: {settings.kafka_topics_list}"
        )
    
    async def start_producer(self) -> None:
        """Start Kafka producer."""
        self._producer = AIOKafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap_servers,
            value_serializer=lambda m: json.dumps(m).encode("utf-8"),
        )
        await self._producer.start()
        logger.info("Kafka producer started")
    
    async def stop(self) -> None:
        """Stop Kafka consumer and producer."""
        self._running = False
        if self._consumer:
            await self._consumer.stop()
            logger.info("Kafka consumer stopped")
        if self._producer:
            await self._producer.stop()
            logger.info("Kafka producer stopped")
    
    def register_handler(
        self,
        topic: str,
        handler: Callable[[Dict[str, Any]], Any]
    ) -> None:
        """Register a handler for a topic."""
        if topic not in self._handlers:
            self._handlers[topic] = []
        self._handlers[topic].append(handler)
        logger.debug(f"Registered handler for topic: {topic}")
    
    async def consume(self) -> None:
        """Start consuming messages."""
        if not self._consumer:
            raise RuntimeError("Consumer not started")
        
        self._running = True
        logger.info("Starting message consumption loop")
        
        try:
            async for message in self._consumer:
                if not self._running:
                    break
                
                topic = message.topic
                value = message.value
                
                logger.debug(
                    f"Received message from {topic}: {value.get('type', 'unknown')}"
                )
                
                # Call registered handlers
                handlers = self._handlers.get(topic, [])
                for handler in handlers:
                    try:
                        result = handler(value)
                        if asyncio.iscoroutine(result):
                            await result
                    except Exception as e:
                        logger.error(
                            f"Error in handler for {topic}: {e}",
                            exc_info=True
                        )
        except KafkaError as e:
            logger.error(f"Kafka consumer error: {e}")
            raise
    
    async def produce(
        self,
        topic: str,
        message: Dict[str, Any],
        key: Optional[str] = None
    ) -> None:
        """Produce a message to a topic."""
        if not self._producer:
            raise RuntimeError("Producer not started")
        
        try:
            key_bytes = key.encode("utf-8") if key else None
            await self._producer.send_and_wait(topic, message, key=key_bytes)
            logger.debug(f"Produced message to {topic}")
        except KafkaError as e:
            logger.error(f"Error producing message to {topic}: {e}")
            raise
    
    async def produce_notification_result(
        self,
        notification_id: str,
        status: str,
        channel: str,
        error: Optional[str] = None
    ) -> None:
        """Produce notification result event."""
        await self.produce(
            "notification-results",
            {
                "notification_id": notification_id,
                "status": status,
                "channel": channel,
                "error": error,
            }
        )


# Global Kafka client instance
kafka_client = KafkaClient()


async def get_kafka() -> KafkaClient:
    """Dependency to get Kafka client."""
    return kafka_client
