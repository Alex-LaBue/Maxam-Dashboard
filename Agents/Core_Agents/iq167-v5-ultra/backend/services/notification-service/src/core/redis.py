"""
Redis client for caching, rate limiting, and pub/sub.
"""
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import redis.asyncio as redis

from src.core.config import settings

logger = logging.getLogger(__name__)


class RedisClient:
    """Async Redis client wrapper."""
    
    def __init__(self):
        self._client: Optional[redis.Redis] = None
        self._pubsub: Optional[redis.client.PubSub] = None
    
    async def connect(self) -> None:
        """Connect to Redis."""
        self._client = redis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
        self._pubsub = self._client.pubsub()
        logger.info(f"Connected to Redis: {settings.redis_url}")
    
    async def disconnect(self) -> None:
        """Disconnect from Redis."""
        if self._pubsub:
            await self._pubsub.close()
        if self._client:
            await self._client.close()
        logger.info("Disconnected from Redis")
    
    @property
    def client(self) -> redis.Redis:
        """Get Redis client."""
        if not self._client:
            raise RuntimeError("Redis client not connected")
        return self._client
    
    def _key(self, key: str) -> str:
        """Generate prefixed key."""
        return f"{settings.redis_prefix}{key}"
    
    # Basic operations
    
    async def get(self, key: str) -> Optional[str]:
        """Get value by key."""
        return await self.client.get(self._key(key))
    
    async def set(
        self,
        key: str,
        value: str,
        ttl: Optional[int] = None
    ) -> bool:
        """Set value with optional TTL."""
        if ttl:
            return await self.client.setex(self._key(key), ttl, value)
        return await self.client.set(self._key(key), value)
    
    async def delete(self, key: str) -> int:
        """Delete key."""
        return await self.client.delete(self._key(key))
    
    async def exists(self, key: str) -> bool:
        """Check if key exists."""
        return await self.client.exists(self._key(key)) > 0
    
    async def expire(self, key: str, ttl: int) -> bool:
        """Set TTL on key."""
        return await self.client.expire(self._key(key), ttl)
    
    # JSON operations
    
    async def get_json(self, key: str) -> Optional[Dict[str, Any]]:
        """Get JSON value."""
        value = await self.get(key)
        if value:
            return json.loads(value)
        return None
    
    async def set_json(
        self,
        key: str,
        value: Dict[str, Any],
        ttl: Optional[int] = None
    ) -> bool:
        """Set JSON value."""
        return await self.set(key, json.dumps(value), ttl)
    
    # Rate limiting
    
    async def check_rate_limit(
        self,
        key: str,
        limit: int,
        window_seconds: int
    ) -> tuple[bool, int]:
        """
        Check rate limit using sliding window.
        Returns (is_allowed, current_count).
        """
        now = datetime.utcnow().timestamp()
        window_start = now - window_seconds
        rate_key = self._key(f"rate:{key}")
        
        pipe = self.client.pipeline()
        
        # Remove old entries
        pipe.zremrangebyscore(rate_key, 0, window_start)
        # Add current request
        pipe.zadd(rate_key, {str(now): now})
        # Count requests in window
        pipe.zcard(rate_key)
        # Set expiry
        pipe.expire(rate_key, window_seconds)
        
        results = await pipe.execute()
        current_count = results[2]
        
        return current_count <= limit, current_count
    
    async def get_rate_limit_remaining(
        self,
        key: str,
        limit: int,
        window_seconds: int
    ) -> int:
        """Get remaining rate limit."""
        now = datetime.utcnow().timestamp()
        window_start = now - window_seconds
        rate_key = self._key(f"rate:{key}")
        
        # Remove old entries and count
        await self.client.zremrangebyscore(rate_key, 0, window_start)
        current_count = await self.client.zcard(rate_key)
        
        return max(0, limit - current_count)
    
    # Alert cooldown
    
    async def check_alert_cooldown(
        self,
        alert_type: str,
        user_id: str,
        cooldown_seconds: int
    ) -> bool:
        """Check if alert is in cooldown period."""
        key = f"cooldown:{alert_type}:{user_id}"
        return await self.exists(key)
    
    async def set_alert_cooldown(
        self,
        alert_type: str,
        user_id: str,
        cooldown_seconds: int
    ) -> None:
        """Set alert cooldown."""
        key = f"cooldown:{alert_type}:{user_id}"
        await self.set(key, "1", ttl=cooldown_seconds)
    
    # Notification queue
    
    async def push_notification(
        self,
        queue_name: str,
        notification: Dict[str, Any]
    ) -> int:
        """Push notification to queue."""
        queue_key = self._key(f"queue:{queue_name}")
        return await self.client.rpush(queue_key, json.dumps(notification))
    
    async def pop_notifications(
        self,
        queue_name: str,
        count: int = 100
    ) -> List[Dict[str, Any]]:
        """Pop notifications from queue."""
        queue_key = self._key(f"queue:{queue_name}")
        
        pipe = self.client.pipeline()
        pipe.lrange(queue_key, 0, count - 1)
        pipe.ltrim(queue_key, count, -1)
        results = await pipe.execute()
        
        return [json.loads(item) for item in results[0]]
    
    async def get_queue_length(self, queue_name: str) -> int:
        """Get queue length."""
        queue_key = self._key(f"queue:{queue_name}")
        return await self.client.llen(queue_key)
    
    # User notification preferences cache
    
    async def cache_user_preferences(
        self,
        user_id: str,
        preferences: Dict[str, Any],
        ttl: int = 3600
    ) -> None:
        """Cache user notification preferences."""
        key = f"prefs:{user_id}"
        await self.set_json(key, preferences, ttl)
    
    async def get_user_preferences(
        self,
        user_id: str
    ) -> Optional[Dict[str, Any]]:
        """Get cached user preferences."""
        key = f"prefs:{user_id}"
        return await self.get_json(key)
    
    async def invalidate_user_preferences(self, user_id: str) -> None:
        """Invalidate user preferences cache."""
        key = f"prefs:{user_id}"
        await self.delete(key)
    
    # Device tokens
    
    async def register_device_token(
        self,
        user_id: str,
        token: str,
        platform: str,
        ttl: int = 86400 * 30  # 30 days
    ) -> None:
        """Register device token for push notifications."""
        key = f"devices:{user_id}"
        device_data = json.dumps({"token": token, "platform": platform})
        await self.client.hset(self._key(key), token, device_data)
        await self.expire(key, ttl)
    
    async def get_device_tokens(
        self,
        user_id: str
    ) -> List[Dict[str, str]]:
        """Get user's device tokens."""
        key = f"devices:{user_id}"
        devices = await self.client.hgetall(self._key(key))
        return [json.loads(data) for data in devices.values()]
    
    async def remove_device_token(
        self,
        user_id: str,
        token: str
    ) -> None:
        """Remove device token."""
        key = f"devices:{user_id}"
        await self.client.hdel(self._key(key), token)
    
    # Pub/Sub
    
    async def publish(self, channel: str, message: Dict[str, Any]) -> int:
        """Publish message to channel."""
        return await self.client.publish(channel, json.dumps(message))
    
    async def subscribe(self, *channels: str) -> None:
        """Subscribe to channels."""
        if self._pubsub:
            await self._pubsub.subscribe(*channels)
    
    async def get_message(self, timeout: float = 1.0) -> Optional[Dict[str, Any]]:
        """Get message from subscribed channels."""
        if self._pubsub:
            message = await self._pubsub.get_message(
                ignore_subscribe_messages=True,
                timeout=timeout
            )
            if message and message["type"] == "message":
                return json.loads(message["data"])
        return None


# Global Redis client instance
redis_client = RedisClient()


async def get_redis() -> RedisClient:
    """Dependency to get Redis client."""
    return redis_client
