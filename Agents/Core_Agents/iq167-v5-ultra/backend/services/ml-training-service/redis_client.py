"""
IQ-167 V5.0 ULTRA - ML Training Service Redis Client
Caching, job queuing, and distributed coordination.
"""

import json
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Set
from uuid import UUID

import redis.asyncio as redis

from config import settings

logger = logging.getLogger(__name__)


class RedisManager:
    """Redis manager for ML service caching and coordination."""
    
    def __init__(self):
        self.redis: Optional[redis.Redis] = None
        self.pubsub: Optional[redis.client.PubSub] = None
    
    async def initialize(self):
        """Initialize Redis connection."""
        self.redis = redis.from_url(
            settings.REDIS_URL,
            max_connections=settings.REDIS_MAX_CONNECTIONS,
            decode_responses=True
        )
        await self.redis.ping()
        logger.info("Redis connection established")
    
    async def close(self):
        """Close Redis connection."""
        if self.pubsub:
            await self.pubsub.close()
        if self.redis:
            await self.redis.close()
    
    # ============================================================
    # Job Queue Management
    # ============================================================
    
    async def enqueue_job(
        self,
        job_id: str,
        job_data: Dict[str, Any],
        priority: int = 0
    ):
        """Add job to the training queue."""
        key = "ml:jobs:queue"
        await self.redis.zadd(key, {job_id: priority})
        await self.redis.hset(f"ml:jobs:data:{job_id}", mapping={
            "data": json.dumps(job_data),
            "queued_at": datetime.utcnow().isoformat()
        })
    
    async def dequeue_job(self) -> Optional[Dict[str, Any]]:
        """Get next job from queue (highest priority first)."""
        key = "ml:jobs:queue"
        
        # Get highest priority job
        result = await self.redis.zrange(key, 0, 0, withscores=True)
        if not result:
            return None
        
        job_id, _ = result[0]
        
        # Remove from queue
        await self.redis.zrem(key, job_id)
        
        # Get job data
        data = await self.redis.hget(f"ml:jobs:data:{job_id}", "data")
        if data:
            return {"job_id": job_id, **json.loads(data)}
        return None
    
    async def get_queue_length(self) -> int:
        """Get number of jobs in queue."""
        return await self.redis.zcard("ml:jobs:queue")
    
    async def get_queue_position(self, job_id: str) -> Optional[int]:
        """Get position of job in queue."""
        rank = await self.redis.zrank("ml:jobs:queue", job_id)
        return rank + 1 if rank is not None else None
    
    # ============================================================
    # Job State Management
    # ============================================================
    
    async def set_job_state(
        self,
        job_id: str,
        state: str,
        metadata: Dict[str, Any] = None
    ):
        """Set job execution state."""
        key = f"ml:jobs:state:{job_id}"
        data = {
            "state": state,
            "updated_at": datetime.utcnow().isoformat()
        }
        if metadata:
            data["metadata"] = json.dumps(metadata)
        await self.redis.hset(key, mapping=data)
        await self.redis.expire(key, 86400 * 7)  # 7 days
    
    async def get_job_state(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get job state."""
        key = f"ml:jobs:state:{job_id}"
        data = await self.redis.hgetall(key)
        if data:
            result = {"state": data.get("state"), "updated_at": data.get("updated_at")}
            if "metadata" in data:
                result["metadata"] = json.loads(data["metadata"])
            return result
        return None
    
    async def update_job_heartbeat(self, job_id: str):
        """Update job heartbeat timestamp."""
        key = f"ml:jobs:heartbeat:{job_id}"
        await self.redis.set(key, datetime.utcnow().isoformat(), ex=300)
    
    async def get_job_heartbeat(self, job_id: str) -> Optional[datetime]:
        """Get last heartbeat for job."""
        key = f"ml:jobs:heartbeat:{job_id}"
        value = await self.redis.get(key)
        if value:
            return datetime.fromisoformat(value)
        return None
    
    async def get_stale_jobs(self, timeout_seconds: int = 300) -> List[str]:
        """Get jobs that haven't sent heartbeat recently."""
        # This would require scanning keys - in production use a sorted set
        pattern = "ml:jobs:heartbeat:*"
        stale_jobs = []
        threshold = datetime.utcnow() - timedelta(seconds=timeout_seconds)
        
        async for key in self.redis.scan_iter(pattern):
            value = await self.redis.get(key)
            if value:
                last_heartbeat = datetime.fromisoformat(value)
                if last_heartbeat < threshold:
                    job_id = key.split(":")[-1]
                    stale_jobs.append(job_id)
        
        return stale_jobs
    
    # ============================================================
    # Job Progress Tracking
    # ============================================================
    
    async def update_job_progress(
        self,
        job_id: str,
        progress: float,
        current_epoch: int = None,
        total_epochs: int = None,
        current_step: int = None,
        total_steps: int = None,
        metrics: Dict[str, float] = None
    ):
        """Update job training progress."""
        key = f"ml:jobs:progress:{job_id}"
        data = {
            "progress": progress,
            "updated_at": datetime.utcnow().isoformat()
        }
        if current_epoch is not None:
            data["current_epoch"] = current_epoch
        if total_epochs is not None:
            data["total_epochs"] = total_epochs
        if current_step is not None:
            data["current_step"] = current_step
        if total_steps is not None:
            data["total_steps"] = total_steps
        if metrics:
            data["metrics"] = json.dumps(metrics)
        
        await self.redis.hset(key, mapping=data)
        await self.redis.expire(key, 86400)
    
    async def get_job_progress(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get job progress."""
        key = f"ml:jobs:progress:{job_id}"
        data = await self.redis.hgetall(key)
        if data:
            result = {
                "progress": float(data.get("progress", 0)),
                "updated_at": data.get("updated_at")
            }
            for field in ["current_epoch", "total_epochs", "current_step", "total_steps"]:
                if field in data:
                    result[field] = int(data[field])
            if "metrics" in data:
                result["metrics"] = json.loads(data["metrics"])
            return result
        return None
    
    # ============================================================
    # Active Jobs Tracking
    # ============================================================
    
    async def add_active_job(self, job_id: str):
        """Add job to active jobs set."""
        await self.redis.sadd("ml:jobs:active", job_id)
    
    async def remove_active_job(self, job_id: str):
        """Remove job from active jobs set."""
        await self.redis.srem("ml:jobs:active", job_id)
    
    async def get_active_jobs(self) -> Set[str]:
        """Get all active job IDs."""
        return await self.redis.smembers("ml:jobs:active")
    
    async def get_active_job_count(self) -> int:
        """Get count of active jobs."""
        return await self.redis.scard("ml:jobs:active")
    
    # ============================================================
    # Experiment Caching
    # ============================================================
    
    async def cache_experiment(
        self,
        experiment_id: str,
        data: Dict[str, Any],
        ttl: int = 3600
    ):
        """Cache experiment data."""
        key = f"ml:experiments:{experiment_id}"
        await self.redis.setex(key, ttl, json.dumps(data))
    
    async def get_cached_experiment(self, experiment_id: str) -> Optional[Dict[str, Any]]:
        """Get cached experiment data."""
        key = f"ml:experiments:{experiment_id}"
        data = await self.redis.get(key)
        return json.loads(data) if data else None
    
    async def invalidate_experiment_cache(self, experiment_id: str):
        """Invalidate experiment cache."""
        await self.redis.delete(f"ml:experiments:{experiment_id}")
    
    # ============================================================
    # Model Registry Caching
    # ============================================================
    
    async def cache_model(
        self,
        model_name: str,
        data: Dict[str, Any],
        ttl: int = 3600
    ):
        """Cache model data."""
        key = f"ml:models:{model_name}"
        await self.redis.setex(key, ttl, json.dumps(data))
    
    async def get_cached_model(self, model_name: str) -> Optional[Dict[str, Any]]:
        """Get cached model data."""
        key = f"ml:models:{model_name}"
        data = await self.redis.get(key)
        return json.loads(data) if data else None
    
    async def cache_model_version(
        self,
        model_name: str,
        version: int,
        data: Dict[str, Any],
        ttl: int = 3600
    ):
        """Cache model version data."""
        key = f"ml:models:{model_name}:v{version}"
        await self.redis.setex(key, ttl, json.dumps(data))
    
    async def get_cached_model_version(
        self,
        model_name: str,
        version: int
    ) -> Optional[Dict[str, Any]]:
        """Get cached model version data."""
        key = f"ml:models:{model_name}:v{version}"
        data = await self.redis.get(key)
        return json.loads(data) if data else None
    
    async def invalidate_model_cache(self, model_name: str):
        """Invalidate all caches for a model."""
        pattern = f"ml:models:{model_name}*"
        async for key in self.redis.scan_iter(pattern):
            await self.redis.delete(key)
    
    # ============================================================
    # Feature Store Caching
    # ============================================================
    
    async def cache_features(
        self,
        feature_set: str,
        entity_id: str,
        features: Dict[str, Any],
        ttl: int = None
    ):
        """Cache feature values for online serving."""
        ttl = ttl or settings.ONLINE_STORE_TTL
        key = f"ml:features:{feature_set}:{entity_id}"
        await self.redis.setex(key, ttl, json.dumps(features))
    
    async def get_cached_features(
        self,
        feature_set: str,
        entity_id: str
    ) -> Optional[Dict[str, Any]]:
        """Get cached feature values."""
        key = f"ml:features:{feature_set}:{entity_id}"
        data = await self.redis.get(key)
        return json.loads(data) if data else None
    
    async def get_cached_features_batch(
        self,
        feature_set: str,
        entity_ids: List[str]
    ) -> Dict[str, Dict[str, Any]]:
        """Get cached features for multiple entities."""
        keys = [f"ml:features:{feature_set}:{eid}" for eid in entity_ids]
        values = await self.redis.mget(keys)
        
        result = {}
        for entity_id, value in zip(entity_ids, values):
            if value:
                result[entity_id] = json.loads(value)
        
        return result
    
    # ============================================================
    # Distributed Locks
    # ============================================================
    
    async def acquire_lock(
        self,
        lock_name: str,
        timeout: int = 30,
        retry_interval: float = 0.1,
        max_retries: int = 100
    ) -> bool:
        """Acquire a distributed lock."""
        key = f"ml:locks:{lock_name}"
        lock_value = datetime.utcnow().isoformat()
        
        for _ in range(max_retries):
            acquired = await self.redis.set(
                key, lock_value, nx=True, ex=timeout
            )
            if acquired:
                return True
            await asyncio.sleep(retry_interval)
        
        return False
    
    async def release_lock(self, lock_name: str):
        """Release a distributed lock."""
        key = f"ml:locks:{lock_name}"
        await self.redis.delete(key)
    
    # ============================================================
    # Pub/Sub for Real-time Events
    # ============================================================
    
    async def publish_event(self, channel: str, event: Dict[str, Any]):
        """Publish event to channel."""
        await self.redis.publish(f"ml:events:{channel}", json.dumps(event))
    
    async def subscribe_events(self, channels: List[str]):
        """Subscribe to event channels."""
        self.pubsub = self.redis.pubsub()
        await self.pubsub.subscribe(*[f"ml:events:{c}" for c in channels])
    
    async def get_event(self) -> Optional[Dict[str, Any]]:
        """Get next event from subscription."""
        if self.pubsub:
            message = await self.pubsub.get_message(ignore_subscribe_messages=True)
            if message and message["type"] == "message":
                return json.loads(message["data"])
        return None
    
    # ============================================================
    # Metrics Aggregation
    # ============================================================
    
    async def increment_metric(self, metric_name: str, value: int = 1):
        """Increment a counter metric."""
        key = f"ml:metrics:{metric_name}"
        await self.redis.incrby(key, value)
    
    async def get_metric(self, metric_name: str) -> int:
        """Get metric value."""
        key = f"ml:metrics:{metric_name}"
        value = await self.redis.get(key)
        return int(value) if value else 0
    
    async def record_metric_sample(
        self,
        metric_name: str,
        value: float,
        max_samples: int = 1000
    ):
        """Record a metric sample for aggregation."""
        key = f"ml:metrics:samples:{metric_name}"
        await self.redis.lpush(key, value)
        await self.redis.ltrim(key, 0, max_samples - 1)
    
    async def get_metric_samples(
        self,
        metric_name: str,
        count: int = 100
    ) -> List[float]:
        """Get recent metric samples."""
        key = f"ml:metrics:samples:{metric_name}"
        values = await self.redis.lrange(key, 0, count - 1)
        return [float(v) for v in values]


# Import asyncio for the acquire_lock method
import asyncio

# Global instance
redis_manager = RedisManager()
