"""
IQ-167 V5.0 ULTRA - Model Registry Service
Redis client for caching and real-time operations.
"""

import asyncio
import json
import logging
import pickle
import zlib
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Union
from uuid import UUID

import redis.asyncio as redis

from config import settings

logger = logging.getLogger(__name__)


class ModelRegistryRedisManager:
    """Redis manager for model registry operations."""
    
    # Key prefixes
    MODEL_PREFIX = "model:"
    VERSION_PREFIX = "version:"
    DEPLOYMENT_PREFIX = "deployment:"
    ENDPOINT_PREFIX = "endpoint:"
    PREDICTION_CACHE_PREFIX = "pred:"
    METRICS_PREFIX = "metrics:"
    LOCK_PREFIX = "lock:"
    AB_TEST_PREFIX = "abtest:"
    ROUTING_PREFIX = "routing:"
    
    def __init__(self):
        self._pool: Optional[redis.ConnectionPool] = None
        self._client: Optional[redis.Redis] = None
    
    async def connect(self):
        """Initialize Redis connection."""
        if self._client is None:
            self._pool = redis.ConnectionPool.from_url(
                settings.REDIS_URL,
                max_connections=settings.REDIS_MAX_CONNECTIONS,
                socket_timeout=settings.REDIS_SOCKET_TIMEOUT,
                retry_on_timeout=settings.REDIS_RETRY_ON_TIMEOUT
            )
            self._client = redis.Redis(connection_pool=self._pool)
            logger.info("Connected to Redis")
    
    async def disconnect(self):
        """Close Redis connection."""
        if self._client:
            await self._client.close()
            self._client = None
        if self._pool:
            await self._pool.disconnect()
            self._pool = None
        logger.info("Disconnected from Redis")
    
    async def get_client(self) -> redis.Redis:
        """Get Redis client, connecting if necessary."""
        if self._client is None:
            await self.connect()
        return self._client
    
    # ================================================================
    # Model Metadata Cache
    # ================================================================
    
    async def cache_model_metadata(
        self,
        model_id: str,
        metadata: Dict[str, Any],
        ttl: int = 3600
    ) -> bool:
        """Cache model metadata."""
        try:
            client = await self.get_client()
            key = f"{self.MODEL_PREFIX}{model_id}:metadata"
            
            data = json.dumps(metadata, default=str)
            await client.setex(key, ttl, data)
            return True
        except Exception as e:
            logger.error(f"Failed to cache model metadata: {e}")
            return False
    
    async def get_model_metadata(self, model_id: str) -> Optional[Dict[str, Any]]:
        """Get cached model metadata."""
        try:
            client = await self.get_client()
            key = f"{self.MODEL_PREFIX}{model_id}:metadata"
            
            data = await client.get(key)
            if data:
                return json.loads(data)
            return None
        except Exception as e:
            logger.error(f"Failed to get model metadata: {e}")
            return None
    
    async def invalidate_model_cache(self, model_id: str) -> bool:
        """Invalidate all cache entries for a model."""
        try:
            client = await self.get_client()
            pattern = f"{self.MODEL_PREFIX}{model_id}:*"
            
            cursor = 0
            deleted = 0
            while True:
                cursor, keys = await client.scan(cursor, match=pattern, count=100)
                if keys:
                    await client.delete(*keys)
                    deleted += len(keys)
                if cursor == 0:
                    break
            
            return True
        except Exception as e:
            logger.error(f"Failed to invalidate model cache: {e}")
            return False
    
    # ================================================================
    # Version Cache
    # ================================================================
    
    async def cache_version_metadata(
        self,
        version_id: str,
        metadata: Dict[str, Any],
        ttl: int = 3600
    ) -> bool:
        """Cache version metadata."""
        try:
            client = await self.get_client()
            key = f"{self.VERSION_PREFIX}{version_id}:metadata"
            
            data = json.dumps(metadata, default=str)
            await client.setex(key, ttl, data)
            return True
        except Exception as e:
            logger.error(f"Failed to cache version metadata: {e}")
            return False
    
    async def get_version_metadata(self, version_id: str) -> Optional[Dict[str, Any]]:
        """Get cached version metadata."""
        try:
            client = await self.get_client()
            key = f"{self.VERSION_PREFIX}{version_id}:metadata"
            
            data = await client.get(key)
            if data:
                return json.loads(data)
            return None
        except Exception as e:
            logger.error(f"Failed to get version metadata: {e}")
            return None
    
    async def get_production_version(self, model_id: str) -> Optional[str]:
        """Get the production version ID for a model."""
        try:
            client = await self.get_client()
            key = f"{self.MODEL_PREFIX}{model_id}:production_version"
            return await client.get(key)
        except Exception as e:
            logger.error(f"Failed to get production version: {e}")
            return None
    
    async def set_production_version(
        self,
        model_id: str,
        version_id: str
    ) -> bool:
        """Set the production version for a model."""
        try:
            client = await self.get_client()
            key = f"{self.MODEL_PREFIX}{model_id}:production_version"
            await client.set(key, version_id)
            return True
        except Exception as e:
            logger.error(f"Failed to set production version: {e}")
            return False
    
    # ================================================================
    # Prediction Cache
    # ================================================================
    
    async def cache_prediction(
        self,
        endpoint_id: str,
        input_hash: str,
        prediction: Dict[str, Any],
        ttl: Optional[int] = None
    ) -> bool:
        """Cache a prediction result."""
        try:
            client = await self.get_client()
            key = f"{self.PREDICTION_CACHE_PREFIX}{endpoint_id}:{input_hash}"
            
            ttl = ttl or settings.PREDICTION_CACHE_TTL_SECONDS
            
            # Compress for large predictions
            data = json.dumps(prediction, default=str)
            if len(data) > 1024:
                data = zlib.compress(data.encode())
                await client.setex(key + ":compressed", ttl, data)
            else:
                await client.setex(key, ttl, data)
            
            return True
        except Exception as e:
            logger.error(f"Failed to cache prediction: {e}")
            return False
    
    async def get_cached_prediction(
        self,
        endpoint_id: str,
        input_hash: str
    ) -> Optional[Dict[str, Any]]:
        """Get cached prediction."""
        try:
            client = await self.get_client()
            
            # Try compressed first
            compressed_key = f"{self.PREDICTION_CACHE_PREFIX}{endpoint_id}:{input_hash}:compressed"
            data = await client.get(compressed_key)
            if data:
                decompressed = zlib.decompress(data).decode()
                return json.loads(decompressed)
            
            # Try uncompressed
            key = f"{self.PREDICTION_CACHE_PREFIX}{endpoint_id}:{input_hash}"
            data = await client.get(key)
            if data:
                return json.loads(data)
            
            return None
        except Exception as e:
            logger.error(f"Failed to get cached prediction: {e}")
            return None
    
    # ================================================================
    # Endpoint Routing
    # ================================================================
    
    async def set_endpoint_routing(
        self,
        model_id: str,
        routing_config: Dict[str, Any]
    ) -> bool:
        """Set endpoint routing configuration (for A/B testing)."""
        try:
            client = await self.get_client()
            key = f"{self.ROUTING_PREFIX}{model_id}"
            
            data = json.dumps(routing_config, default=str)
            await client.set(key, data)
            return True
        except Exception as e:
            logger.error(f"Failed to set endpoint routing: {e}")
            return False
    
    async def get_endpoint_routing(self, model_id: str) -> Optional[Dict[str, Any]]:
        """Get endpoint routing configuration."""
        try:
            client = await self.get_client()
            key = f"{self.ROUTING_PREFIX}{model_id}"
            
            data = await client.get(key)
            if data:
                return json.loads(data)
            return None
        except Exception as e:
            logger.error(f"Failed to get endpoint routing: {e}")
            return None
    
    # ================================================================
    # A/B Test State
    # ================================================================
    
    async def update_ab_test_counts(
        self,
        test_id: str,
        variant: str  # "control" or "treatment"
    ) -> bool:
        """Increment A/B test request count."""
        try:
            client = await self.get_client()
            key = f"{self.AB_TEST_PREFIX}{test_id}:{variant}_count"
            await client.incr(key)
            return True
        except Exception as e:
            logger.error(f"Failed to update A/B test counts: {e}")
            return False
    
    async def get_ab_test_counts(self, test_id: str) -> Dict[str, int]:
        """Get A/B test request counts."""
        try:
            client = await self.get_client()
            
            control_key = f"{self.AB_TEST_PREFIX}{test_id}:control_count"
            treatment_key = f"{self.AB_TEST_PREFIX}{test_id}:treatment_count"
            
            control = await client.get(control_key)
            treatment = await client.get(treatment_key)
            
            return {
                "control": int(control) if control else 0,
                "treatment": int(treatment) if treatment else 0
            }
        except Exception as e:
            logger.error(f"Failed to get A/B test counts: {e}")
            return {"control": 0, "treatment": 0}
    
    # ================================================================
    # Metrics Tracking
    # ================================================================
    
    async def record_inference_latency(
        self,
        endpoint_id: str,
        latency_ms: float
    ) -> bool:
        """Record inference latency for monitoring."""
        try:
            client = await self.get_client()
            
            # Use sorted set for latency distribution
            key = f"{self.METRICS_PREFIX}{endpoint_id}:latency"
            timestamp = datetime.utcnow().timestamp()
            
            # Add latency with timestamp as score
            await client.zadd(key, {f"{latency_ms}:{timestamp}": timestamp})
            
            # Keep only last hour of data
            cutoff = (datetime.utcnow() - timedelta(hours=1)).timestamp()
            await client.zremrangebyscore(key, "-inf", cutoff)
            
            return True
        except Exception as e:
            logger.error(f"Failed to record inference latency: {e}")
            return False
    
    async def get_latency_stats(self, endpoint_id: str) -> Dict[str, float]:
        """Get latency statistics for an endpoint."""
        try:
            client = await self.get_client()
            key = f"{self.METRICS_PREFIX}{endpoint_id}:latency"
            
            # Get all latency values
            data = await client.zrange(key, 0, -1)
            if not data:
                return {"p50": 0, "p95": 0, "p99": 0, "avg": 0, "count": 0}
            
            latencies = [float(d.decode().split(":")[0]) for d in data]
            latencies.sort()
            
            n = len(latencies)
            return {
                "p50": latencies[int(n * 0.50)],
                "p95": latencies[int(n * 0.95)] if n > 20 else latencies[-1],
                "p99": latencies[int(n * 0.99)] if n > 100 else latencies[-1],
                "avg": sum(latencies) / n,
                "count": n
            }
        except Exception as e:
            logger.error(f"Failed to get latency stats: {e}")
            return {"p50": 0, "p95": 0, "p99": 0, "avg": 0, "count": 0}
    
    async def increment_request_count(
        self,
        endpoint_id: str,
        is_error: bool = False
    ) -> bool:
        """Increment request counters."""
        try:
            client = await self.get_client()
            
            # Total requests
            total_key = f"{self.METRICS_PREFIX}{endpoint_id}:total_requests"
            await client.incr(total_key)
            
            # Error count
            if is_error:
                error_key = f"{self.METRICS_PREFIX}{endpoint_id}:error_count"
                await client.incr(error_key)
            
            # Hourly breakdown
            hour = datetime.utcnow().strftime("%Y%m%d%H")
            hourly_key = f"{self.METRICS_PREFIX}{endpoint_id}:hourly:{hour}"
            await client.incr(hourly_key)
            await client.expire(hourly_key, 86400 * 7)  # Keep for 7 days
            
            return True
        except Exception as e:
            logger.error(f"Failed to increment request count: {e}")
            return False
    
    async def get_request_stats(self, endpoint_id: str) -> Dict[str, int]:
        """Get request statistics."""
        try:
            client = await self.get_client()
            
            total_key = f"{self.METRICS_PREFIX}{endpoint_id}:total_requests"
            error_key = f"{self.METRICS_PREFIX}{endpoint_id}:error_count"
            
            total = await client.get(total_key)
            errors = await client.get(error_key)
            
            return {
                "total_requests": int(total) if total else 0,
                "error_count": int(errors) if errors else 0
            }
        except Exception as e:
            logger.error(f"Failed to get request stats: {e}")
            return {"total_requests": 0, "error_count": 0}
    
    # ================================================================
    # Distributed Locking
    # ================================================================
    
    async def acquire_lock(
        self,
        lock_name: str,
        ttl: int = 30,
        retry_count: int = 3,
        retry_delay: float = 0.5
    ) -> bool:
        """Acquire a distributed lock."""
        try:
            client = await self.get_client()
            key = f"{self.LOCK_PREFIX}{lock_name}"
            
            for _ in range(retry_count):
                acquired = await client.set(key, "1", nx=True, ex=ttl)
                if acquired:
                    return True
                await asyncio.sleep(retry_delay)
            
            return False
        except Exception as e:
            logger.error(f"Failed to acquire lock: {e}")
            return False
    
    async def release_lock(self, lock_name: str) -> bool:
        """Release a distributed lock."""
        try:
            client = await self.get_client()
            key = f"{self.LOCK_PREFIX}{lock_name}"
            await client.delete(key)
            return True
        except Exception as e:
            logger.error(f"Failed to release lock: {e}")
            return False
    
    # ================================================================
    # Deployment State
    # ================================================================
    
    async def set_deployment_status(
        self,
        deployment_id: str,
        status: str
    ) -> bool:
        """Set deployment status in cache."""
        try:
            client = await self.get_client()
            key = f"{self.DEPLOYMENT_PREFIX}{deployment_id}:status"
            await client.set(key, status)
            return True
        except Exception as e:
            logger.error(f"Failed to set deployment status: {e}")
            return False
    
    async def get_deployment_status(self, deployment_id: str) -> Optional[str]:
        """Get cached deployment status."""
        try:
            client = await self.get_client()
            key = f"{self.DEPLOYMENT_PREFIX}{deployment_id}:status"
            result = await client.get(key)
            return result.decode() if result else None
        except Exception as e:
            logger.error(f"Failed to get deployment status: {e}")
            return None
    
    # ================================================================
    # Health Check
    # ================================================================
    
    async def health_check(self) -> Dict[str, Any]:
        """Check Redis connection health."""
        try:
            client = await self.get_client()
            
            # Ping
            start = datetime.utcnow()
            await client.ping()
            latency_ms = (datetime.utcnow() - start).total_seconds() * 1000
            
            # Get info
            info = await client.info()
            
            return {
                "status": "healthy",
                "latency_ms": round(latency_ms, 2),
                "connected_clients": info.get("connected_clients", 0),
                "used_memory": info.get("used_memory_human", "unknown"),
                "uptime_days": info.get("uptime_in_days", 0)
            }
        except Exception as e:
            logger.error(f"Redis health check failed: {e}")
            return {
                "status": "unhealthy",
                "error": str(e)
            }


# Global instance
redis_manager = ModelRegistryRedisManager()
