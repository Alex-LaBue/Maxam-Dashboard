"""
Redis Module

Async Redis client for caching and pub/sub.
"""

import json
from typing import Any, Optional

import redis.asyncio as redis
from redis.asyncio import ConnectionPool, Redis

from src.core.config import settings

# Global Redis client
_redis_client: Optional[Redis] = None
_redis_pool: Optional[ConnectionPool] = None


async def init_redis() -> None:
    """Initialize Redis connection."""
    global _redis_client, _redis_pool
    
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
    global _redis_client, _redis_pool
    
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


class RiskCache:
    """Risk-specific caching operations."""
    
    PREFIX = "risk:"
    
    def __init__(self, client: Optional[Redis] = None):
        self._client = client
    
    @property
    def client(self) -> Redis:
        return self._client or get_redis()
    
    def _key(self, key: str) -> str:
        return f"{self.PREFIX}{key}"
    
    async def get_var(self, portfolio_id: str) -> Optional[dict]:
        """Get cached VaR calculation."""
        data = await self.client.get(self._key(f"var:{portfolio_id}"))
        return json.loads(data) if data else None
    
    async def set_var(self, portfolio_id: str, var_data: dict, ttl: int = 300) -> None:
        """Cache VaR calculation."""
        await self.client.setex(
            self._key(f"var:{portfolio_id}"),
            ttl,
            json.dumps(var_data),
        )
    
    async def get_limits(self, portfolio_id: str) -> Optional[dict]:
        """Get cached risk limits."""
        data = await self.client.get(self._key(f"limits:{portfolio_id}"))
        return json.loads(data) if data else None
    
    async def set_limits(self, portfolio_id: str, limits: dict, ttl: int = 3600) -> None:
        """Cache risk limits."""
        await self.client.setex(
            self._key(f"limits:{portfolio_id}"),
            ttl,
            json.dumps(limits),
        )
    
    async def get_alerts(self, portfolio_id: str) -> list:
        """Get active alerts."""
        alerts = await self.client.lrange(self._key(f"alerts:{portfolio_id}"), 0, -1)
        return [json.loads(a) for a in alerts]
    
    async def add_alert(self, portfolio_id: str, alert: dict) -> None:
        """Add alert to list."""
        await self.client.lpush(
            self._key(f"alerts:{portfolio_id}"),
            json.dumps(alert),
        )
        # Keep only last 100 alerts
        await self.client.ltrim(self._key(f"alerts:{portfolio_id}"), 0, 99)
    
    async def publish_alert(self, channel: str, alert: dict) -> None:
        """Publish alert to channel."""
        await self.client.publish(channel, json.dumps(alert))
    
    async def get_correlation_matrix(self, portfolio_id: str) -> Optional[dict]:
        """Get cached correlation matrix."""
        data = await self.client.get(self._key(f"corr:{portfolio_id}"))
        return json.loads(data) if data else None
    
    async def set_correlation_matrix(
        self, portfolio_id: str, matrix: dict, ttl: int = 900
    ) -> None:
        """Cache correlation matrix."""
        await self.client.setex(
            self._key(f"corr:{portfolio_id}"),
            ttl,
            json.dumps(matrix),
        )
