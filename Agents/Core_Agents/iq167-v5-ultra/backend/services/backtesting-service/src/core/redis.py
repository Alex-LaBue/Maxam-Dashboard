"""
Redis client for caching and job management.
"""
import json
import logging
from typing import Any, Dict, List, Optional
from datetime import timedelta

import redis.asyncio as redis

from src.core.config import settings

logger = logging.getLogger(__name__)


class RedisClient:
    """Async Redis client for backtesting service."""
    
    def __init__(self):
        self.client: Optional[redis.Redis] = None
        self.prefix = settings.redis_prefix
    
    async def connect(self):
        """Connect to Redis."""
        self.client = redis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
        logger.info("Connected to Redis")
    
    async def disconnect(self):
        """Disconnect from Redis."""
        if self.client:
            await self.client.close()
            logger.info("Disconnected from Redis")
    
    def _key(self, key: str) -> str:
        """Add prefix to key."""
        return f"{self.prefix}{key}"
    
    # Basic Operations
    async def get(self, key: str) -> Optional[str]:
        """Get value."""
        return await self.client.get(self._key(key))
    
    async def set(
        self,
        key: str,
        value: str,
        ttl: Optional[int] = None,
    ) -> bool:
        """Set value with optional TTL."""
        if ttl:
            return await self.client.setex(self._key(key), ttl, value)
        return await self.client.set(self._key(key), value)
    
    async def delete(self, key: str) -> bool:
        """Delete key."""
        return await self.client.delete(self._key(key)) > 0
    
    async def exists(self, key: str) -> bool:
        """Check if key exists."""
        return await self.client.exists(self._key(key)) > 0
    
    # JSON Operations
    async def get_json(self, key: str) -> Optional[Dict]:
        """Get JSON value."""
        data = await self.get(key)
        if data:
            return json.loads(data)
        return None
    
    async def set_json(
        self,
        key: str,
        value: Dict,
        ttl: Optional[int] = None,
    ) -> bool:
        """Set JSON value."""
        return await self.set(key, json.dumps(value), ttl)
    
    # Backtest Job Management
    async def enqueue_backtest(self, backtest_id: str, config: Dict) -> bool:
        """Add backtest to queue."""
        await self.set_json(f"job:{backtest_id}", config, ttl=86400)
        return await self.client.lpush(self._key("queue:backtests"), backtest_id) > 0
    
    async def dequeue_backtest(self) -> Optional[str]:
        """Get next backtest from queue."""
        result = await self.client.brpop(self._key("queue:backtests"), timeout=1)
        if result:
            return result[1]
        return None
    
    async def get_backtest_config(self, backtest_id: str) -> Optional[Dict]:
        """Get backtest configuration."""
        return await self.get_json(f"job:{backtest_id}")
    
    async def get_queue_length(self) -> int:
        """Get number of pending backtests."""
        return await self.client.llen(self._key("queue:backtests"))
    
    # Backtest Progress
    async def set_progress(
        self,
        backtest_id: str,
        progress: float,
        status: str,
        message: str = "",
    ) -> bool:
        """Set backtest progress."""
        return await self.set_json(
            f"progress:{backtest_id}",
            {
                "progress": progress,
                "status": status,
                "message": message,
            },
            ttl=86400,
        )
    
    async def get_progress(self, backtest_id: str) -> Optional[Dict]:
        """Get backtest progress."""
        return await self.get_json(f"progress:{backtest_id}")
    
    # Running Backtests Tracking
    async def add_running_backtest(self, backtest_id: str) -> bool:
        """Track running backtest."""
        return await self.client.sadd(self._key("running"), backtest_id) > 0
    
    async def remove_running_backtest(self, backtest_id: str) -> bool:
        """Remove from running set."""
        return await self.client.srem(self._key("running"), backtest_id) > 0
    
    async def get_running_count(self) -> int:
        """Get number of running backtests."""
        return await self.client.scard(self._key("running"))
    
    async def is_running(self, backtest_id: str) -> bool:
        """Check if backtest is running."""
        return await self.client.sismember(self._key("running"), backtest_id)
    
    # Historical Data Cache
    async def cache_ohlcv(
        self,
        symbol: str,
        exchange: str,
        timeframe: str,
        data: List[Dict],
        ttl: int = 3600,
    ) -> bool:
        """Cache OHLCV data."""
        key = f"ohlcv:{exchange}:{symbol}:{timeframe}"
        return await self.set_json(key, data, ttl)
    
    async def get_cached_ohlcv(
        self,
        symbol: str,
        exchange: str,
        timeframe: str,
    ) -> Optional[List[Dict]]:
        """Get cached OHLCV data."""
        key = f"ohlcv:{exchange}:{symbol}:{timeframe}"
        return await self.get_json(key)
    
    # Results Cache
    async def cache_results(
        self,
        backtest_id: str,
        results: Dict,
        ttl: int = 86400,
    ) -> bool:
        """Cache backtest results."""
        return await self.set_json(f"results:{backtest_id}", results, ttl)
    
    async def get_cached_results(self, backtest_id: str) -> Optional[Dict]:
        """Get cached results."""
        return await self.get_json(f"results:{backtest_id}")
    
    # Pub/Sub for Progress Updates
    async def publish_progress(self, backtest_id: str, data: Dict) -> int:
        """Publish progress update."""
        return await self.client.publish(
            self._key(f"progress:{backtest_id}"),
            json.dumps(data),
        )
    
    async def subscribe_progress(self, backtest_id: str):
        """Subscribe to progress updates."""
        pubsub = self.client.pubsub()
        await pubsub.subscribe(self._key(f"progress:{backtest_id}"))
        return pubsub


# Global instance
redis_client = RedisClient()
