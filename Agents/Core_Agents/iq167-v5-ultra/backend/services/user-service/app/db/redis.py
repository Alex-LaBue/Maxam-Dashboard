"""
=============================================================================
IQ-167 V5.0 ULTRA - Redis Connection
=============================================================================
© 2024-2025 Maxam Capital Management LLC
Redis caching and session management
=============================================================================
"""

import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

import redis.asyncio as redis
from redis.asyncio import ConnectionPool, Redis

from app.core.config import settings

# =============================================================================
# CONNECTION POOL
# =============================================================================

# Global connection pool
_pool: ConnectionPool | None = None


def get_connection_pool() -> ConnectionPool:
    """Get or create Redis connection pool."""
    global _pool
    if _pool is None:
        _pool = ConnectionPool.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
            max_connections=50,
        )
    return _pool


async def get_redis() -> AsyncGenerator[Redis, None]:
    """
    Dependency for getting Redis client.
    
    Usage:
        @router.get("/cached")
        async def get_cached(redis: Redis = Depends(get_redis)):
            value = await redis.get("key")
    
    Yields:
        Redis client
    """
    pool = get_connection_pool()
    client = Redis(connection_pool=pool)
    try:
        yield client
    finally:
        await client.aclose()


@asynccontextmanager
async def get_redis_context() -> AsyncGenerator[Redis, None]:
    """
    Context manager for Redis client.
    
    Usage:
        async with get_redis_context() as redis:
            await redis.set("key", "value")
    
    Yields:
        Redis client
    """
    pool = get_connection_pool()
    client = Redis(connection_pool=pool)
    try:
        yield client
    finally:
        await client.aclose()


# =============================================================================
# REDIS UTILITIES
# =============================================================================


async def check_redis_connection() -> bool:
    """
    Check if Redis connection is healthy.
    
    Returns:
        True if connection is healthy, False otherwise
    """
    try:
        async with get_redis_context() as client:
            await client.ping()
            return True
    except Exception:
        return False


async def close_redis() -> None:
    """Close Redis connection pool."""
    global _pool
    if _pool is not None:
        await _pool.disconnect()
        _pool = None


# =============================================================================
# CACHE HELPER CLASS
# =============================================================================


class CacheManager:
    """
    Cache manager for common caching operations.
    
    Usage:
        cache = CacheManager()
        
        # Simple get/set
        await cache.set("key", {"data": "value"})
        data = await cache.get("key")
        
        # With prefix
        await cache.set("123", user_data, prefix="user")
        user = await cache.get("123", prefix="user")
    """

    def __init__(self, default_ttl: int | None = None):
        """
        Initialize cache manager.
        
        Args:
            default_ttl: Default TTL in seconds (None = no expiry)
        """
        self.default_ttl = default_ttl or settings.REDIS_CACHE_TTL

    def _make_key(self, key: str, prefix: str | None = None) -> str:
        """Create cache key with optional prefix."""
        if prefix:
            return f"{prefix}:{key}"
        return key

    async def get(
        self,
        key: str,
        prefix: str | None = None,
    ) -> Any | None:
        """
        Get value from cache.
        
        Args:
            key: Cache key
            prefix: Optional key prefix
            
        Returns:
            Cached value or None if not found
        """
        cache_key = self._make_key(key, prefix)
        async with get_redis_context() as client:
            value = await client.get(cache_key)
            if value is None:
                return None
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return value

    async def set(
        self,
        key: str,
        value: Any,
        prefix: str | None = None,
        ttl: int | None = None,
    ) -> bool:
        """
        Set value in cache.
        
        Args:
            key: Cache key
            value: Value to cache (will be JSON serialized)
            prefix: Optional key prefix
            ttl: TTL in seconds (None = use default)
            
        Returns:
            True if successful
        """
        cache_key = self._make_key(key, prefix)
        ttl = ttl or self.default_ttl

        async with get_redis_context() as client:
            if isinstance(value, (dict, list)):
                value = json.dumps(value, default=str)
            await client.set(cache_key, value, ex=ttl)
            return True

    async def delete(
        self,
        key: str,
        prefix: str | None = None,
    ) -> bool:
        """
        Delete value from cache.
        
        Args:
            key: Cache key
            prefix: Optional key prefix
            
        Returns:
            True if key was deleted
        """
        cache_key = self._make_key(key, prefix)
        async with get_redis_context() as client:
            result = await client.delete(cache_key)
            return result > 0

    async def delete_pattern(
        self,
        pattern: str,
        prefix: str | None = None,
    ) -> int:
        """
        Delete all keys matching pattern.
        
        Args:
            pattern: Key pattern (e.g., "user:*")
            prefix: Optional key prefix
            
        Returns:
            Number of deleted keys
        """
        if prefix:
            pattern = f"{prefix}:{pattern}"

        async with get_redis_context() as client:
            keys = []
            async for key in client.scan_iter(match=pattern):
                keys.append(key)
            
            if keys:
                return await client.delete(*keys)
            return 0

    async def exists(
        self,
        key: str,
        prefix: str | None = None,
    ) -> bool:
        """
        Check if key exists in cache.
        
        Args:
            key: Cache key
            prefix: Optional key prefix
            
        Returns:
            True if key exists
        """
        cache_key = self._make_key(key, prefix)
        async with get_redis_context() as client:
            return await client.exists(cache_key) > 0

    async def get_ttl(
        self,
        key: str,
        prefix: str | None = None,
    ) -> int:
        """
        Get TTL for key.
        
        Args:
            key: Cache key
            prefix: Optional key prefix
            
        Returns:
            TTL in seconds, -1 if no expiry, -2 if key doesn't exist
        """
        cache_key = self._make_key(key, prefix)
        async with get_redis_context() as client:
            return await client.ttl(cache_key)

    async def increment(
        self,
        key: str,
        amount: int = 1,
        prefix: str | None = None,
    ) -> int:
        """
        Increment counter.
        
        Args:
            key: Cache key
            amount: Amount to increment by
            prefix: Optional key prefix
            
        Returns:
            New counter value
        """
        cache_key = self._make_key(key, prefix)
        async with get_redis_context() as client:
            return await client.incrby(cache_key, amount)

    async def set_hash(
        self,
        key: str,
        mapping: dict[str, Any],
        prefix: str | None = None,
        ttl: int | None = None,
    ) -> bool:
        """
        Set hash fields.
        
        Args:
            key: Hash key
            mapping: Field-value mapping
            prefix: Optional key prefix
            ttl: TTL in seconds
            
        Returns:
            True if successful
        """
        cache_key = self._make_key(key, prefix)
        
        # Serialize values
        serialized = {
            k: json.dumps(v, default=str) if isinstance(v, (dict, list)) else str(v)
            for k, v in mapping.items()
        }

        async with get_redis_context() as client:
            await client.hset(cache_key, mapping=serialized)
            if ttl:
                await client.expire(cache_key, ttl)
            return True

    async def get_hash(
        self,
        key: str,
        prefix: str | None = None,
    ) -> dict[str, Any] | None:
        """
        Get all hash fields.
        
        Args:
            key: Hash key
            prefix: Optional key prefix
            
        Returns:
            Hash as dictionary or None if not found
        """
        cache_key = self._make_key(key, prefix)
        async with get_redis_context() as client:
            data = await client.hgetall(cache_key)
            if not data:
                return None
            
            # Deserialize values
            result = {}
            for k, v in data.items():
                try:
                    result[k] = json.loads(v)
                except json.JSONDecodeError:
                    result[k] = v
            return result


# Global cache manager instance
cache = CacheManager()


# =============================================================================
# RATE LIMITING
# =============================================================================


class RateLimiter:
    """
    Redis-based rate limiter.
    
    Usage:
        limiter = RateLimiter()
        
        allowed, remaining, reset = await limiter.check("user:123", limit=100, window=60)
        if not allowed:
            raise HTTPException(429, "Rate limit exceeded")
    """

    def __init__(self, prefix: str = "rate_limit"):
        self.prefix = prefix

    async def check(
        self,
        key: str,
        limit: int,
        window: int = 60,
    ) -> tuple[bool, int, int]:
        """
        Check rate limit.
        
        Args:
            key: Unique identifier (e.g., user ID, IP)
            limit: Maximum requests allowed
            window: Time window in seconds
            
        Returns:
            Tuple of (allowed, remaining, reset_in_seconds)
        """
        cache_key = f"{self.prefix}:{key}"

        async with get_redis_context() as client:
            # Get current count
            count = await client.incr(cache_key)
            
            # Set expiry on first request
            if count == 1:
                await client.expire(cache_key, window)
            
            # Get TTL
            ttl = await client.ttl(cache_key)
            if ttl < 0:
                ttl = window

            remaining = max(0, limit - count)
            allowed = count <= limit

            return allowed, remaining, ttl


# Global rate limiter instance
rate_limiter = RateLimiter()
