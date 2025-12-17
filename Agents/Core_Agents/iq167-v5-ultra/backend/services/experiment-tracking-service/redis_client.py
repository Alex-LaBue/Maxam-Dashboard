"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Redis Client for Caching and Real-time Updates.
"""

import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Union
from uuid import UUID

import redis.asyncio as redis
from redis.asyncio.connection import ConnectionPool

from config import settings


class RedisClient:
    """Redis client for experiment tracking caching and pub/sub."""
    
    def __init__(self):
        self.pool: Optional[ConnectionPool] = None
        self.client: Optional[redis.Redis] = None
        
        # Key prefixes
        self.EXPERIMENT_PREFIX = "exp:"
        self.RUN_PREFIX = "run:"
        self.METRICS_PREFIX = "metrics:"
        self.STUDY_PREFIX = "study:"
        self.TRIAL_PREFIX = "trial:"
        self.LIVE_PREFIX = "live:"
        self.CACHE_PREFIX = "cache:"
    
    async def connect(self):
        """Initialize Redis connection pool."""
        self.pool = ConnectionPool.from_url(
            settings.REDIS_URL,
            max_connections=settings.REDIS_MAX_CONNECTIONS,
            decode_responses=True
        )
        self.client = redis.Redis(connection_pool=self.pool)
    
    async def disconnect(self):
        """Close Redis connections."""
        if self.client:
            await self.client.close()
        if self.pool:
            await self.pool.disconnect()
    
    async def ping(self) -> bool:
        """Check Redis connection."""
        try:
            return await self.client.ping()
        except Exception:
            return False
    
    # ================================================================
    # Experiment Caching
    # ================================================================
    
    async def cache_experiment(
        self,
        experiment_id: UUID,
        data: Dict[str, Any],
        ttl: int = None
    ):
        """Cache experiment data."""
        key = f"{self.EXPERIMENT_PREFIX}{experiment_id}"
        ttl = ttl or settings.CACHE_TTL_SECONDS
        await self.client.setex(key, ttl, json.dumps(data, default=str))
    
    async def get_cached_experiment(self, experiment_id: UUID) -> Optional[Dict[str, Any]]:
        """Get cached experiment data."""
        key = f"{self.EXPERIMENT_PREFIX}{experiment_id}"
        data = await self.client.get(key)
        return json.loads(data) if data else None
    
    async def invalidate_experiment(self, experiment_id: UUID):
        """Invalidate experiment cache."""
        key = f"{self.EXPERIMENT_PREFIX}{experiment_id}"
        await self.client.delete(key)
    
    # ================================================================
    # Run Tracking
    # ================================================================
    
    async def set_run_status(
        self,
        run_id: UUID,
        status: str,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """Set run status in Redis."""
        key = f"{self.RUN_PREFIX}{run_id}:status"
        data = {
            "status": status,
            "updated_at": datetime.utcnow().isoformat(),
            **(metadata or {})
        }
        await self.client.setex(key, 86400, json.dumps(data))  # 24h TTL
    
    async def get_run_status(self, run_id: UUID) -> Optional[Dict[str, Any]]:
        """Get run status from Redis."""
        key = f"{self.RUN_PREFIX}{run_id}:status"
        data = await self.client.get(key)
        return json.loads(data) if data else None
    
    async def set_active_run(self, run_id: UUID, experiment_id: UUID):
        """Mark run as active."""
        key = f"{self.LIVE_PREFIX}runs"
        await self.client.hset(key, str(run_id), json.dumps({
            "experiment_id": str(experiment_id),
            "started_at": datetime.utcnow().isoformat()
        }))
    
    async def remove_active_run(self, run_id: UUID):
        """Remove run from active list."""
        key = f"{self.LIVE_PREFIX}runs"
        await self.client.hdel(key, str(run_id))
    
    async def get_active_runs(self) -> Dict[str, Dict[str, Any]]:
        """Get all active runs."""
        key = f"{self.LIVE_PREFIX}runs"
        data = await self.client.hgetall(key)
        return {k: json.loads(v) for k, v in data.items()}
    
    # ================================================================
    # Live Metrics Streaming
    # ================================================================
    
    async def log_metric(
        self,
        run_id: UUID,
        key: str,
        value: float,
        step: Optional[int] = None,
        timestamp: Optional[datetime] = None
    ):
        """Log metric to Redis for live streaming."""
        metric_key = f"{self.METRICS_PREFIX}{run_id}:{key}"
        
        data = {
            "value": value,
            "step": step,
            "timestamp": (timestamp or datetime.utcnow()).isoformat()
        }
        
        # Add to sorted set for history
        score = step if step is not None else datetime.utcnow().timestamp()
        await self.client.zadd(metric_key, {json.dumps(data): score})
        
        # Trim to max size
        await self.client.zremrangebyrank(
            metric_key, 0, -settings.MAX_METRIC_HISTORY_SIZE - 1
        )
        
        # Set expiry
        await self.client.expire(metric_key, 86400 * 7)  # 7 days
        
        # Publish for live updates
        await self.client.publish(
            f"metrics:{run_id}",
            json.dumps({"key": key, **data})
        )
    
    async def get_metric_history(
        self,
        run_id: UUID,
        key: str,
        start: int = 0,
        end: int = -1
    ) -> List[Dict[str, Any]]:
        """Get metric history for a run."""
        metric_key = f"{self.METRICS_PREFIX}{run_id}:{key}"
        data = await self.client.zrange(metric_key, start, end)
        return [json.loads(d) for d in data]
    
    async def get_latest_metrics(self, run_id: UUID) -> Dict[str, float]:
        """Get latest value for all metrics of a run."""
        pattern = f"{self.METRICS_PREFIX}{run_id}:*"
        keys = []
        async for key in self.client.scan_iter(match=pattern):
            keys.append(key)
        
        latest = {}
        for key in keys:
            metric_name = key.split(":")[-1]
            data = await self.client.zrange(key, -1, -1)
            if data:
                latest[metric_name] = json.loads(data[0])["value"]
        
        return latest
    
    # ================================================================
    # Hyperparameter Study Tracking
    # ================================================================
    
    async def set_study_status(
        self,
        study_id: UUID,
        status: str,
        best_value: Optional[float] = None,
        best_params: Optional[Dict[str, Any]] = None
    ):
        """Set study status."""
        key = f"{self.STUDY_PREFIX}{study_id}:status"
        data = {
            "status": status,
            "best_value": best_value,
            "best_params": best_params,
            "updated_at": datetime.utcnow().isoformat()
        }
        await self.client.setex(key, 86400, json.dumps(data))
    
    async def get_study_status(self, study_id: UUID) -> Optional[Dict[str, Any]]:
        """Get study status."""
        key = f"{self.STUDY_PREFIX}{study_id}:status"
        data = await self.client.get(key)
        return json.loads(data) if data else None
    
    async def set_trial_status(
        self,
        trial_id: UUID,
        status: str,
        objective_value: Optional[float] = None
    ):
        """Set trial status."""
        key = f"{self.TRIAL_PREFIX}{trial_id}:status"
        data = {
            "status": status,
            "objective_value": objective_value,
            "updated_at": datetime.utcnow().isoformat()
        }
        await self.client.setex(key, 86400, json.dumps(data))
    
    async def get_pending_trials(self, study_id: UUID) -> List[str]:
        """Get pending trials for a study."""
        key = f"{self.STUDY_PREFIX}{study_id}:pending"
        return await self.client.lrange(key, 0, -1)
    
    async def add_pending_trial(self, study_id: UUID, trial_id: UUID):
        """Add trial to pending queue."""
        key = f"{self.STUDY_PREFIX}{study_id}:pending"
        await self.client.rpush(key, str(trial_id))
    
    async def pop_pending_trial(self, study_id: UUID) -> Optional[str]:
        """Pop next pending trial."""
        key = f"{self.STUDY_PREFIX}{study_id}:pending"
        return await self.client.lpop(key)
    
    # ================================================================
    # Leaderboard
    # ================================================================
    
    async def update_leaderboard(
        self,
        experiment_id: UUID,
        run_id: UUID,
        metric: str,
        value: float
    ):
        """Update experiment leaderboard."""
        key = f"{self.EXPERIMENT_PREFIX}{experiment_id}:leaderboard:{metric}"
        await self.client.zadd(key, {str(run_id): value})
        await self.client.expire(key, 86400 * 30)  # 30 days
    
    async def get_leaderboard(
        self,
        experiment_id: UUID,
        metric: str,
        ascending: bool = True,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """Get leaderboard for an experiment."""
        key = f"{self.EXPERIMENT_PREFIX}{experiment_id}:leaderboard:{metric}"
        
        if ascending:
            data = await self.client.zrange(key, 0, limit - 1, withscores=True)
        else:
            data = await self.client.zrevrange(key, 0, limit - 1, withscores=True)
        
        return [{"run_id": run_id, "value": score} for run_id, score in data]
    
    # ================================================================
    # Cache Utilities
    # ================================================================
    
    async def cache_set(
        self,
        key: str,
        value: Any,
        ttl: int = None
    ):
        """Set cache value."""
        cache_key = f"{self.CACHE_PREFIX}{key}"
        ttl = ttl or settings.CACHE_TTL_SECONDS
        await self.client.setex(cache_key, ttl, json.dumps(value, default=str))
    
    async def cache_get(self, key: str) -> Optional[Any]:
        """Get cache value."""
        cache_key = f"{self.CACHE_PREFIX}{key}"
        data = await self.client.get(cache_key)
        return json.loads(data) if data else None
    
    async def cache_delete(self, key: str):
        """Delete cache value."""
        cache_key = f"{self.CACHE_PREFIX}{key}"
        await self.client.delete(cache_key)
    
    async def cache_clear_pattern(self, pattern: str):
        """Clear cache keys matching pattern."""
        async for key in self.client.scan_iter(match=f"{self.CACHE_PREFIX}{pattern}"):
            await self.client.delete(key)
    
    # ================================================================
    # Pub/Sub
    # ================================================================
    
    async def publish(self, channel: str, message: Dict[str, Any]):
        """Publish message to channel."""
        await self.client.publish(channel, json.dumps(message, default=str))
    
    async def subscribe(self, channel: str):
        """Subscribe to channel."""
        pubsub = self.client.pubsub()
        await pubsub.subscribe(channel)
        return pubsub
    
    # ================================================================
    # Statistics
    # ================================================================
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get Redis statistics."""
        info = await self.client.info()
        
        # Count keys by prefix
        experiment_count = 0
        run_count = 0
        metrics_count = 0
        
        async for key in self.client.scan_iter(match=f"{self.EXPERIMENT_PREFIX}*"):
            experiment_count += 1
        async for key in self.client.scan_iter(match=f"{self.RUN_PREFIX}*"):
            run_count += 1
        async for key in self.client.scan_iter(match=f"{self.METRICS_PREFIX}*"):
            metrics_count += 1
        
        return {
            "connected": True,
            "redis_version": info.get("redis_version"),
            "used_memory": info.get("used_memory_human"),
            "connected_clients": info.get("connected_clients"),
            "cached_experiments": experiment_count,
            "tracked_runs": run_count,
            "metric_streams": metrics_count,
            "active_runs": len(await self.get_active_runs())
        }


# Global client instance
redis_client = RedisClient()
