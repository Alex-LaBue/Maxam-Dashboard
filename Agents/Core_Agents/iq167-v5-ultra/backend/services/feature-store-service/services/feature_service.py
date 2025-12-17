"""
IQ-167 V5.0 ULTRA - Feature Store Service
Feature Service - Core feature management operations.
"""

import logging
from datetime import datetime
from typing import List, Optional, Dict, Any, Tuple
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, and_, or_, func

from models import Feature, FeatureVersion, FeatureSet, feature_set_features
from redis_client import redis_manager
from config import settings, FEATURE_TYPES, AGENT_FEATURE_PREFIXES

logger = logging.getLogger(__name__)


class FeatureService:
    """Service for feature management operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ================================================================
    # Feature CRUD
    # ================================================================
    
    async def create_feature(
        self,
        name: str,
        dtype: str,
        entity_type: str,
        description: Optional[str] = None,
        owner: Optional[str] = None,
        agent_type: Optional[str] = None,
        source: Optional[str] = None,
        default_value: Optional[str] = None,
        min_value: Optional[float] = None,
        max_value: Optional[float] = None,
        allowed_values: Optional[List[str]] = None,
        tags: Optional[List[str]] = None,
        labels: Optional[Dict[str, str]] = None
    ) -> Feature:
        """Create a new feature."""
        # Validate dtype
        if dtype not in FEATURE_TYPES.values():
            raise ValueError(f"Invalid dtype: {dtype}")
        
        # Check for duplicate
        existing = await self.db.execute(select(Feature).where(Feature.name == name))
        if existing.scalar_one_or_none():
            raise ValueError(f"Feature '{name}' already exists")
        
        feature = Feature(
            id=uuid4(),
            name=name,
            description=description,
            dtype=dtype,
            entity_type=entity_type,
            owner=owner,
            agent_type=agent_type,
            source=source,
            default_value=default_value,
            min_value=min_value,
            max_value=max_value,
            allowed_values=allowed_values,
            tags=tags or [],
            labels=labels or {},
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        self.db.add(feature)
        
        # Create initial version
        version = FeatureVersion(
            id=uuid4(),
            feature_id=feature.id,
            version=1,
            description="Initial version",
            dtype=dtype,
            is_current=True,
            created_at=datetime.utcnow()
        )
        self.db.add(version)
        
        await self.db.commit()
        await self.db.refresh(feature)
        
        logger.info(f"Created feature: {name}")
        return feature
    
    async def get_feature(self, feature_id: UUID) -> Optional[Feature]:
        """Get feature by ID."""
        result = await self.db.execute(select(Feature).where(Feature.id == feature_id))
        return result.scalar_one_or_none()
    
    async def get_feature_by_name(self, name: str) -> Optional[Feature]:
        """Get feature by name."""
        result = await self.db.execute(select(Feature).where(Feature.name == name))
        return result.scalar_one_or_none()
    
    async def list_features(
        self,
        entity_type: Optional[str] = None,
        agent_type: Optional[str] = None,
        dtype: Optional[str] = None,
        tags: Optional[List[str]] = None,
        is_active: Optional[bool] = None,
        search: Optional[str] = None,
        skip: int = 0,
        limit: int = 50
    ) -> Tuple[List[Feature], int]:
        """List features with filtering."""
        query = select(Feature)
        count_query = select(func.count(Feature.id))
        
        if entity_type:
            query = query.where(Feature.entity_type == entity_type)
            count_query = count_query.where(Feature.entity_type == entity_type)
        if agent_type:
            query = query.where(Feature.agent_type == agent_type)
            count_query = count_query.where(Feature.agent_type == agent_type)
        if dtype:
            query = query.where(Feature.dtype == dtype)
            count_query = count_query.where(Feature.dtype == dtype)
        if is_active is not None:
            query = query.where(Feature.is_active == is_active)
            count_query = count_query.where(Feature.is_active == is_active)
        if search:
            search_filter = or_(
                Feature.name.ilike(f"%{search}%"),
                Feature.description.ilike(f"%{search}%")
            )
            query = query.where(search_filter)
            count_query = count_query.where(search_filter)
        if tags:
            query = query.where(Feature.tags.contains(tags))
            count_query = count_query.where(Feature.tags.contains(tags))
        
        # Get total count
        count_result = await self.db.execute(count_query)
        total = count_result.scalar() or 0
        
        # Get paginated results
        query = query.order_by(Feature.name).offset(skip).limit(limit)
        result = await self.db.execute(query)
        features = result.scalars().all()
        
        return list(features), total
    
    async def update_feature(
        self,
        feature_id: UUID,
        **updates
    ) -> Optional[Feature]:
        """Update a feature."""
        result = await self.db.execute(select(Feature).where(Feature.id == feature_id))
        feature = result.scalar_one_or_none()
        
        if not feature:
            return None
        
        for key, value in updates.items():
            if hasattr(feature, key) and value is not None:
                setattr(feature, key, value)
        
        feature.updated_at = datetime.utcnow()
        
        await self.db.commit()
        await self.db.refresh(feature)
        
        # Invalidate cache
        await redis_manager.delete(f"feature:{feature_id}")
        
        return feature
    
    async def delete_feature(self, feature_id: UUID) -> bool:
        """Delete a feature."""
        result = await self.db.execute(select(Feature).where(Feature.id == feature_id))
        feature = result.scalar_one_or_none()
        
        if not feature:
            return False
        
        await self.db.execute(delete(Feature).where(Feature.id == feature_id))
        await self.db.commit()
        
        # Invalidate cache
        await redis_manager.delete(f"feature:{feature_id}")
        
        logger.info(f"Deleted feature: {feature_id}")
        return True
    
    # ================================================================
    # Feature Versioning
    # ================================================================
    
    async def create_version(
        self,
        feature_id: UUID,
        description: Optional[str] = None,
        changelog: Optional[str] = None,
        schema_definition: Optional[Dict] = None,
        transformation_code: Optional[str] = None
    ) -> FeatureVersion:
        """Create a new version of a feature."""
        feature = await self.get_feature(feature_id)
        if not feature:
            raise ValueError("Feature not found")
        
        # Get latest version
        latest_result = await self.db.execute(
            select(FeatureVersion)
            .where(FeatureVersion.feature_id == feature_id)
            .order_by(FeatureVersion.version.desc())
            .limit(1)
        )
        latest = latest_result.scalar_one_or_none()
        new_version_num = (latest.version + 1) if latest else 1
        
        # Unset current on previous version
        if latest:
            latest.is_current = False
        
        # Create new version
        version = FeatureVersion(
            id=uuid4(),
            feature_id=feature_id,
            version=new_version_num,
            description=description,
            changelog=changelog,
            dtype=feature.dtype,
            schema_definition=schema_definition,
            transformation_code=transformation_code,
            is_current=True,
            created_at=datetime.utcnow()
        )
        
        self.db.add(version)
        await self.db.commit()
        await self.db.refresh(version)
        
        return version
    
    async def get_versions(self, feature_id: UUID) -> List[FeatureVersion]:
        """Get all versions of a feature."""
        result = await self.db.execute(
            select(FeatureVersion)
            .where(FeatureVersion.feature_id == feature_id)
            .order_by(FeatureVersion.version.desc())
        )
        return list(result.scalars().all())
    
    async def get_current_version(self, feature_id: UUID) -> Optional[FeatureVersion]:
        """Get current version of a feature."""
        result = await self.db.execute(
            select(FeatureVersion)
            .where(and_(
                FeatureVersion.feature_id == feature_id,
                FeatureVersion.is_current == True
            ))
        )
        return result.scalar_one_or_none()
    
    # ================================================================
    # Feature Set Operations
    # ================================================================
    
    async def create_feature_set(
        self,
        name: str,
        entity_type: str,
        feature_ids: Optional[List[UUID]] = None,
        feature_names: Optional[List[str]] = None,
        description: Optional[str] = None,
        agent_type: Optional[str] = None,
        online_enabled: bool = True,
        offline_enabled: bool = True,
        ttl_seconds: Optional[int] = None,
        owner: Optional[str] = None,
        tags: Optional[List[str]] = None
    ) -> FeatureSet:
        """Create a feature set."""
        # Check for duplicate
        existing = await self.db.execute(select(FeatureSet).where(FeatureSet.name == name))
        if existing.scalar_one_or_none():
            raise ValueError(f"Feature set '{name}' already exists")
        
        # Resolve feature names to IDs
        all_feature_ids = set(feature_ids or [])
        
        if feature_names:
            for fname in feature_names:
                feature = await self.get_feature_by_name(fname)
                if feature:
                    all_feature_ids.add(feature.id)
                else:
                    raise ValueError(f"Feature '{fname}' not found")
        
        # Get feature objects
        features = []
        for fid in all_feature_ids:
            feature = await self.get_feature(fid)
            if feature:
                features.append(feature)
        
        feature_set = FeatureSet(
            id=uuid4(),
            name=name,
            description=description,
            entity_type=entity_type,
            agent_type=agent_type,
            online_enabled=online_enabled,
            offline_enabled=offline_enabled,
            ttl_seconds=ttl_seconds,
            owner=owner,
            tags=tags or [],
            feature_count=len(features),
            version=1,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        feature_set.features = features
        
        self.db.add(feature_set)
        await self.db.commit()
        await self.db.refresh(feature_set)
        
        logger.info(f"Created feature set: {name} with {len(features)} features")
        return feature_set
    
    async def get_feature_set(self, feature_set_id: UUID) -> Optional[FeatureSet]:
        """Get feature set by ID."""
        result = await self.db.execute(select(FeatureSet).where(FeatureSet.id == feature_set_id))
        return result.scalar_one_or_none()
    
    async def add_features_to_set(
        self,
        feature_set_id: UUID,
        feature_ids: List[UUID]
    ) -> int:
        """Add features to a feature set."""
        feature_set = await self.get_feature_set(feature_set_id)
        if not feature_set:
            raise ValueError("Feature set not found")
        
        existing_ids = {f.id for f in feature_set.features}
        added = 0
        
        for fid in feature_ids:
            if fid not in existing_ids:
                feature = await self.get_feature(fid)
                if feature:
                    feature_set.features.append(feature)
                    added += 1
        
        feature_set.feature_count = len(feature_set.features)
        feature_set.updated_at = datetime.utcnow()
        feature_set.version += 1
        
        await self.db.commit()
        
        return added
    
    async def remove_feature_from_set(
        self,
        feature_set_id: UUID,
        feature_id: UUID
    ) -> bool:
        """Remove a feature from a feature set."""
        feature_set = await self.get_feature_set(feature_set_id)
        if not feature_set:
            return False
        
        for f in feature_set.features:
            if f.id == feature_id:
                feature_set.features.remove(f)
                feature_set.feature_count = len(feature_set.features)
                feature_set.updated_at = datetime.utcnow()
                feature_set.version += 1
                await self.db.commit()
                return True
        
        return False
    
    # ================================================================
    # Agent Features
    # ================================================================
    
    async def get_agent_features(
        self,
        agent_type: str,
        include_deprecated: bool = False
    ) -> List[Feature]:
        """Get all features for a specific agent type."""
        if agent_type not in AGENT_FEATURE_PREFIXES:
            raise ValueError(f"Unknown agent type: {agent_type}")
        
        query = select(Feature).where(Feature.agent_type == agent_type)
        
        if not include_deprecated:
            query = query.where(Feature.is_deprecated == False)
        
        result = await self.db.execute(query.order_by(Feature.name))
        return list(result.scalars().all())
    
    async def get_agent_feature_set(
        self,
        agent_type: str
    ) -> Optional[FeatureSet]:
        """Get the primary feature set for an agent."""
        result = await self.db.execute(
            select(FeatureSet)
            .where(and_(
                FeatureSet.agent_type == agent_type,
                FeatureSet.is_active == True
            ))
            .order_by(FeatureSet.feature_count.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()
    
    # ================================================================
    # Bulk Operations
    # ================================================================
    
    async def bulk_create_features(
        self,
        features_data: List[Dict[str, Any]]
    ) -> Tuple[List[Feature], List[Dict[str, Any]]]:
        """Bulk create features."""
        created = []
        errors = []
        
        for i, data in enumerate(features_data):
            try:
                # Check duplicate
                existing = await self.db.execute(
                    select(Feature).where(Feature.name == data["name"])
                )
                if existing.scalar_one_or_none():
                    errors.append({
                        "index": i,
                        "name": data["name"],
                        "error": "Already exists"
                    })
                    continue
                
                feature = Feature(
                    id=uuid4(),
                    name=data["name"],
                    description=data.get("description"),
                    dtype=data["dtype"],
                    entity_type=data["entity_type"],
                    owner=data.get("owner"),
                    agent_type=data.get("agent_type"),
                    source=data.get("source"),
                    tags=data.get("tags", []),
                    labels=data.get("labels", {}),
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                self.db.add(feature)
                
                # Initial version
                version = FeatureVersion(
                    id=uuid4(),
                    feature_id=feature.id,
                    version=1,
                    dtype=data["dtype"],
                    is_current=True,
                    created_at=datetime.utcnow()
                )
                self.db.add(version)
                
                created.append(feature)
                
            except Exception as e:
                errors.append({
                    "index": i,
                    "name": data.get("name", "unknown"),
                    "error": str(e)
                })
        
        await self.db.commit()
        
        return created, errors
    
    async def bulk_delete_features(self, feature_ids: List[UUID]) -> int:
        """Bulk delete features."""
        result = await self.db.execute(
            delete(Feature).where(Feature.id.in_(feature_ids))
        )
        await self.db.commit()
        
        # Invalidate caches
        for fid in feature_ids:
            await redis_manager.delete(f"feature:{fid}")
        
        return result.rowcount
    
    # ================================================================
    # Deprecation
    # ================================================================
    
    async def deprecate_feature(
        self,
        feature_id: UUID,
        replacement_id: Optional[UUID] = None
    ) -> bool:
        """Deprecate a feature."""
        feature = await self.get_feature(feature_id)
        if not feature:
            return False
        
        feature.is_deprecated = True
        feature.deprecation_date = datetime.utcnow()
        feature.replacement_feature_id = replacement_id
        feature.updated_at = datetime.utcnow()
        
        await self.db.commit()
        
        logger.info(f"Deprecated feature: {feature.name}")
        return True
    
    async def activate_feature(self, feature_id: UUID) -> bool:
        """Activate a deprecated or inactive feature."""
        feature = await self.get_feature(feature_id)
        if not feature:
            return False
        
        feature.is_active = True
        feature.is_deprecated = False
        feature.deprecation_date = None
        feature.updated_at = datetime.utcnow()
        
        await self.db.commit()
        
        return True
