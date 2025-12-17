"""
IQ-167 V5.0 ULTRA - Admin Service Redis Client
Redis operations for caching, sessions, and config distribution.
"""

import json
import logging
from datetime import timedelta
from typing import Any, Dict, List, Optional, Set

import redis.asyncio as redis

from src.core.config import settings

logger = logging.getLogger(__name__)


class RedisClient:
    """Redis client for admin service operations."""
    
    def __init__(self):
        self.client: Optional[redis.Redis] = None
        self._connected = False
    
    async def connect(self) -> None:
        """Establish Redis connection."""
        self.client = redis.from_url(
            settings.REDIS_URL,
            max_connections=settings.REDIS_MAX_CONNECTIONS,
            decode_responses=settings.REDIS_DECODE_RESPONSES,
        )
        self._connected = True
        logger.info("Redis connection established")
    
    async def close(self) -> None:
        """Close Redis connection."""
        if self.client:
            await self.client.close()
            self._connected = False
            logger.info("Redis connection closed")
    
    async def ping(self) -> bool:
        """Check Redis connectivity."""
        try:
            return await self.client.ping()
        except Exception:
            return False
    
    # ==================== Configuration Cache ====================
    
    async def cache_config(
        self,
        config_key: str,
        config_data: Dict[str, Any],
        ttl: int = None
    ) -> None:
        """Cache configuration data."""
        key = f"config:{config_key}"
        ttl = ttl or settings.CONFIG_CACHE_TTL
        await self.client.setex(key, ttl, json.dumps(config_data))
    
    async def get_cached_config(self, config_key: str) -> Optional[Dict[str, Any]]:
        """Get cached configuration."""
        key = f"config:{config_key}"
        data = await self.client.get(key)
        return json.loads(data) if data else None
    
    async def invalidate_config(self, config_key: str) -> None:
        """Invalidate cached configuration."""
        key = f"config:{config_key}"
        await self.client.delete(key)
    
    async def invalidate_all_configs(self) -> None:
        """Invalidate all cached configurations."""
        keys = await self.client.keys("config:*")
        if keys:
            await self.client.delete(*keys)
    
    # ==================== Feature Flags ====================
    
    async def set_feature_flag(
        self,
        flag_name: str,
        enabled: bool,
        metadata: Optional[Dict] = None
    ) -> None:
        """Set feature flag state."""
        key = f"feature:{flag_name}"
        data = {
            "enabled": enabled,
            "metadata": metadata or {}
        }
        await self.client.setex(
            key,
            settings.FEATURE_FLAG_CACHE_TTL,
            json.dumps(data)
        )
    
    async def get_feature_flag(self, flag_name: str) -> Optional[Dict]:
        """Get feature flag state."""
        key = f"feature:{flag_name}"
        data = await self.client.get(key)
        return json.loads(data) if data else None
    
    async def get_all_feature_flags(self) -> Dict[str, Dict]:
        """Get all feature flags."""
        keys = await self.client.keys("feature:*")
        flags = {}
        for key in keys:
            flag_name = key.replace("feature:", "")
            data = await self.client.get(key)
            if data:
                flags[flag_name] = json.loads(data)
        return flags
    
    # ==================== User Sessions ====================
    
    async def create_session(
        self,
        user_id: str,
        session_id: str,
        session_data: Dict[str, Any],
        ttl: int = None
    ) -> None:
        """Create user session."""
        key = f"session:{session_id}"
        ttl = ttl or settings.USER_SESSION_TIMEOUT
        
        session_data["user_id"] = user_id
        await self.client.setex(key, ttl, json.dumps(session_data))
        
        # Track active sessions per user
        user_sessions_key = f"user_sessions:{user_id}"
        await self.client.sadd(user_sessions_key, session_id)
        await self.client.expire(user_sessions_key, ttl)
    
    async def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get session data."""
        key = f"session:{session_id}"
        data = await self.client.get(key)
        return json.loads(data) if data else None
    
    async def refresh_session(self, session_id: str, ttl: int = None) -> bool:
        """Refresh session TTL."""
        key = f"session:{session_id}"
        ttl = ttl or settings.USER_SESSION_TIMEOUT
        return await self.client.expire(key, ttl)
    
    async def invalidate_session(self, session_id: str) -> None:
        """Invalidate a session."""
        key = f"session:{session_id}"
        session_data = await self.get_session(session_id)
        if session_data:
            user_id = session_data.get("user_id")
            if user_id:
                await self.client.srem(f"user_sessions:{user_id}", session_id)
        await self.client.delete(key)
    
    async def invalidate_user_sessions(self, user_id: str) -> int:
        """Invalidate all sessions for a user."""
        user_sessions_key = f"user_sessions:{user_id}"
        session_ids = await self.client.smembers(user_sessions_key)
        
        count = 0
        for session_id in session_ids:
            await self.client.delete(f"session:{session_id}")
            count += 1
        
        await self.client.delete(user_sessions_key)
        return count
    
    async def get_user_sessions(self, user_id: str) -> List[str]:
        """Get all active sessions for a user."""
        key = f"user_sessions:{user_id}"
        return list(await self.client.smembers(key))
    
    # ==================== Rate Limiting ====================
    
    async def check_rate_limit(
        self,
        identifier: str,
        limit: int = None,
        period: int = None
    ) -> tuple[bool, int]:
        """
        Check and update rate limit.
        Returns (allowed, remaining_requests).
        """
        limit = limit or settings.RATE_LIMIT_REQUESTS
        period = period or settings.RATE_LIMIT_PERIOD
        key = f"ratelimit:{identifier}"
        
        current = await self.client.incr(key)
        if current == 1:
            await self.client.expire(key, period)
        
        remaining = max(0, limit - current)
        return current <= limit, remaining
    
    async def get_rate_limit_status(self, identifier: str) -> Dict[str, int]:
        """Get current rate limit status."""
        key = f"ratelimit:{identifier}"
        current = await self.client.get(key)
        ttl = await self.client.ttl(key)
        
        return {
            "current": int(current) if current else 0,
            "limit": settings.RATE_LIMIT_REQUESTS,
            "remaining": max(0, settings.RATE_LIMIT_REQUESTS - (int(current) if current else 0)),
            "reset_in": max(0, ttl)
        }
    
    # ==================== Login Tracking ====================
    
    async def record_failed_login(self, user_id: str) -> int:
        """Record failed login attempt, return total failures."""
        key = f"failed_logins:{user_id}"
        count = await self.client.incr(key)
        await self.client.expire(key, settings.USER_LOCKOUT_DURATION)
        return count
    
    async def get_failed_logins(self, user_id: str) -> int:
        """Get failed login count."""
        key = f"failed_logins:{user_id}"
        count = await self.client.get(key)
        return int(count) if count else 0
    
    async def clear_failed_logins(self, user_id: str) -> None:
        """Clear failed login count."""
        key = f"failed_logins:{user_id}"
        await self.client.delete(key)
    
    async def is_user_locked(self, user_id: str) -> tuple[bool, int]:
        """Check if user is locked out. Returns (is_locked, remaining_seconds)."""
        key = f"failed_logins:{user_id}"
        count = await self.client.get(key)
        ttl = await self.client.ttl(key)
        
        if count and int(count) >= settings.USER_MAX_FAILED_LOGINS:
            return True, max(0, ttl)
        return False, 0
    
    # ==================== Maintenance Mode ====================
    
    async def set_maintenance_mode(
        self,
        enabled: bool,
        message: str = None,
        allowed_ips: List[str] = None
    ) -> None:
        """Set maintenance mode state."""
        key = "maintenance_mode"
        data = {
            "enabled": enabled,
            "message": message or "System is under maintenance",
            "allowed_ips": allowed_ips or []
        }
        await self.client.set(key, json.dumps(data))
    
    async def get_maintenance_mode(self) -> Dict[str, Any]:
        """Get maintenance mode state."""
        key = "maintenance_mode"
        data = await self.client.get(key)
        if data:
            return json.loads(data)
        return {"enabled": False, "message": "", "allowed_ips": []}
    
    # ==================== API Key Cache ====================
    
    async def cache_api_key(
        self,
        key_hash: str,
        key_data: Dict[str, Any],
        ttl: int = 3600
    ) -> None:
        """Cache API key data."""
        cache_key = f"apikey:{key_hash}"
        await self.client.setex(cache_key, ttl, json.dumps(key_data))
    
    async def get_cached_api_key(self, key_hash: str) -> Optional[Dict[str, Any]]:
        """Get cached API key data."""
        cache_key = f"apikey:{key_hash}"
        data = await self.client.get(cache_key)
        return json.loads(data) if data else None
    
    async def invalidate_api_key(self, key_hash: str) -> None:
        """Invalidate cached API key."""
        cache_key = f"apikey:{key_hash}"
        await self.client.delete(cache_key)
    
    # ==================== Audit Log Buffer ====================
    
    async def buffer_audit_event(self, event: Dict[str, Any]) -> None:
        """Buffer audit event for batch processing."""
        key = "audit_buffer"
        await self.client.rpush(key, json.dumps(event))
    
    async def get_buffered_audit_events(self, count: int = 100) -> List[Dict]:
        """Get and remove buffered audit events."""
        key = "audit_buffer"
        events = []
        
        for _ in range(count):
            data = await self.client.lpop(key)
            if not data:
                break
            events.append(json.loads(data))
        
        return events
    
    async def get_audit_buffer_size(self) -> int:
        """Get current audit buffer size."""
        key = "audit_buffer"
        return await self.client.llen(key)
    
    # ==================== Config Change Notifications ====================
    
    async def publish_config_change(
        self,
        config_type: str,
        config_key: str,
        action: str,
        changed_by: str
    ) -> None:
        """Publish configuration change notification."""
        channel = "config_changes"
        message = {
            "type": config_type,
            "key": config_key,
            "action": action,
            "changed_by": changed_by
        }
        await self.client.publish(channel, json.dumps(message))
    
    # ==================== Distributed Locks ====================
    
    async def acquire_lock(
        self,
        lock_name: str,
        ttl: int = 30,
        blocking: bool = False,
        timeout: int = 10
    ) -> Optional[str]:
        """
        Acquire a distributed lock.
        Returns lock token if acquired, None otherwise.
        """
        import uuid
        token = str(uuid.uuid4())
        key = f"lock:{lock_name}"
        
        if blocking:
            end_time = asyncio.get_event_loop().time() + timeout
            while asyncio.get_event_loop().time() < end_time:
                acquired = await self.client.set(key, token, nx=True, ex=ttl)
                if acquired:
                    return token
                await asyncio.sleep(0.1)
            return None
        else:
            acquired = await self.client.set(key, token, nx=True, ex=ttl)
            return token if acquired else None
    
    async def release_lock(self, lock_name: str, token: str) -> bool:
        """Release a distributed lock."""
        key = f"lock:{lock_name}"
        
        # Lua script for atomic check-and-delete
        script = """
        if redis.call('get', KEYS[1]) == ARGV[1] then
            return redis.call('del', KEYS[1])
        else
            return 0
        end
        """
        
        result = await self.client.eval(script, 1, key, token)
        return result == 1
    
    async def extend_lock(self, lock_name: str, token: str, ttl: int = 30) -> bool:
        """Extend lock TTL."""
        key = f"lock:{lock_name}"
        
        script = """
        if redis.call('get', KEYS[1]) == ARGV[1] then
            return redis.call('expire', KEYS[1], ARGV[2])
        else
            return 0
        end
        """
        
        result = await self.client.eval(script, 1, key, token, ttl)
        return result == 1


# Import asyncio for lock timing
import asyncio
