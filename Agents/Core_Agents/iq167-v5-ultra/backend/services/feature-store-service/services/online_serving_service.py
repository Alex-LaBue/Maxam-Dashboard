"""
IQ-167 V5.0 ULTRA - Feature Store Service
Online Serving Service - Real-time low-latency feature serving.
"""

import logging
import time
from datetime import datetime
from typing import List, Optional, Dict, Any, Tuple
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from models import FeatureView, FeatureSet, Feature
from redis_client import redis_manager
from config import settings

logger = logging.getLogger(__name__)


class OnlineServingService:
    """Service for real-time feature serving operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ================================================================
    # Feature Retrieval
    # ================================================================
    
    async def get_online_features(
        self,
        feature_view_name: str,
        entity_keys: List[str],
        feature_names: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Get features from online store for one or more entities.
        This is the primary low-latency serving method.
        """
        start_time = time.time()
        
        # Get feature view
        result = await self.db.execute(
            select(FeatureView).where(FeatureView.name == feature_view_name)
        )
        view = result.scalar_one_or_none()
        
        if not view:
            raise ValueError(f"Feature view '{feature_view_name}' not found")
        
        if not view.online_enabled:
            raise ValueError("Online serving not enabled for this view")
        
        # Get features from Redis
        if len(entity_keys) == 1:
            data = await redis_manager.get_online_features(
                str(view.id),
                entity_keys[0],
                feature_names
            )
            
            results = [{
                "entity_key": entity_keys[0],
                "features": data["features"] if data else {},
                "event_timestamp": data["event_timestamp"] if data else None,
                "found": data is not None
            }]
        else:
            batch_data = await redis_manager.get_online_features_batch(
                str(view.id),
                entity_keys,
                feature_names
            )
            
            results = [
                {
                    "entity_key": ek,
                    "features": data["features"] if data else {},
                    "event_timestamp": data["event_timestamp"] if data else None,
                    "found": data is not None
                }
                for ek, data in batch_data.items()
            ]
        
        # Track serving statistics
        await redis_manager.increment_serving_count(str(view.id))
        
        latency_ms = (time.time() - start_time) * 1000
        
        return {
            "feature_view": feature_view_name,
            "results": results,
            "latency_ms": round(latency_ms, 2)
        }
    
    async def get_online_features_batch(
        self,
        requests: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Get features from multiple feature views in a single request.
        Optimized for serving multiple feature sets to ML models.
        """
        all_results = []
        
        for req in requests:
            try:
                result = await self.get_online_features(
                    req["feature_view_name"],
                    req["entity_keys"],
                    req.get("feature_names")
                )
                all_results.append(result)
            except Exception as e:
                all_results.append({
                    "feature_view": req["feature_view_name"],
                    "error": str(e),
                    "results": []
                })
        
        return all_results
    
    # ================================================================
    # Feature Writing
    # ================================================================
    
    async def write_online_features(
        self,
        feature_view_id: str,
        entity_key: str,
        features: Dict[str, Any],
        event_timestamp: Optional[datetime] = None
    ) -> bool:
        """Write features to online store."""
        # Validate feature view
        result = await self.db.execute(
            select(FeatureView).where(FeatureView.id == UUID(feature_view_id))
        )
        view = result.scalar_one_or_none()
        
        if not view:
            raise ValueError("Feature view not found")
        
        if not view.online_enabled:
            raise ValueError("Online store not enabled for this view")
        
        # Get TTL from feature set
        ttl = None
        if view.feature_set_id:
            fs_result = await self.db.execute(
                select(FeatureSet).where(FeatureSet.id == view.feature_set_id)
            )
            fs = fs_result.scalar_one_or_none()
            if fs:
                ttl = fs.ttl_seconds
        
        return await redis_manager.set_online_features(
            feature_view_id,
            entity_key,
            features,
            event_timestamp or datetime.utcnow(),
            ttl
        )
    
    async def write_online_features_batch(
        self,
        feature_view_id: str,
        rows: List[Dict[str, Any]],
        entity_key_column: str,
        event_timestamp_column: Optional[str] = None
    ) -> int:
        """Batch write features to online store."""
        # Validate feature view
        result = await self.db.execute(
            select(FeatureView).where(FeatureView.id == UUID(feature_view_id))
        )
        view = result.scalar_one_or_none()
        
        if not view:
            raise ValueError("Feature view not found")
        
        # Get TTL
        ttl = None
        if view.feature_set_id:
            fs_result = await self.db.execute(
                select(FeatureSet).where(FeatureSet.id == view.feature_set_id)
            )
            fs = fs_result.scalar_one_or_none()
            if fs:
                ttl = fs.ttl_seconds
        
        # Prepare batch
        features_batch = []
        for row in rows:
            entity_key = str(row.get(entity_key_column))
            if not entity_key:
                continue
            
            # Get timestamp
            if event_timestamp_column and event_timestamp_column in row:
                ts = row[event_timestamp_column]
                if isinstance(ts, str):
                    ts = datetime.fromisoformat(ts)
            else:
                ts = datetime.utcnow()
            
            # Get features
            features = {
                k: v for k, v in row.items()
                if k not in [entity_key_column, event_timestamp_column]
            }
            
            features_batch.append((entity_key, features, ts))
        
        return await redis_manager.set_online_features_batch(
            feature_view_id,
            features_batch,
            ttl
        )
    
    # ================================================================
    # Store Management
    # ================================================================
    
    async def get_online_store_size(
        self,
        feature_view_id: Optional[str] = None
    ) -> int:
        """Get number of entries in online store."""
        return await redis_manager.get_online_store_size(feature_view_id)
    
    async def get_online_store_keys(
        self,
        feature_view_id: str,
        limit: int = 1000
    ) -> List[str]:
        """Get entity keys in online store."""
        return await redis_manager.get_online_store_keys(feature_view_id, limit)
    
    async def clear_online_store(self, feature_view_id: str) -> int:
        """Clear all entries for a feature view."""
        return await redis_manager.clear_online_store(feature_view_id)
    
    async def delete_online_entity(
        self,
        feature_view_id: str,
        entity_key: str
    ) -> bool:
        """Delete a single entity from online store."""
        return await redis_manager.delete_online_features(feature_view_id, entity_key)
    
    # ================================================================
    # Serving Statistics
    # ================================================================
    
    async def get_serving_stats(
        self,
        feature_view_id: str,
        hours: int = 24
    ) -> Dict[str, Any]:
        """Get serving statistics for a feature view."""
        hourly_stats = await redis_manager.get_serving_stats(feature_view_id, hours)
        total_requests = sum(hourly_stats.values())
        
        return {
            "feature_view_id": feature_view_id,
            "period_hours": hours,
            "total_requests": total_requests,
            "hourly_breakdown": hourly_stats,
            "avg_requests_per_hour": total_requests / max(hours, 1)
        }
    
    # ================================================================
    # TTL Management
    # ================================================================
    
    async def get_feature_ttl(
        self,
        feature_view_id: str,
        entity_key: str
    ) -> Dict[str, Any]:
        """Get TTL for a feature entry."""
        key = f"feature:online:{feature_view_id}:{entity_key}"
        
        try:
            ttl = await redis_manager.client.ttl(key)
            
            if ttl == -2:
                return {"entity_key": entity_key, "exists": False, "ttl_seconds": None}
            elif ttl == -1:
                return {"entity_key": entity_key, "exists": True, "ttl_seconds": None, "no_expiry": True}
            else:
                return {"entity_key": entity_key, "exists": True, "ttl_seconds": ttl}
        except Exception as e:
            logger.error(f"Error getting TTL: {e}")
            raise
    
    async def update_feature_ttl(
        self,
        feature_view_id: str,
        entity_key: str,
        ttl_seconds: int
    ) -> bool:
        """Update TTL for a feature entry."""
        key = f"feature:online:{feature_view_id}:{entity_key}"
        
        try:
            result = await redis_manager.client.expire(key, ttl_seconds)
            return bool(result)
        except Exception as e:
            logger.error(f"Error updating TTL: {e}")
            return False
    
    # ================================================================
    # Health & Metrics
    # ================================================================
    
    async def get_health(self) -> Dict[str, Any]:
        """Get online store health status."""
        return await redis_manager.health_check()
    
    async def get_metrics(self) -> Dict[str, Any]:
        """Get online store metrics."""
        health = await redis_manager.health_check()
        size = await self.get_online_store_size()
        
        return {
            "status": health["status"],
            "latency_ms": health.get("latency_ms"),
            "connected_clients": health.get("connected_clients"),
            "used_memory": health.get("used_memory"),
            "total_entries": size
        }
    
    # ================================================================
    # Feature Vector Assembly
    # ================================================================
    
    async def assemble_feature_vector(
        self,
        feature_view_names: List[str],
        entity_keys: Dict[str, str],
        feature_names: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Assemble a feature vector from multiple feature views.
        Useful for model inference.
        """
        all_features = {}
        missing_features = []
        
        for view_name in feature_view_names:
            # Get view
            result = await self.db.execute(
                select(FeatureView).where(FeatureView.name == view_name)
            )
            view = result.scalar_one_or_none()
            
            if not view:
                missing_features.append(f"View not found: {view_name}")
                continue
            
            # Determine entity key for this view
            entity_key = None
            for col in view.entity_columns:
                if col in entity_keys:
                    entity_key = entity_keys[col]
                    break
            
            if not entity_key:
                missing_features.append(f"No entity key for: {view_name}")
                continue
            
            # Get features
            data = await redis_manager.get_online_features(
                str(view.id),
                entity_key,
                feature_names
            )
            
            if data:
                all_features.update(data["features"])
            else:
                missing_features.append(f"No data for: {view_name}")
        
        return {
            "features": all_features,
            "feature_count": len(all_features),
            "missing": missing_features,
            "complete": len(missing_features) == 0
        }
