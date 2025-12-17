"""
IQ-167 V5.0 ULTRA - Feature Store Service Redis Client

Online feature store for low-latency feature serving, caching,
and real-time feature updates.
"""

import json
import logging
from typing import Dict, List, Any, Optional, Set
from datetime import datetime, timedelta
import asyncio
import redis.asyncio as redis
from config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class FeatureStoreRedisClient:
    """Redis client for online feature store operations."""
    
    # Key prefixes
    PREFIX_FEATURE = "feat:"
    PREFIX_ENTITY = "entity:"
    PREFIX_GROUP = "group:"
    PREFIX_VIEW = "view:"
    PREFIX_STATS = "stats:"
    PREFIX_CACHE = "cache:"
    PREFIX_LOCK = "lock:"
    PREFIX_STREAM = "stream:"
    PREFIX_MATERIALIZATION = "mat:"
    
    def __init__(self):
        self.redis: Optional[redis.Redis] = None
        self._connected = False
    
    async def connect(self):
        """Connect to Redis."""
        if not self._connected:
            self.redis = redis.from_url(
                settings.REDIS_URL,
                max_connections=settings.REDIS_MAX_CONNECTIONS,
                socket_timeout=settings.REDIS_SOCKET_TIMEOUT,
                decode_responses=True
            )
            self._connected = True
            logger.info("Connected to Redis for feature store")
    
    async def disconnect(self):
        """Disconnect from Redis."""
        if self.redis and self._connected:
            await self.redis.close()
            self._connected = False
            logger.info("Disconnected from Redis")
    
    async def ping(self) -> bool:
        """Check Redis connection."""
        try:
            if self.redis:
                await self.redis.ping()
                return True
        except Exception as e:
            logger.error(f"Redis ping failed: {e}")
        return False
    
    # =========================================================================
    # ONLINE FEATURE STORE - Core Operations
    # =========================================================================
    
    async def set_feature_values(
        self,
        entity_type: str,
        entity_id: str,
        features: Dict[str, Any],
        ttl_seconds: Optional[int] = None
    ) -> bool:
        """
        Set feature values for an entity in online store.
        
        Args:
            entity_type: Type of entity (asset, protocol, etc.)
            entity_id: Unique identifier of the entity
            features: Dictionary of feature_name -> value
            ttl_seconds: Optional TTL for the features
        
        Returns:
            True if successful
        """
        try:
            key = f"{self.PREFIX_ENTITY}{entity_type}:{entity_id}"
            ttl = ttl_seconds or settings.ONLINE_STORE_TTL_SECONDS
            
            # Serialize feature values
            serialized = {}
            for name, value in features.items():
                if isinstance(value, (list, dict)):
                    serialized[name] = json.dumps(value)
                elif isinstance(value, datetime):
                    serialized[name] = value.isoformat()
                elif value is None:
                    serialized[name] = "__NULL__"
                else:
                    serialized[name] = str(value)
            
            # Use HSET with pipeline for efficiency
            async with self.redis.pipeline() as pipe:
                pipe.hset(key, mapping=serialized)
                pipe.expire(key, ttl)
                # Update timestamp
                pipe.hset(key, "__updated_at__", datetime.utcnow().isoformat())
                await pipe.execute()
            
            return True
        except Exception as e:
            logger.error(f"Failed to set feature values: {e}")
            return False
    
    async def get_feature_values(
        self,
        entity_type: str,
        entity_id: str,
        feature_names: Optional[List[str]] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Get feature values for an entity from online store.
        
        Args:
            entity_type: Type of entity
            entity_id: Unique identifier of the entity
            feature_names: Optional list of specific features to retrieve
        
        Returns:
            Dictionary of feature_name -> value, or None if not found
        """
        try:
            key = f"{self.PREFIX_ENTITY}{entity_type}:{entity_id}"
            
            if feature_names:
                # Get specific features
                values = await self.redis.hmget(key, feature_names)
                if not any(values):
                    return None
                result = dict(zip(feature_names, values))
            else:
                # Get all features
                result = await self.redis.hgetall(key)
                if not result:
                    return None
            
            # Deserialize values
            deserialized = {}
            for name, value in result.items():
                if name.startswith("__"):
                    continue  # Skip metadata fields
                if value is None:
                    deserialized[name] = None
                elif value == "__NULL__":
                    deserialized[name] = None
                elif value.startswith("[") or value.startswith("{"):
                    try:
                        deserialized[name] = json.loads(value)
                    except:
                        deserialized[name] = value
                else:
                    deserialized[name] = value
            
            return deserialized
        except Exception as e:
            logger.error(f"Failed to get feature values: {e}")
            return None
    
    async def get_feature_values_batch(
        self,
        entity_type: str,
        entity_ids: List[str],
        feature_names: Optional[List[str]] = None
    ) -> Dict[str, Dict[str, Any]]:
        """
        Get feature values for multiple entities in batch.
        
        Args:
            entity_type: Type of entity
            entity_ids: List of entity identifiers
            feature_names: Optional list of specific features to retrieve
        
        Returns:
            Dictionary of entity_id -> {feature_name -> value}
        """
        try:
            results = {}
            
            # Use pipeline for batch retrieval
            async with self.redis.pipeline() as pipe:
                for entity_id in entity_ids:
                    key = f"{self.PREFIX_ENTITY}{entity_type}:{entity_id}"
                    if feature_names:
                        pipe.hmget(key, feature_names)
                    else:
                        pipe.hgetall(key)
                
                responses = await pipe.execute()
            
            # Process responses
            for i, entity_id in enumerate(entity_ids):
                response = responses[i]
                if feature_names:
                    if any(response):
                        values = dict(zip(feature_names, response))
                    else:
                        values = {}
                else:
                    values = response or {}
                
                # Deserialize
                deserialized = {}
                for name, value in values.items():
                    if name.startswith("__"):
                        continue
                    if value is None or value == "__NULL__":
                        deserialized[name] = None
                    elif isinstance(value, str) and (value.startswith("[") or value.startswith("{")):
                        try:
                            deserialized[name] = json.loads(value)
                        except:
                            deserialized[name] = value
                    else:
                        deserialized[name] = value
                
                if deserialized:
                    results[entity_id] = deserialized
            
            return results
        except Exception as e:
            logger.error(f"Failed to get feature values batch: {e}")
            return {}
    
    async def delete_feature_values(
        self,
        entity_type: str,
        entity_id: str,
        feature_names: Optional[List[str]] = None
    ) -> bool:
        """Delete feature values for an entity."""
        try:
            key = f"{self.PREFIX_ENTITY}{entity_type}:{entity_id}"
            
            if feature_names:
                # Delete specific features
                await self.redis.hdel(key, *feature_names)
            else:
                # Delete all features for entity
                await self.redis.delete(key)
            
            return True
        except Exception as e:
            logger.error(f"Failed to delete feature values: {e}")
            return False
    
    # =========================================================================
    # FEATURE GROUP OPERATIONS
    # =========================================================================
    
    async def register_feature_group(
        self,
        group_id: str,
        metadata: Dict[str, Any]
    ) -> bool:
        """Register a feature group in Redis for quick lookup."""
        try:
            key = f"{self.PREFIX_GROUP}{group_id}"
            await self.redis.hset(key, mapping={
                "metadata": json.dumps(metadata),
                "registered_at": datetime.utcnow().isoformat(),
                "status": "active"
            })
            # Add to group index
            await self.redis.sadd(f"{self.PREFIX_GROUP}index", group_id)
            return True
        except Exception as e:
            logger.error(f"Failed to register feature group: {e}")
            return False
    
    async def get_feature_group(self, group_id: str) -> Optional[Dict[str, Any]]:
        """Get feature group metadata from Redis."""
        try:
            key = f"{self.PREFIX_GROUP}{group_id}"
            data = await self.redis.hgetall(key)
            if data:
                data["metadata"] = json.loads(data.get("metadata", "{}"))
                return data
            return None
        except Exception as e:
            logger.error(f"Failed to get feature group: {e}")
            return None
    
    async def list_feature_groups(self) -> List[str]:
        """List all registered feature groups."""
        try:
            return list(await self.redis.smembers(f"{self.PREFIX_GROUP}index"))
        except Exception as e:
            logger.error(f"Failed to list feature groups: {e}")
            return []
    
    # =========================================================================
    # FEATURE VIEW OPERATIONS
    # =========================================================================
    
    async def cache_feature_view(
        self,
        view_id: str,
        entity_type: str,
        entity_id: str,
        features: Dict[str, Any],
        ttl_seconds: Optional[int] = None
    ) -> bool:
        """Cache computed feature view results."""
        try:
            key = f"{self.PREFIX_VIEW}{view_id}:{entity_type}:{entity_id}"
            ttl = ttl_seconds or settings.SERVING_CACHE_TTL_SECONDS
            
            await self.redis.setex(
                key,
                ttl,
                json.dumps(features, default=str)
            )
            return True
        except Exception as e:
            logger.error(f"Failed to cache feature view: {e}")
            return False
    
    async def get_cached_feature_view(
        self,
        view_id: str,
        entity_type: str,
        entity_id: str
    ) -> Optional[Dict[str, Any]]:
        """Get cached feature view results."""
        try:
            key = f"{self.PREFIX_VIEW}{view_id}:{entity_type}:{entity_id}"
            data = await self.redis.get(key)
            if data:
                return json.loads(data)
            return None
        except Exception as e:
            logger.error(f"Failed to get cached feature view: {e}")
            return None
    
    # =========================================================================
    # FEATURE STATISTICS
    # =========================================================================
    
    async def update_feature_statistics(
        self,
        feature_name: str,
        group_id: str,
        stats: Dict[str, Any]
    ) -> bool:
        """Update feature statistics in Redis."""
        try:
            key = f"{self.PREFIX_STATS}{group_id}:{feature_name}"
            stats["updated_at"] = datetime.utcnow().isoformat()
            await self.redis.hset(key, mapping={
                k: json.dumps(v) if isinstance(v, (list, dict)) else str(v)
                for k, v in stats.items()
            })
            await self.redis.expire(key, 86400 * 7)  # 7 day TTL
            return True
        except Exception as e:
            logger.error(f"Failed to update feature statistics: {e}")
            return False
    
    async def get_feature_statistics(
        self,
        feature_name: str,
        group_id: str
    ) -> Optional[Dict[str, Any]]:
        """Get feature statistics from Redis."""
        try:
            key = f"{self.PREFIX_STATS}{group_id}:{feature_name}"
            data = await self.redis.hgetall(key)
            if data:
                return {
                    k: json.loads(v) if v.startswith("[") or v.startswith("{") else v
                    for k, v in data.items()
                }
            return None
        except Exception as e:
            logger.error(f"Failed to get feature statistics: {e}")
            return None
    
    # =========================================================================
    # STREAMING FEATURES
    # =========================================================================
    
    async def publish_feature_update(
        self,
        entity_type: str,
        entity_id: str,
        features: Dict[str, Any]
    ) -> bool:
        """Publish feature update to stream for real-time consumers."""
        try:
            stream_key = f"{self.PREFIX_STREAM}{entity_type}"
            await self.redis.xadd(
                stream_key,
                {
                    "entity_id": entity_id,
                    "features": json.dumps(features, default=str),
                    "timestamp": datetime.utcnow().isoformat()
                },
                maxlen=10000  # Keep last 10k updates
            )
            return True
        except Exception as e:
            logger.error(f"Failed to publish feature update: {e}")
            return False
    
    async def subscribe_feature_updates(
        self,
        entity_type: str,
        callback,
        last_id: str = "0"
    ):
        """Subscribe to feature updates stream."""
        stream_key = f"{self.PREFIX_STREAM}{entity_type}"
        while True:
            try:
                messages = await self.redis.xread(
                    {stream_key: last_id},
                    count=100,
                    block=5000  # 5 second timeout
                )
                for stream, entries in messages:
                    for entry_id, data in entries:
                        last_id = entry_id
                        features = json.loads(data.get("features", "{}"))
                        await callback(
                            entity_id=data.get("entity_id"),
                            features=features,
                            timestamp=data.get("timestamp")
                        )
            except Exception as e:
                logger.error(f"Stream subscription error: {e}")
                await asyncio.sleep(1)
    
    # =========================================================================
    # MATERIALIZATION TRACKING
    # =========================================================================
    
    async def set_materialization_status(
        self,
        job_id: str,
        status: str,
        progress: Optional[float] = None,
        error: Optional[str] = None
    ) -> bool:
        """Set materialization job status."""
        try:
            key = f"{self.PREFIX_MATERIALIZATION}{job_id}"
            data = {
                "status": status,
                "updated_at": datetime.utcnow().isoformat()
            }
            if progress is not None:
                data["progress"] = str(progress)
            if error:
                data["error"] = error
            
            await self.redis.hset(key, mapping=data)
            await self.redis.expire(key, 86400)  # 24 hour TTL
            return True
        except Exception as e:
            logger.error(f"Failed to set materialization status: {e}")
            return False
    
    async def get_materialization_status(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get materialization job status."""
        try:
            key = f"{self.PREFIX_MATERIALIZATION}{job_id}"
            data = await self.redis.hgetall(key)
            if data and "progress" in data:
                data["progress"] = float(data["progress"])
            return data if data else None
        except Exception as e:
            logger.error(f"Failed to get materialization status: {e}")
            return None
    
    # =========================================================================
    # DISTRIBUTED LOCKING
    # =========================================================================
    
    async def acquire_lock(
        self,
        lock_name: str,
        ttl_seconds: int = 60
    ) -> bool:
        """Acquire a distributed lock."""
        try:
            key = f"{self.PREFIX_LOCK}{lock_name}"
            acquired = await self.redis.set(
                key,
                datetime.utcnow().isoformat(),
                nx=True,
                ex=ttl_seconds
            )
            return bool(acquired)
        except Exception as e:
            logger.error(f"Failed to acquire lock: {e}")
            return False
    
    async def release_lock(self, lock_name: str) -> bool:
        """Release a distributed lock."""
        try:
            key = f"{self.PREFIX_LOCK}{lock_name}"
            await self.redis.delete(key)
            return True
        except Exception as e:
            logger.error(f"Failed to release lock: {e}")
            return False
    
    # =========================================================================
    # CACHE OPERATIONS
    # =========================================================================
    
    async def cache_set(
        self,
        key: str,
        value: Any,
        ttl_seconds: Optional[int] = None
    ) -> bool:
        """Set value in cache."""
        try:
            cache_key = f"{self.PREFIX_CACHE}{key}"
            ttl = ttl_seconds or settings.SERVING_CACHE_TTL_SECONDS
            await self.redis.setex(
                cache_key,
                ttl,
                json.dumps(value, default=str)
            )
            return True
        except Exception as e:
            logger.error(f"Cache set failed: {e}")
            return False
    
    async def cache_get(self, key: str) -> Optional[Any]:
        """Get value from cache."""
        try:
            cache_key = f"{self.PREFIX_CACHE}{key}"
            data = await self.redis.get(cache_key)
            if data:
                return json.loads(data)
            return None
        except Exception as e:
            logger.error(f"Cache get failed: {e}")
            return None
    
    async def cache_delete(self, key: str) -> bool:
        """Delete value from cache."""
        try:
            cache_key = f"{self.PREFIX_CACHE}{key}"
            await self.redis.delete(cache_key)
            return True
        except Exception as e:
            logger.error(f"Cache delete failed: {e}")
            return False
    
    # =========================================================================
    # STATISTICS
    # =========================================================================
    
    async def get_online_store_stats(self) -> Dict[str, Any]:
        """Get online store statistics."""
        try:
            info = await self.redis.info()
            
            # Count keys by prefix
            entity_count = 0
            group_count = 0
            view_count = 0
            
            async for key in self.redis.scan_iter(f"{self.PREFIX_ENTITY}*", count=1000):
                entity_count += 1
            
            groups = await self.redis.smembers(f"{self.PREFIX_GROUP}index")
            group_count = len(groups)
            
            return {
                "connected": True,
                "used_memory_bytes": info.get("used_memory", 0),
                "used_memory_human": info.get("used_memory_human", "0B"),
                "total_keys": info.get("db13", {}).get("keys", 0) if "db13" in info else 0,
                "entity_count": entity_count,
                "group_count": group_count,
                "connected_clients": info.get("connected_clients", 0),
                "uptime_seconds": info.get("uptime_in_seconds", 0)
            }
        except Exception as e:
            logger.error(f"Failed to get online store stats: {e}")
            return {"connected": False, "error": str(e)}


# Global Redis client instance
redis_client = FeatureStoreRedisClient()


async def get_redis() -> FeatureStoreRedisClient:
    """Dependency for getting Redis client."""
    if not redis_client._connected:
        await redis_client.connect()
    return redis_client
