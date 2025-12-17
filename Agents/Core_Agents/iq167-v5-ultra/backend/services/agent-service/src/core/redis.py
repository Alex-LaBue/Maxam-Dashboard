"""
Redis Module

Async Redis connection for caching and pub/sub.
"""

from typing import Any, Optional

import redis.asyncio as redis
from redis.asyncio import ConnectionPool, Redis

from src.core.config import settings

# Global Redis client
_redis_pool: Optional[ConnectionPool] = None
_redis_client: Optional[Redis] = None


async def init_redis() -> None:
    """Initialize Redis connection."""
    global _redis_pool, _redis_client
    
    _redis_pool = ConnectionPool.from_url(
        settings.redis_url,
        max_connections=settings.redis_pool_size,
        decode_responses=True,
    )
    
    _redis_client = Redis(connection_pool=_redis_pool)
    
    # Test connection
    await _redis_client.ping()


async def close_redis() -> None:
    """Close Redis connection."""
    global _redis_pool, _redis_client
    
    if _redis_client:
        await _redis_client.close()
        _redis_client = None
    
    if _redis_pool:
        await _redis_pool.disconnect()
        _redis_pool = None


def get_redis() -> Redis:
    """Get Redis client."""
    if _redis_client is None:
        raise RuntimeError("Redis not initialized")
    return _redis_client


class RedisCache:
    """Redis cache helper."""
    
    def __init__(self, prefix: str = "agent"):
        self.prefix = prefix
        self.client = get_redis()
    
    def _key(self, key: str) -> str:
        return f"{self.prefix}:{key}"
    
    async def get(self, key: str) -> Optional[str]:
        """Get cached value."""
        return await self.client.get(self._key(key))
    
    async def set(self, key: str, value: Any, ttl: int = 300) -> None:
        """Set cached value with TTL."""
        await self.client.set(self._key(key), str(value), ex=ttl)
    
    async def delete(self, key: str) -> None:
        """Delete cached value."""
        await self.client.delete(self._key(key))
    
    async def get_json(self, key: str) -> Optional[dict]:
        """Get cached JSON value."""
        import json
        value = await self.get(key)
        if value:
            return json.loads(value)
        return None
    
    async def set_json(self, key: str, value: dict, ttl: int = 300) -> None:
        """Set cached JSON value."""
        import json
        await self.set(key, json.dumps(value), ttl)
    
    async def publish(self, channel: str, message: str) -> None:
        """Publish message to channel."""
        await self.client.publish(f"{self.prefix}:{channel}", message)
    
    async def subscribe(self, channel: str):
        """Subscribe to channel."""
        pubsub = self.client.pubsub()
        await pubsub.subscribe(f"{self.prefix}:{channel}")
        return pubsub
