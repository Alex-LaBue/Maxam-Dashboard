"""
IQ-167 V5.0 ULTRA - Feature Service
Feature store for online and offline feature serving.
"""

import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID, uuid4

from sqlalchemy import select, update, and_, func, or_, delete
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from models import (
    FeatureSet, Feature, FeatureValue, FeatureType, FeatureStatus
)
from redis_client import redis_manager

logger = logging.getLogger(__name__)


class FeatureService:
    """Service for feature store operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ============================================================
    # Feature Set Management
    # ============================================================
    
    async def create_feature_set(
        self,
        name: str,
        entity_name: str,
        description: str = None,
        entity_id_column: str = "entity_id",
        timestamp_column: str = "event_timestamp",
        ttl_days: int = None,
        source_type: str = "batch",
        source_config: Dict[str, Any] = None,
        computation_mode: str = "batch",
        schedule: str = None,
        tags: List[str] = None,
        metadata: Dict[str, Any] = None,
        owner_id: UUID = None
    ) -> FeatureSet:
        """Create a new feature set."""
        # Check for duplicate name
        existing = await self.get_feature_set_by_name(name)
        if existing:
            raise ValueError(f"Feature set '{name}' already exists")
        
        feature_set = FeatureSet(
            id=uuid4(),
            name=name,
            description=description,
            entity_name=entity_name,
            entity_id_column=entity_id_column,
            timestamp_column=timestamp_column,
            ttl_days=ttl_days,
            source_type=source_type,
            source_config=source_config or {},
            computation_mode=computation_mode,
            schedule=schedule,
            tags=tags or [],
            metadata=metadata or {},
            owner_id=owner_id,
            created_at=datetime.utcnow()
        )
        
        self.db.add(feature_set)
        await self.db.flush()
        
        logger.info(f"Created feature set: {feature_set.id} - {name}")
        return feature_set
    
    async def get_feature_set(self, feature_set_id: UUID) -> Optional[FeatureSet]:
        """Get feature set by ID."""
        result = await self.db.execute(
            select(FeatureSet).where(FeatureSet.id == feature_set_id)
        )
        return result.scalar_one_or_none()
    
    async def get_feature_set_by_name(self, name: str) -> Optional[FeatureSet]:
        """Get feature set by name."""
        result = await self.db.execute(
            select(FeatureSet).where(FeatureSet.name == name)
        )
        return result.scalar_one_or_none()
    
    async def list_feature_sets(
        self,
        entity_name: str = None,
        computation_mode: str = None,
        tags: List[str] = None,
        owner_id: UUID = None,
        search: str = None,
        limit: int = 50,
        offset: int = 0
    ) -> Tuple[List[FeatureSet], int]:
        """List feature sets with filters."""
        query = select(FeatureSet)
        count_query = select(func.count(FeatureSet.id))
        
        if entity_name:
            query = query.where(FeatureSet.entity_name == entity_name)
            count_query = count_query.where(FeatureSet.entity_name == entity_name)
        
        if computation_mode:
            query = query.where(FeatureSet.computation_mode == computation_mode)
            count_query = count_query.where(FeatureSet.computation_mode == computation_mode)
        
        if tags:
            query = query.where(FeatureSet.tags.overlap(tags))
            count_query = count_query.where(FeatureSet.tags.overlap(tags))
        
        if owner_id:
            query = query.where(FeatureSet.owner_id == owner_id)
            count_query = count_query.where(FeatureSet.owner_id == owner_id)
        
        if search:
            search_filter = or_(
                FeatureSet.name.ilike(f"%{search}%"),
                FeatureSet.description.ilike(f"%{search}%")
            )
            query = query.where(search_filter)
            count_query = count_query.where(search_filter)
        
        total_result = await self.db.execute(count_query)
        total = total_result.scalar()
        
        query = query.order_by(FeatureSet.created_at.desc())
        query = query.limit(limit).offset(offset)
        
        result = await self.db.execute(query)
        feature_sets = result.scalars().all()
        
        return list(feature_sets), total
    
    async def update_feature_set(
        self,
        feature_set_id: UUID,
        description: str = None,
        ttl_days: int = None,
        source_config: Dict[str, Any] = None,
        schedule: str = None,
        tags: List[str] = None,
        metadata: Dict[str, Any] = None
    ) -> FeatureSet:
        """Update feature set."""
        feature_set = await self.get_feature_set(feature_set_id)
        if not feature_set:
            raise ValueError(f"Feature set {feature_set_id} not found")
        
        if description is not None:
            feature_set.description = description
        if ttl_days is not None:
            feature_set.ttl_days = ttl_days
        if source_config is not None:
            feature_set.source_config = source_config
        if schedule is not None:
            feature_set.schedule = schedule
        if tags is not None:
            feature_set.tags = tags
        if metadata is not None:
            feature_set.metadata = metadata
        
        feature_set.updated_at = datetime.utcnow()
        await self.db.flush()
        
        return feature_set
    
    async def delete_feature_set(self, feature_set_id: UUID):
        """Delete feature set and all features."""
        feature_set = await self.get_feature_set(feature_set_id)
        if not feature_set:
            raise ValueError(f"Feature set {feature_set_id} not found")
        
        await self.db.delete(feature_set)
        await self.db.flush()
        
        logger.info(f"Deleted feature set: {feature_set_id}")
    
    # ============================================================
    # Feature Management
    # ============================================================
    
    async def add_feature(
        self,
        feature_set_id: UUID,
        name: str,
        dtype: FeatureType,
        description: str = None,
        nullable: bool = True,
        default_value: str = None,
        categories: List[str] = None,
        min_value: float = None,
        max_value: float = None,
        embedding_dim: int = None,
        transformation: Dict[str, Any] = None,
        tags: List[str] = None,
        metadata: Dict[str, Any] = None
    ) -> Feature:
        """Add feature to feature set."""
        feature_set = await self.get_feature_set(feature_set_id)
        if not feature_set:
            raise ValueError(f"Feature set {feature_set_id} not found")
        
        # Check for duplicate feature name
        existing = await self.db.execute(
            select(Feature).where(and_(
                Feature.feature_set_id == feature_set_id,
                Feature.name == name
            ))
        )
        if existing.scalar_one_or_none():
            raise ValueError(f"Feature '{name}' already exists in feature set")
        
        feature = Feature(
            id=uuid4(),
            feature_set_id=feature_set_id,
            name=name,
            description=description,
            dtype=dtype,
            status=FeatureStatus.ACTIVE,
            nullable=nullable,
            default_value=default_value,
            categories=categories,
            min_value=min_value,
            max_value=max_value,
            embedding_dim=embedding_dim,
            transformation=transformation,
            tags=tags or [],
            metadata=metadata or {},
            created_at=datetime.utcnow()
        )
        
        self.db.add(feature)
        await self.db.flush()
        
        logger.info(f"Added feature: {feature.id} - {name}")
        return feature
    
    async def get_feature(self, feature_id: UUID) -> Optional[Feature]:
        """Get feature by ID."""
        result = await self.db.execute(
            select(Feature).where(Feature.id == feature_id)
        )
        return result.scalar_one_or_none()
    
    async def list_features(
        self,
        feature_set_id: UUID,
        status: FeatureStatus = None,
        dtype: FeatureType = None
    ) -> List[Feature]:
        """List features in a feature set."""
        query = select(Feature).where(Feature.feature_set_id == feature_set_id)
        
        if status:
            query = query.where(Feature.status == status)
        if dtype:
            query = query.where(Feature.dtype == dtype)
        
        query = query.order_by(Feature.name)
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
    
    async def update_feature(
        self,
        feature_id: UUID,
        description: str = None,
        status: FeatureStatus = None,
        transformation: Dict[str, Any] = None,
        tags: List[str] = None,
        metadata: Dict[str, Any] = None
    ) -> Feature:
        """Update feature."""
        feature = await self.get_feature(feature_id)
        if not feature:
            raise ValueError(f"Feature {feature_id} not found")
        
        if description is not None:
            feature.description = description
        if status is not None:
            feature.status = status
        if transformation is not None:
            feature.transformation = transformation
        if tags is not None:
            feature.tags = tags
        if metadata is not None:
            feature.metadata = metadata
        
        feature.updated_at = datetime.utcnow()
        await self.db.flush()
        
        return feature
    
    async def update_feature_statistics(
        self,
        feature_id: UUID,
        statistics: Dict[str, Any]
    ):
        """Update feature statistics."""
        feature = await self.get_feature(feature_id)
        if feature:
            feature.statistics = statistics
            feature.updated_at = datetime.utcnow()
            await self.db.flush()
    
    # ============================================================
    # Online Feature Serving
    # ============================================================
    
    async def get_online_features(
        self,
        feature_set_name: str,
        entity_ids: List[str],
        feature_names: List[str] = None
    ) -> Dict[str, Dict[str, Any]]:
        """Get features for entities from online store."""
        # Try Redis cache first
        cached = await redis_manager.get_cached_features_batch(
            feature_set_name,
            entity_ids
        )
        
        # Find missing entities
        missing_ids = [eid for eid in entity_ids if eid not in cached]
        
        if missing_ids:
            # Fetch from database
            feature_set = await self.get_feature_set_by_name(feature_set_name)
            if feature_set:
                result = await self.db.execute(
                    select(FeatureValue)
                    .where(and_(
                        FeatureValue.feature_set_id == feature_set.id,
                        FeatureValue.entity_id.in_(missing_ids)
                    ))
                    .order_by(FeatureValue.event_timestamp.desc())
                )
                
                # Get latest value per entity
                latest_values = {}
                for fv in result.scalars().all():
                    if fv.entity_id not in latest_values:
                        latest_values[fv.entity_id] = fv.values
                        # Cache for future use
                        await redis_manager.cache_features(
                            feature_set_name,
                            fv.entity_id,
                            fv.values,
                            settings.ONLINE_STORE_TTL
                        )
                
                cached.update(latest_values)
        
        # Filter features if names specified
        if feature_names:
            for entity_id, features in cached.items():
                cached[entity_id] = {
                    k: v for k, v in features.items() if k in feature_names
                }
        
        return cached
    
    async def write_online_features(
        self,
        feature_set_name: str,
        entity_id: str,
        features: Dict[str, Any],
        event_timestamp: datetime = None
    ):
        """Write features to online store."""
        feature_set = await self.get_feature_set_by_name(feature_set_name)
        if not feature_set:
            raise ValueError(f"Feature set '{feature_set_name}' not found")
        
        event_timestamp = event_timestamp or datetime.utcnow()
        
        # Write to database
        feature_value = FeatureValue(
            id=uuid4(),
            feature_set_id=feature_set.id,
            entity_id=entity_id,
            values=features,
            event_timestamp=event_timestamp,
            created_at=datetime.utcnow()
        )
        
        self.db.add(feature_value)
        await self.db.flush()
        
        # Update cache
        await redis_manager.cache_features(
            feature_set_name,
            entity_id,
            features,
            settings.ONLINE_STORE_TTL
        )
    
    async def write_online_features_batch(
        self,
        feature_set_name: str,
        entity_features: List[Dict[str, Any]]
    ):
        """Write batch of features to online store.
        
        entity_features: List of {entity_id, features, event_timestamp?}
        """
        feature_set = await self.get_feature_set_by_name(feature_set_name)
        if not feature_set:
            raise ValueError(f"Feature set '{feature_set_name}' not found")
        
        for item in entity_features:
            entity_id = item["entity_id"]
            features = item["features"]
            event_timestamp = item.get("event_timestamp", datetime.utcnow())
            
            feature_value = FeatureValue(
                id=uuid4(),
                feature_set_id=feature_set.id,
                entity_id=entity_id,
                values=features,
                event_timestamp=event_timestamp,
                created_at=datetime.utcnow()
            )
            self.db.add(feature_value)
            
            # Update cache
            await redis_manager.cache_features(
                feature_set_name,
                entity_id,
                features,
                settings.ONLINE_STORE_TTL
            )
        
        await self.db.flush()
    
    # ============================================================
    # Offline Feature Serving
    # ============================================================
    
    async def get_historical_features(
        self,
        feature_set_name: str,
        entity_ids: List[str],
        start_time: datetime,
        end_time: datetime = None,
        feature_names: List[str] = None
    ) -> List[Dict[str, Any]]:
        """Get historical features for point-in-time correct training data."""
        feature_set = await self.get_feature_set_by_name(feature_set_name)
        if not feature_set:
            raise ValueError(f"Feature set '{feature_set_name}' not found")
        
        end_time = end_time or datetime.utcnow()
        
        result = await self.db.execute(
            select(FeatureValue)
            .where(and_(
                FeatureValue.feature_set_id == feature_set.id,
                FeatureValue.entity_id.in_(entity_ids),
                FeatureValue.event_timestamp >= start_time,
                FeatureValue.event_timestamp <= end_time
            ))
            .order_by(FeatureValue.event_timestamp)
        )
        
        features = []
        for fv in result.scalars().all():
            row = {
                "entity_id": fv.entity_id,
                "event_timestamp": fv.event_timestamp.isoformat(),
                **fv.values
            }
            
            if feature_names:
                row = {
                    k: v for k, v in row.items()
                    if k in feature_names or k in ["entity_id", "event_timestamp"]
                }
            
            features.append(row)
        
        return features
    
    async def get_training_dataset(
        self,
        feature_set_names: List[str],
        entity_df: List[Dict[str, Any]],
        feature_names: Dict[str, List[str]] = None
    ) -> List[Dict[str, Any]]:
        """Get training dataset with point-in-time correct features.
        
        entity_df: List of {entity_id, event_timestamp}
        """
        results = []
        
        for entity_row in entity_df:
            entity_id = entity_row["entity_id"]
            timestamp = entity_row["event_timestamp"]
            if isinstance(timestamp, str):
                timestamp = datetime.fromisoformat(timestamp)
            
            row = {"entity_id": entity_id, "event_timestamp": timestamp.isoformat()}
            
            for fs_name in feature_set_names:
                feature_set = await self.get_feature_set_by_name(fs_name)
                if not feature_set:
                    continue
                
                # Get latest features before timestamp
                result = await self.db.execute(
                    select(FeatureValue)
                    .where(and_(
                        FeatureValue.feature_set_id == feature_set.id,
                        FeatureValue.entity_id == entity_id,
                        FeatureValue.event_timestamp <= timestamp
                    ))
                    .order_by(FeatureValue.event_timestamp.desc())
                    .limit(1)
                )
                
                fv = result.scalar_one_or_none()
                if fv:
                    features_to_add = fv.values
                    if feature_names and fs_name in feature_names:
                        features_to_add = {
                            k: v for k, v in features_to_add.items()
                            if k in feature_names[fs_name]
                        }
                    
                    # Prefix with feature set name to avoid collisions
                    for k, v in features_to_add.items():
                        row[f"{fs_name}__{k}"] = v
            
            results.append(row)
        
        return results
    
    # ============================================================
    # Cleanup
    # ============================================================
    
    async def cleanup_expired_features(self):
        """Clean up expired feature values."""
        feature_sets = await self.db.execute(
            select(FeatureSet).where(FeatureSet.ttl_days.isnot(None))
        )
        
        total_deleted = 0
        for fs in feature_sets.scalars().all():
            cutoff = datetime.utcnow() - timedelta(days=fs.ttl_days)
            
            result = await self.db.execute(
                delete(FeatureValue)
                .where(and_(
                    FeatureValue.feature_set_id == fs.id,
                    FeatureValue.event_timestamp < cutoff
                ))
            )
            total_deleted += result.rowcount
        
        await self.db.flush()
        logger.info(f"Cleaned up {total_deleted} expired feature values")
        return total_deleted
    
    # ============================================================
    # Feature Statistics
    # ============================================================
    
    async def compute_feature_statistics(
        self,
        feature_set_name: str,
        sample_size: int = 10000
    ) -> Dict[str, Dict[str, Any]]:
        """Compute statistics for features in a feature set."""
        feature_set = await self.get_feature_set_by_name(feature_set_name)
        if not feature_set:
            raise ValueError(f"Feature set '{feature_set_name}' not found")
        
        features = await self.list_features(feature_set.id, status=FeatureStatus.ACTIVE)
        
        # Get sample of feature values
        result = await self.db.execute(
            select(FeatureValue)
            .where(FeatureValue.feature_set_id == feature_set.id)
            .order_by(func.random())
            .limit(sample_size)
        )
        
        samples = list(result.scalars().all())
        
        statistics = {}
        for feature in features:
            values = [
                s.values.get(feature.name) for s in samples
                if s.values.get(feature.name) is not None
            ]
            
            if not values:
                continue
            
            stats = {
                "count": len(values),
                "null_count": sample_size - len(values),
                "null_rate": (sample_size - len(values)) / sample_size
            }
            
            if feature.dtype == FeatureType.NUMERIC:
                numeric_values = [float(v) for v in values if v is not None]
                if numeric_values:
                    stats["mean"] = sum(numeric_values) / len(numeric_values)
                    stats["min"] = min(numeric_values)
                    stats["max"] = max(numeric_values)
                    # Add std dev
                    mean = stats["mean"]
                    variance = sum((v - mean) ** 2 for v in numeric_values) / len(numeric_values)
                    stats["std"] = variance ** 0.5
            
            elif feature.dtype == FeatureType.CATEGORICAL:
                value_counts = {}
                for v in values:
                    value_counts[str(v)] = value_counts.get(str(v), 0) + 1
                stats["unique_count"] = len(value_counts)
                stats["top_values"] = sorted(
                    value_counts.items(),
                    key=lambda x: x[1],
                    reverse=True
                )[:10]
            
            statistics[feature.name] = stats
            
            # Update feature statistics
            await self.update_feature_statistics(feature.id, stats)
        
        return statistics


# Global instance helper
feature_service: FeatureService = None


def get_feature_service(db: AsyncSession) -> FeatureService:
    """Get feature service instance."""
    return FeatureService(db)
