"""
IQ-167 V5.0 ULTRA - Feature Store Service - Serving Service

Business logic for low-latency feature serving to AI agents.
Optimized for sub-50ms response times.
"""

import time
import asyncio
from datetime import datetime
from typing import List, Optional, Dict, Any, Set
from dataclasses import dataclass
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from models import FeatureView, FeatureViewSource, FeatureGroup
from redis_client import FeatureStoreRedisClient
from config import get_settings, AGENT_FEATURE_NAMESPACES

settings = get_settings()
logger = logging.getLogger(__name__)


@dataclass
class ServingResult:
    """Result of feature serving request."""
    entity_type: str
    entity_id: str
    features: Dict[str, Any]
    found_count: int
    missing_count: int
    latency_ms: float
    cache_hit: bool


@dataclass
class BatchServingResult:
    """Result of batch feature serving request."""
    entity_type: str
    results: Dict[str, Dict[str, Any]]
    total_entities: int
    found_entities: int
    latency_ms: float


class ServingService:
    """
    Service for feature serving operations.
    
    Optimized for low-latency serving to AI agents with:
    - Multi-level caching
    - Batch retrieval optimization
    - Connection pooling
    - Async I/O
    """
    
    def __init__(self, redis: FeatureStoreRedisClient, db: AsyncSession = None):
        self.redis = redis
        self.db = db
        self._feature_view_cache: Dict[str, Dict[str, Any]] = {}
        self._cache_ttl = 60  # seconds
        self._cache_timestamps: Dict[str, float] = {}
    
    async def get_features(
        self,
        entity_type: str,
        entity_id: str,
        feature_names: Optional[List[str]] = None,
        timeout_ms: Optional[float] = None
    ) -> ServingResult:
        """
        Get features for a single entity.
        
        Optimized for minimal latency with:
        - Direct Redis access
        - Optional feature name filtering
        - Timeout handling
        """
        start_time = time.time()
        timeout_ms = timeout_ms or settings.SERVING_TIMEOUT_MS
        
        try:
            # Get features from online store
            features = await asyncio.wait_for(
                self.redis.get_feature_values(entity_type, entity_id, feature_names),
                timeout=timeout_ms / 1000
            )
            
            latency_ms = (time.time() - start_time) * 1000
            
            found_count = len(features) if features else 0
            missing_count = 0
            if feature_names:
                missing_count = len(feature_names) - found_count
            
            return ServingResult(
                entity_type=entity_type,
                entity_id=entity_id,
                features=features or {},
                found_count=found_count,
                missing_count=missing_count,
                latency_ms=round(latency_ms, 3),
                cache_hit=False  # Direct Redis access, no application cache
            )
            
        except asyncio.TimeoutError:
            latency_ms = (time.time() - start_time) * 1000
            logger.warning(f"Timeout getting features for {entity_type}/{entity_id}")
            
            return ServingResult(
                entity_type=entity_type,
                entity_id=entity_id,
                features={},
                found_count=0,
                missing_count=len(feature_names) if feature_names else 0,
                latency_ms=round(latency_ms, 3),
                cache_hit=False
            )
    
    async def get_features_batch(
        self,
        entity_type: str,
        entity_ids: List[str],
        feature_names: Optional[List[str]] = None,
        timeout_ms: Optional[float] = None
    ) -> BatchServingResult:
        """
        Get features for multiple entities.
        
        Uses Redis pipelines for efficient batch retrieval.
        """
        start_time = time.time()
        timeout_ms = timeout_ms or settings.SERVING_TIMEOUT_MS * 2  # Allow more time for batch
        
        try:
            results = await asyncio.wait_for(
                self.redis.get_feature_values_batch(entity_type, entity_ids, feature_names),
                timeout=timeout_ms / 1000
            )
            
            latency_ms = (time.time() - start_time) * 1000
            
            return BatchServingResult(
                entity_type=entity_type,
                results=results,
                total_entities=len(entity_ids),
                found_entities=len(results),
                latency_ms=round(latency_ms, 3)
            )
            
        except asyncio.TimeoutError:
            latency_ms = (time.time() - start_time) * 1000
            logger.warning(f"Timeout getting batch features for {entity_type}")
            
            return BatchServingResult(
                entity_type=entity_type,
                results={},
                total_entities=len(entity_ids),
                found_entities=0,
                latency_ms=round(latency_ms, 3)
            )
    
    async def get_features_by_view(
        self,
        feature_view_name: str,
        entity_id: str,
        use_cache: bool = True
    ) -> ServingResult:
        """
        Get features using a feature view definition.
        
        Combines features from multiple feature groups with caching.
        """
        start_time = time.time()
        
        # Check cache first
        cache_key = f"{feature_view_name}:{entity_id}"
        if use_cache:
            cached = await self.redis.get_cached_feature_view(
                feature_view_name, "entity", entity_id
            )
            if cached:
                latency_ms = (time.time() - start_time) * 1000
                return ServingResult(
                    entity_type="cached",
                    entity_id=entity_id,
                    features=cached,
                    found_count=len(cached),
                    missing_count=0,
                    latency_ms=round(latency_ms, 3),
                    cache_hit=True
                )
        
        # Get feature view definition (with local caching)
        view_config = await self._get_feature_view_config(feature_view_name)
        if not view_config:
            latency_ms = (time.time() - start_time) * 1000
            return ServingResult(
                entity_type="unknown",
                entity_id=entity_id,
                features={},
                found_count=0,
                missing_count=0,
                latency_ms=round(latency_ms, 3),
                cache_hit=False
            )
        
        # Collect features from all sources
        all_features = {}
        entity_type = view_config["entity_type"]
        
        for source in view_config["sources"]:
            source_features = await self.redis.get_feature_values(
                entity_type,
                entity_id,
                source.get("feature_names")
            )
            
            if source_features:
                # Apply aliases
                aliases = source.get("feature_aliases", {})
                for original, alias in aliases.items():
                    if original in source_features:
                        source_features[alias] = source_features.pop(original)
                
                all_features.update(source_features)
        
        # Cache the result
        if use_cache and all_features:
            await self.redis.cache_feature_view(
                feature_view_name,
                entity_type,
                entity_id,
                all_features,
                view_config.get("ttl_seconds")
            )
        
        latency_ms = (time.time() - start_time) * 1000
        
        return ServingResult(
            entity_type=entity_type,
            entity_id=entity_id,
            features=all_features,
            found_count=len(all_features),
            missing_count=0,
            latency_ms=round(latency_ms, 3),
            cache_hit=False
        )
    
    async def get_agent_features(
        self,
        agent_name: str,
        entity_id: str,
        entity_type: str = "asset"
    ) -> ServingResult:
        """
        Get features for a specific AI agent.
        
        Uses agent-specific feature namespaces for optimized retrieval.
        """
        start_time = time.time()
        
        if agent_name not in AGENT_FEATURE_NAMESPACES:
            latency_ms = (time.time() - start_time) * 1000
            return ServingResult(
                entity_type=entity_type,
                entity_id=entity_id,
                features={},
                found_count=0,
                missing_count=0,
                latency_ms=round(latency_ms, 3),
                cache_hit=False
            )
        
        agent_config = AGENT_FEATURE_NAMESPACES[agent_name]
        prefix = agent_config["prefix"]
        key_features = agent_config["key_features"]
        
        # Try prefixed features first
        prefixed_names = [f"{prefix}{f}" for f in key_features]
        prefixed_result = await self.redis.get_feature_values(
            entity_type, entity_id, prefixed_names
        )
        
        # Also try unprefixed
        unprefixed_result = await self.redis.get_feature_values(
            entity_type, entity_id, key_features
        )
        
        # Merge results
        features = {}
        if unprefixed_result:
            features.update(unprefixed_result)
        if prefixed_result:
            features.update(prefixed_result)
        
        latency_ms = (time.time() - start_time) * 1000
        
        return ServingResult(
            entity_type=entity_type,
            entity_id=entity_id,
            features=features,
            found_count=len(features),
            missing_count=len(key_features) - len(features),
            latency_ms=round(latency_ms, 3),
            cache_hit=False
        )
    
    async def _get_feature_view_config(self, view_name: str) -> Optional[Dict[str, Any]]:
        """Get feature view configuration with local caching."""
        # Check local cache
        now = time.time()
        if view_name in self._feature_view_cache:
            cache_time = self._cache_timestamps.get(view_name, 0)
            if now - cache_time < self._cache_ttl:
                return self._feature_view_cache[view_name]
        
        # Query database
        if not self.db:
            return None
        
        result = await self.db.execute(
            select(FeatureView)
            .options(selectinload(FeatureView.sources))
            .where(FeatureView.name == view_name)
        )
        feature_view = result.scalar_one_or_none()
        
        if not feature_view:
            return None
        
        config = {
            "name": feature_view.name,
            "entity_type": feature_view.entity_type,
            "ttl_seconds": feature_view.ttl_seconds,
            "sources": [
                {
                    "feature_group_id": str(s.feature_group_id),
                    "feature_names": s.feature_names,
                    "feature_aliases": s.feature_aliases
                }
                for s in feature_view.sources
            ]
        }
        
        # Update local cache
        self._feature_view_cache[view_name] = config
        self._cache_timestamps[view_name] = now
        
        return config
    
    async def write_features(
        self,
        entity_type: str,
        entity_id: str,
        features: Dict[str, Any],
        ttl_seconds: Optional[int] = None
    ) -> bool:
        """
        Write features to online store.
        
        Used for real-time feature updates from streaming sources.
        """
        success = await self.redis.set_feature_values(
            entity_type, entity_id, features, ttl_seconds
        )
        
        if success:
            # Publish update for streaming consumers
            await self.redis.publish_feature_update(entity_type, entity_id, features)
        
        return success
    
    async def write_features_batch(
        self,
        entity_type: str,
        entities: Dict[str, Dict[str, Any]],
        ttl_seconds: Optional[int] = None
    ) -> int:
        """
        Write features for multiple entities.
        
        Returns the number of successful writes.
        """
        success_count = 0
        
        for entity_id, features in entities.items():
            success = await self.redis.set_feature_values(
                entity_type, entity_id, features, ttl_seconds
            )
            if success:
                success_count += 1
        
        return success_count
    
    async def delete_features(
        self,
        entity_type: str,
        entity_id: str,
        feature_names: Optional[List[str]] = None
    ) -> bool:
        """Delete features from online store."""
        return await self.redis.delete_feature_values(
            entity_type, entity_id, feature_names
        )
    
    async def get_serving_stats(self) -> Dict[str, Any]:
        """Get serving statistics."""
        redis_stats = await self.redis.get_online_store_stats()
        
        return {
            "online_store": redis_stats,
            "local_cache": {
                "feature_views_cached": len(self._feature_view_cache),
                "cache_ttl_seconds": self._cache_ttl
            },
            "configuration": {
                "timeout_ms": settings.SERVING_TIMEOUT_MS,
                "max_features_per_request": settings.SERVING_MAX_FEATURES_PER_REQUEST,
                "cache_ttl_seconds": settings.SERVING_CACHE_TTL_SECONDS
            },
            "timestamp": datetime.utcnow().isoformat()
        }


class FeaturePreloader:
    """
    Preloader for frequently accessed features.
    
    Warms up the online store with commonly requested features
    to reduce cold start latency.
    """
    
    def __init__(self, serving_service: ServingService):
        self.serving = serving_service
        self._preloaded_entities: Set[str] = set()
    
    async def preload_entities(
        self,
        entity_type: str,
        entity_ids: List[str],
        feature_names: Optional[List[str]] = None
    ):
        """Preload features for a list of entities."""
        for entity_id in entity_ids:
            key = f"{entity_type}:{entity_id}"
            if key not in self._preloaded_entities:
                await self.serving.get_features(entity_type, entity_id, feature_names)
                self._preloaded_entities.add(key)
    
    async def preload_agent_features(
        self,
        agent_name: str,
        entity_ids: List[str]
    ):
        """Preload features for a specific agent."""
        for entity_id in entity_ids:
            await self.serving.get_agent_features(agent_name, entity_id)
    
    def clear_preload_cache(self):
        """Clear the preload tracking."""
        self._preloaded_entities.clear()
