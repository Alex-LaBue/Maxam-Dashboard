"""
IQ-167 V5.0 ULTRA - Feature Store Service
Redis client for online feature serving.
"""

import asyncio
import json
import logging
import pickle
import zlib
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Set, Tuple, Union
from uuid import UUID

import redis.asyncio as redis
from redis.asyncio.connection import ConnectionPool

from config import settings

logger = logging.getLogger(__name__)


class FeatureStoreRedisManager:
    """Redis manager optimized for feature store operations."""
    
    # Key prefixes
    ONLINE_FEATURE_PREFIX = "feature:online:"
    FEATURE_SET_PREFIX = "feature:set:"
    FEATURE_VIEW_PREFIX = "feature:view:"
    ENTITY_PREFIX = "entity:"
    CACHE_PREFIX = "cache:"
    LOCK_PREFIX = "lock:"
    STATS_PREFIX = "stats:"
    
    def __init__(self):
        self._pool: Optional[ConnectionPool] = None
        self._client: Optional[redis.Redis] = None
        self._connected = False
    
    async def connect(self):
        """Establish Redis connection."""
        if self._connected:
            return
        
        try:
            self._pool = ConnectionPool.from_url(
                settings.REDIS_URL,
                max_connections=settings.REDIS_MAX_CONNECTIONS,
                socket_timeout=settings.REDIS_SOCKET_TIMEOUT,
                socket_connect_timeout=settings.REDIS_SOCKET_CONNECT_TIMEOUT,
                decode_responses=False  # We handle encoding ourselves
            )
            self._client = redis.Redis(connection_pool=self._pool)
            
            # Test connection
            await self._client.ping()
            self._connected = True
            logger.info("Redis connection established for Feature Store")
            
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {e}")
            raise
    
    async def disconnect(self):
        """Close Redis connection."""
        if self._client:
            await self._client.close()
        if self._pool:
            await self._pool.disconnect()
        self._connected = False
        logger.info("Redis connection closed")
    
    @property
    def client(self) -> redis.Redis:
        """Get Redis client."""
        if not self._client:
            raise RuntimeError("Redis not connected")
        return self._client
    
    # ================================================================
    # Online Feature Store Operations
    # ================================================================
    
    async def set_online_features(
        self,
        feature_view_id: str,
        entity_key: str,
        features: Dict[str, Any],
        event_timestamp: datetime,
        ttl_seconds: Optional[int] = None
    ) -> bool:
        """Store features in online store."""
        try:
            key = f"{self.ONLINE_FEATURE_PREFIX}{feature_view_id}:{entity_key}"
            
            # Serialize features
            data = {
                "features": features,
                "event_timestamp": event_timestamp.isoformat(),
                "stored_at": datetime.utcnow().isoformat()
            }
            
            # Compress if enabled
            if settings.ONLINE_STORE_COMPRESSION:
                value = zlib.compress(pickle.dumps(data))
            else:
                value = pickle.dumps(data)
            
            ttl = ttl_seconds or settings.ONLINE_STORE_TTL_SECONDS
            
            await self.client.setex(key, ttl, value)
            return True
            
        except Exception as e:
            logger.error(f"Failed to set online features: {e}")
            return False
    
    async def get_online_features(
        self,
        feature_view_id: str,
        entity_key: str,
        feature_names: Optional[List[str]] = None
    ) -> Optional[Dict[str, Any]]:
        """Retrieve features from online store."""
        try:
            key = f"{self.ONLINE_FEATURE_PREFIX}{feature_view_id}:{entity_key}"
            
            value = await self.client.get(key)
            if not value:
                return None
            
            # Decompress if needed
            try:
                data = pickle.loads(zlib.decompress(value))
            except zlib.error:
                data = pickle.loads(value)
            
            features = data["features"]
            
            # Filter features if names specified
            if feature_names:
                features = {k: v for k, v in features.items() if k in feature_names}
            
            return {
                "features": features,
                "event_timestamp": data["event_timestamp"],
                "stored_at": data["stored_at"]
            }
            
        except Exception as e:
            logger.error(f"Failed to get online features: {e}")
            return None
    
    async def get_online_features_batch(
        self,
        feature_view_id: str,
        entity_keys: List[str],
        feature_names: Optional[List[str]] = None
    ) -> Dict[str, Optional[Dict[str, Any]]]:
        """Retrieve features for multiple entities."""
        try:
            keys = [f"{self.ONLINE_FEATURE_PREFIX}{feature_view_id}:{ek}" for ek in entity_keys]
            
            values = await self.client.mget(keys)
            
            results = {}
            for entity_key, value in zip(entity_keys, values):
                if value is None:
                    results[entity_key] = None
                    continue
                
                try:
                    data = pickle.loads(zlib.decompress(value))
                except zlib.error:
                    data = pickle.loads(value)
                
                features = data["features"]
                if feature_names:
                    features = {k: v for k, v in features.items() if k in feature_names}
                
                results[entity_key] = {
                    "features": features,
                    "event_timestamp": data["event_timestamp"]
                }
            
            return results
            
        except Exception as e:
            logger.error(f"Failed to get batch features: {e}")
            return {ek: None for ek in entity_keys}
    
    async def delete_online_features(
        self,
        feature_view_id: str,
        entity_key: str
    ) -> bool:
        """Delete features from online store."""
        try:
            key = f"{self.ONLINE_FEATURE_PREFIX}{feature_view_id}:{entity_key}"
            await self.client.delete(key)
            return True
        except Exception as e:
            logger.error(f"Failed to delete online features: {e}")
            return False
    
    async def set_online_features_batch(
        self,
        feature_view_id: str,
        features_batch: List[Tuple[str, Dict[str, Any], datetime]],
        ttl_seconds: Optional[int] = None
    ) -> int:
        """Store multiple feature rows at once."""
        try:
            pipe = self.client.pipeline()
            ttl = ttl_seconds or settings.ONLINE_STORE_TTL_SECONDS
            
            for entity_key, features, event_timestamp in features_batch:
                key = f"{self.ONLINE_FEATURE_PREFIX}{feature_view_id}:{entity_key}"
                
                data = {
                    "features": features,
                    "event_timestamp": event_timestamp.isoformat(),
                    "stored_at": datetime.utcnow().isoformat()
                }
                
                if settings.ONLINE_STORE_COMPRESSION:
                    value = zlib.compress(pickle.dumps(data))
                else:
                    value = pickle.dumps(data)
                
                pipe.setex(key, ttl, value)
            
            results = await pipe.execute()
            return sum(1 for r in results if r)
            
        except Exception as e:
            logger.error(f"Failed to set batch features: {e}")
            return 0
    
    # ================================================================
    # Feature Set Metadata Cache
    # ================================================================
    
    async def cache_feature_set_metadata(
        self,
        feature_set_id: str,
        metadata: Dict[str, Any],
        ttl_seconds: int = 3600
    ) -> bool:
        """Cache feature set metadata."""
        try:
            key = f"{self.FEATURE_SET_PREFIX}{feature_set_id}:metadata"
            await self.client.setex(key, ttl_seconds, json.dumps(metadata))
            return True
        except Exception as e:
            logger.error(f"Failed to cache feature set metadata: {e}")
            return False
    
    async def get_feature_set_metadata(self, feature_set_id: str) -> Optional[Dict[str, Any]]:
        """Get cached feature set metadata."""
        try:
            key = f"{self.FEATURE_SET_PREFIX}{feature_set_id}:metadata"
            value = await self.client.get(key)
            return json.loads(value) if value else None
        except Exception as e:
            logger.error(f"Failed to get feature set metadata: {e}")
            return None
    
    # ================================================================
    # Entity Registry
    # ================================================================
    
    async def register_entity(
        self,
        entity_type: str,
        entity_id: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Register an entity in the entity registry."""
        try:
            key = f"{self.ENTITY_PREFIX}{entity_type}:{entity_id}"
            data = {
                "entity_id": entity_id,
                "entity_type": entity_type,
                "metadata": metadata or {},
                "registered_at": datetime.utcnow().isoformat()
            }
            await self.client.set(key, json.dumps(data))
            
            # Add to entity set
            await self.client.sadd(f"{self.ENTITY_PREFIX}{entity_type}:all", entity_id)
            
            return True
        except Exception as e:
            logger.error(f"Failed to register entity: {e}")
            return False
    
    async def get_entity(self, entity_type: str, entity_id: str) -> Optional[Dict[str, Any]]:
        """Get entity from registry."""
        try:
            key = f"{self.ENTITY_PREFIX}{entity_type}:{entity_id}"
            value = await self.client.get(key)
            return json.loads(value) if value else None
        except Exception as e:
            logger.error(f"Failed to get entity: {e}")
            return None
    
    async def list_entities(self, entity_type: str, limit: int = 1000) -> List[str]:
        """List all entities of a type."""
        try:
            key = f"{self.ENTITY_PREFIX}{entity_type}:all"
            members = await self.client.smembers(key)
            return [m.decode() if isinstance(m, bytes) else m for m in list(members)[:limit]]
        except Exception as e:
            logger.error(f"Failed to list entities: {e}")
            return []
    
    # ================================================================
    # Statistics Cache
    # ================================================================
    
    async def cache_feature_stats(
        self,
        feature_id: str,
        stats: Dict[str, Any],
        ttl_seconds: int = 3600
    ) -> bool:
        """Cache feature statistics."""
        try:
            key = f"{self.STATS_PREFIX}feature:{feature_id}"
            await self.client.setex(key, ttl_seconds, json.dumps(stats))
            return True
        except Exception as e:
            logger.error(f"Failed to cache feature stats: {e}")
            return False
    
    async def get_feature_stats(self, feature_id: str) -> Optional[Dict[str, Any]]:
        """Get cached feature statistics."""
        try:
            key = f"{self.STATS_PREFIX}feature:{feature_id}"
            value = await self.client.get(key)
            return json.loads(value) if value else None
        except Exception as e:
            logger.error(f"Failed to get feature stats: {e}")
            return None
    
    async def increment_serving_count(self, feature_view_id: str) -> int:
        """Increment feature serving counter."""
        try:
            key = f"{self.STATS_PREFIX}serving:{feature_view_id}:{datetime.utcnow().strftime('%Y%m%d%H')}"
            count = await self.client.incr(key)
            await self.client.expire(key, 86400 * 7)  # Keep for 7 days
            return count
        except Exception as e:
            logger.error(f"Failed to increment serving count: {e}")
            return 0
    
    async def get_serving_stats(self, feature_view_id: str, hours: int = 24) -> Dict[str, int]:
        """Get serving statistics for last N hours."""
        try:
            stats = {}
            now = datetime.utcnow()
            
            for i in range(hours):
                hour = now - timedelta(hours=i)
                key = f"{self.STATS_PREFIX}serving:{feature_view_id}:{hour.strftime('%Y%m%d%H')}"
                count = await self.client.get(key)
                stats[hour.strftime('%Y-%m-%d %H:00')] = int(count) if count else 0
            
            return stats
        except Exception as e:
            logger.error(f"Failed to get serving stats: {e}")
            return {}
    
    # ================================================================
    # Distributed Locking
    # ================================================================
    
    async def acquire_lock(
        self,
        lock_name: str,
        ttl_seconds: int = 300,
        retry_count: int = 3,
        retry_delay: float = 0.5
    ) -> bool:
        """Acquire a distributed lock."""
        key = f"{self.LOCK_PREFIX}{lock_name}"
        
        for _ in range(retry_count):
            try:
                acquired = await self.client.set(
                    key,
                    datetime.utcnow().isoformat(),
                    nx=True,
                    ex=ttl_seconds
                )
                if acquired:
                    return True
                await asyncio.sleep(retry_delay)
            except Exception as e:
                logger.error(f"Failed to acquire lock: {e}")
        
        return False
    
    async def release_lock(self, lock_name: str) -> bool:
        """Release a distributed lock."""
        try:
            key = f"{self.LOCK_PREFIX}{lock_name}"
            await self.client.delete(key)
            return True
        except Exception as e:
            logger.error(f"Failed to release lock: {e}")
            return False
    
    # ================================================================
    # General Cache Operations
    # ================================================================
    
    async def set(self, key: str, value: Any, expire: Optional[int] = None) -> bool:
        """Set a cache value."""
        try:
            full_key = f"{self.CACHE_PREFIX}{key}"
            if isinstance(value, (dict, list)):
                value = json.dumps(value)
            
            if expire:
                await self.client.setex(full_key, expire, value)
            else:
                await self.client.set(full_key, value)
            return True
        except Exception as e:
            logger.error(f"Failed to set cache: {e}")
            return False
    
    async def get(self, key: str) -> Optional[Any]:
        """Get a cache value."""
        try:
            full_key = f"{self.CACHE_PREFIX}{key}"
            value = await self.client.get(full_key)
            if value is None:
                return None
            
            value = value.decode() if isinstance(value, bytes) else value
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return value
        except Exception as e:
            logger.error(f"Failed to get cache: {e}")
            return None
    
    async def delete(self, key: str) -> bool:
        """Delete a cache value."""
        try:
            full_key = f"{self.CACHE_PREFIX}{key}"
            await self.client.delete(full_key)
            return True
        except Exception as e:
            logger.error(f"Failed to delete cache: {e}")
            return False
    
    # ================================================================
    # Online Store Management
    # ================================================================
    
    async def get_online_store_size(self, feature_view_id: Optional[str] = None) -> int:
        """Get number of entries in online store."""
        try:
            pattern = f"{self.ONLINE_FEATURE_PREFIX}{feature_view_id or '*'}:*"
            count = 0
            async for _ in self.client.scan_iter(match=pattern, count=1000):
                count += 1
            return count
        except Exception as e:
            logger.error(f"Failed to get online store size: {e}")
            return 0
    
    async def clear_online_store(self, feature_view_id: str) -> int:
        """Clear all entries for a feature view."""
        try:
            pattern = f"{self.ONLINE_FEATURE_PREFIX}{feature_view_id}:*"
            count = 0
            async for key in self.client.scan_iter(match=pattern, count=1000):
                await self.client.delete(key)
                count += 1
            return count
        except Exception as e:
            logger.error(f"Failed to clear online store: {e}")
            return 0
    
    async def get_online_store_keys(
        self,
        feature_view_id: str,
        limit: int = 1000
    ) -> List[str]:
        """Get entity keys in online store."""
        try:
            pattern = f"{self.ONLINE_FEATURE_PREFIX}{feature_view_id}:*"
            prefix_len = len(f"{self.ONLINE_FEATURE_PREFIX}{feature_view_id}:")
            
            keys = []
            async for key in self.client.scan_iter(match=pattern, count=1000):
                key_str = key.decode() if isinstance(key, bytes) else key
                keys.append(key_str[prefix_len:])
                if len(keys) >= limit:
                    break
            
            return keys
        except Exception as e:
            logger.error(f"Failed to get online store keys: {e}")
            return []
    
    # ================================================================
    # Health Check
    # ================================================================
    
    async def health_check(self) -> Dict[str, Any]:
        """Check Redis health."""
        try:
            start = datetime.utcnow()
            await self.client.ping()
            latency = (datetime.utcnow() - start).total_seconds() * 1000
            
            info = await self.client.info()
            
            return {
                "status": "healthy",
                "latency_ms": round(latency, 2),
                "connected_clients": info.get("connected_clients", 0),
                "used_memory": info.get("used_memory_human", "unknown"),
                "uptime_days": info.get("uptime_in_days", 0)
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e)
            }


# Global Redis manager instance
redis_manager = FeatureStoreRedisManager()
