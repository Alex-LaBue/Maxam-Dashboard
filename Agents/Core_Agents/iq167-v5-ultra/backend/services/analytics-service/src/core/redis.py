"""
Redis client for caching analytics data.
"""
import json
import logging
from typing import Any, Dict, List, Optional
from datetime import datetime, timedelta

import redis.asyncio as redis

from src.core.config import settings

logger = logging.getLogger(__name__)


class RedisClient:
    """Async Redis client for analytics caching."""
    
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
        ttl = ttl or settings.cache_ttl_seconds
        return await self.client.setex(self._key(key), ttl, value)
    
    async def delete(self, key: str) -> bool:
        """Delete key."""
        return await self.client.delete(self._key(key)) > 0
    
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
        return await self.set(key, json.dumps(value, default=str), ttl)
    
    # Dashboard Cache
    async def cache_dashboard(
        self,
        user_id: str,
        dashboard_type: str,
        data: Dict,
    ) -> bool:
        """Cache dashboard data."""
        key = f"dashboard:{user_id}:{dashboard_type}"
        return await self.set_json(key, data, settings.cache_dashboard_ttl)
    
    async def get_dashboard(
        self,
        user_id: str,
        dashboard_type: str,
    ) -> Optional[Dict]:
        """Get cached dashboard data."""
        key = f"dashboard:{user_id}:{dashboard_type}"
        return await self.get_json(key)
    
    async def invalidate_dashboard(self, user_id: str) -> int:
        """Invalidate all dashboards for user."""
        pattern = self._key(f"dashboard:{user_id}:*")
        keys = []
        async for key in self.client.scan_iter(pattern):
            keys.append(key)
        if keys:
            return await self.client.delete(*keys)
        return 0
    
    # Performance Metrics Cache
    async def cache_performance(
        self,
        user_id: str,
        period: str,
        metrics: Dict,
        ttl: int = 300,
    ) -> bool:
        """Cache performance metrics."""
        key = f"performance:{user_id}:{period}"
        return await self.set_json(key, metrics, ttl)
    
    async def get_performance(
        self,
        user_id: str,
        period: str,
    ) -> Optional[Dict]:
        """Get cached performance metrics."""
        key = f"performance:{user_id}:{period}"
        return await self.get_json(key)
    
    # Aggregation State
    async def set_aggregation_state(
        self,
        aggregation_type: str,
        state: Dict,
    ) -> bool:
        """Store aggregation processing state."""
        key = f"aggregation:{aggregation_type}:state"
        return await self.set_json(key, state, ttl=86400)
    
    async def get_aggregation_state(
        self,
        aggregation_type: str,
    ) -> Optional[Dict]:
        """Get aggregation processing state."""
        key = f"aggregation:{aggregation_type}:state"
        return await self.get_json(key)
    
    # Real-time Stats
    async def update_realtime_stats(
        self,
        user_id: str,
        stats: Dict,
    ) -> bool:
        """Update real-time statistics."""
        key = f"realtime:{user_id}"
        return await self.set_json(key, stats, ttl=60)
    
    async def get_realtime_stats(self, user_id: str) -> Optional[Dict]:
        """Get real-time statistics."""
        key = f"realtime:{user_id}"
        return await self.get_json(key)
    
    # Leaderboard
    async def update_leaderboard(
        self,
        period: str,
        user_id: str,
        score: float,
    ) -> bool:
        """Update leaderboard score."""
        key = f"leaderboard:{period}"
        return await self.client.zadd(self._key(key), {user_id: score}) > 0
    
    async def get_leaderboard(
        self,
        period: str,
        limit: int = 100,
    ) -> List[Dict]:
        """Get leaderboard rankings."""
        key = f"leaderboard:{period}"
        results = await self.client.zrevrange(
            self._key(key),
            0,
            limit - 1,
            withscores=True,
        )
        return [
            {"user_id": user_id, "score": score, "rank": i + 1}
            for i, (user_id, score) in enumerate(results)
        ]
    
    # Report Queue
    async def queue_report(self, report_id: str, config: Dict) -> bool:
        """Queue report for generation."""
        await self.set_json(f"report:{report_id}", config, ttl=86400)
        return await self.client.lpush(self._key("queue:reports"), report_id) > 0
    
    async def dequeue_report(self) -> Optional[str]:
        """Get next report from queue."""
        result = await self.client.brpop(self._key("queue:reports"), timeout=1)
        if result:
            return result[1]
        return None


# Global instance
redis_client = RedisClient()
