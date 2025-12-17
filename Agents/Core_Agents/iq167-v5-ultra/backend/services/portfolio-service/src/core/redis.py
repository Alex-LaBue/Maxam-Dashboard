"""
Redis Module

Async Redis client for caching and pub/sub.
"""

import json
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

import redis.asyncio as redis
from redis.asyncio import ConnectionPool, Redis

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


class PortfolioCache:
    """Portfolio-specific caching operations."""
    
    PREFIX = "portfolio:"
    
    def __init__(self, client: Optional[Redis] = None):
        self._client = client
    
    @property
    def client(self) -> Redis:
        return self._client or get_redis()
    
    def _key(self, key: str) -> str:
        return f"{self.PREFIX}{key}"
    
    async def get_portfolio(self, portfolio_id: str) -> Optional[dict]:
        """Get cached portfolio."""
        data = await self.client.get(self._key(f"data:{portfolio_id}"))
        return json.loads(data) if data else None
    
    async def set_portfolio(self, portfolio_id: str, data: dict, ttl: int = 300) -> None:
        """Cache portfolio data."""
        await self.client.setex(
            self._key(f"data:{portfolio_id}"),
            ttl,
            json.dumps(data, cls=PortfolioJSONEncoder),
        )
    
    async def invalidate_portfolio(self, portfolio_id: str) -> None:
        """Invalidate portfolio cache."""
        await self.client.delete(self._key(f"data:{portfolio_id}"))
        await self.client.delete(self._key(f"positions:{portfolio_id}"))
        await self.client.delete(self._key(f"nav:{portfolio_id}"))
    
    async def get_positions(self, portfolio_id: str) -> Optional[List[dict]]:
        """Get cached positions."""
        data = await self.client.get(self._key(f"positions:{portfolio_id}"))
        return json.loads(data) if data else None
    
    async def set_positions(self, portfolio_id: str, positions: List[dict], ttl: int = 60) -> None:
        """Cache positions."""
        await self.client.setex(
            self._key(f"positions:{portfolio_id}"),
            ttl,
            json.dumps(positions, cls=PortfolioJSONEncoder),
        )
    
    async def get_nav(self, portfolio_id: str) -> Optional[dict]:
        """Get cached NAV."""
        data = await self.client.get(self._key(f"nav:{portfolio_id}"))
        return json.loads(data) if data else None
    
    async def set_nav(self, portfolio_id: str, nav_data: dict, ttl: int = 60) -> None:
        """Cache NAV."""
        await self.client.setex(
            self._key(f"nav:{portfolio_id}"),
            ttl,
            json.dumps(nav_data, cls=PortfolioJSONEncoder),
        )
    
    async def get_price(self, symbol: str) -> Optional[float]:
        """Get cached price."""
        data = await self.client.get(self._key(f"price:{symbol}"))
        return float(data) if data else None
    
    async def set_price(self, symbol: str, price: float, ttl: int = 30) -> None:
        """Cache price."""
        await self.client.setex(
            self._key(f"price:{symbol}"),
            ttl,
            str(price),
        )
    
    async def set_prices_bulk(self, prices: Dict[str, float], ttl: int = 30) -> None:
        """Cache multiple prices."""
        pipe = self.client.pipeline()
        for symbol, price in prices.items():
            pipe.setex(self._key(f"price:{symbol}"), ttl, str(price))
        await pipe.execute()
    
    async def get_pnl(self, portfolio_id: str) -> Optional[dict]:
        """Get cached P&L."""
        data = await self.client.get(self._key(f"pnl:{portfolio_id}"))
        return json.loads(data) if data else None
    
    async def set_pnl(self, portfolio_id: str, pnl_data: dict, ttl: int = 60) -> None:
        """Cache P&L."""
        await self.client.setex(
            self._key(f"pnl:{portfolio_id}"),
            ttl,
            json.dumps(pnl_data, cls=PortfolioJSONEncoder),
        )
    
    async def publish_update(self, channel: str, data: dict) -> None:
        """Publish update to channel."""
        await self.client.publish(channel, json.dumps(data, cls=PortfolioJSONEncoder))
