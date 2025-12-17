"""
IQ-167 V5.0 ULTRA - Feature Store Service Serving Router

Critical low-latency endpoints for serving features to AI agents.
Optimized for sub-50ms response times.
"""

import uuid
import time
import asyncio
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field
from prometheus_client import Histogram

from database import get_db
from redis_client import get_redis, FeatureStoreRedisClient
from models import FeatureView, FeatureViewSource, FeatureGroup, Feature
from config import get_settings

router = APIRouter()
settings = get_settings()

# Prometheus metrics for serving latency
SERVING_LATENCY = Histogram(
    "feature_store_serving_latency_seconds",
    "Feature serving latency in seconds",
    ["entity_type", "view_name"],
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5]
)


# =============================================================================
# SCHEMAS
# =============================================================================

class FeatureRequest(BaseModel):
    """Schema for requesting features for a single entity."""
    entity_type: str = Field(..., description="Type of entity")
    entity_id: str = Field(..., description="Entity identifier")
    feature_names: Optional[List[str]] = Field(None, description="Specific features to retrieve")


class FeatureBatchRequest(BaseModel):
    """Schema for requesting features for multiple entities."""
    entity_type: str = Field(..., description="Type of entity")
    entity_ids: List[str] = Field(..., min_items=1, max_items=1000, description="Entity identifiers")
    feature_names: Optional[List[str]] = Field(None, description="Specific features to retrieve")


class FeatureViewRequest(BaseModel):
    """Schema for requesting features via feature view."""
    feature_view_name: str = Field(..., description="Name of the feature view")
    entity_id: str = Field(..., description="Entity identifier")


class FeatureViewBatchRequest(BaseModel):
    """Schema for batch feature view request."""
    feature_view_name: str = Field(..., description="Name of the feature view")
    entity_ids: List[str] = Field(..., min_items=1, max_items=1000, description="Entity identifiers")


class FeatureWriteRequest(BaseModel):
    """Schema for writing features to online store."""
    entity_type: str = Field(..., description="Type of entity")
    entity_id: str = Field(..., description="Entity identifier")
    features: Dict[str, Any] = Field(..., description="Feature values to write")
    ttl_seconds: Optional[int] = Field(None, description="TTL for the features")


class FeatureWriteBatchRequest(BaseModel):
    """Schema for batch writing features."""
    entity_type: str = Field(..., description="Type of entity")
    entities: Dict[str, Dict[str, Any]] = Field(..., description="entity_id -> features mapping")
    ttl_seconds: Optional[int] = Field(None, description="TTL for the features")


class FeatureResponse(BaseModel):
    """Schema for feature response."""
    entity_type: str
    entity_id: str
    features: Dict[str, Any]
    timestamp: str
    latency_ms: float


class FeatureBatchResponse(BaseModel):
    """Schema for batch feature response."""
    entity_type: str
    results: Dict[str, Dict[str, Any]]  # entity_id -> features
    total_entities: int
    found_entities: int
    timestamp: str
    latency_ms: float


class FeatureViewResponse(BaseModel):
    """Schema for feature view response."""
    feature_view: str
    entity_id: str
    features: Dict[str, Any]
    timestamp: str
    latency_ms: float


# =============================================================================
# ONLINE SERVING ENDPOINTS
# =============================================================================

@router.get("/online/{entity_type}/{entity_id}")
async def get_online_features(
    entity_type: str,
    entity_id: str,
    features: Optional[str] = Query(None, description="Comma-separated feature names"),
    redis: FeatureStoreRedisClient = Depends(get_redis)
) -> FeatureResponse:
    """
    Get features for a single entity from online store.
    
    Ultra low-latency endpoint optimized for real-time inference.
    Target: <50ms response time.
    """
    start_time = time.time()
    
    feature_names = None
    if features:
        feature_names = [f.strip() for f in features.split(",")]
        if len(feature_names) > settings.SERVING_MAX_FEATURES_PER_REQUEST:
            raise HTTPException(
                status_code=400,
                detail=f"Maximum {settings.SERVING_MAX_FEATURES_PER_REQUEST} features per request"
            )
    
    # Get from online store
    result = await redis.get_feature_values(entity_type, entity_id, feature_names)
    
    latency_ms = (time.time() - start_time) * 1000
    SERVING_LATENCY.labels(entity_type=entity_type, view_name="direct").observe(latency_ms / 1000)
    
    return FeatureResponse(
        entity_type=entity_type,
        entity_id=entity_id,
        features=result or {},
        timestamp=datetime.utcnow().isoformat(),
        latency_ms=round(latency_ms, 3)
    )


@router.post("/online/batch")
async def get_online_features_batch(
    request: FeatureBatchRequest,
    redis: FeatureStoreRedisClient = Depends(get_redis)
) -> FeatureBatchResponse:
    """
    Get features for multiple entities from online store.
    
    Optimized batch retrieval using Redis pipelines.
    """
    start_time = time.time()
    
    if request.feature_names and len(request.feature_names) > settings.SERVING_MAX_FEATURES_PER_REQUEST:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum {settings.SERVING_MAX_FEATURES_PER_REQUEST} features per request"
        )
    
    # Batch get from online store
    results = await redis.get_feature_values_batch(
        request.entity_type,
        request.entity_ids,
        request.feature_names
    )
    
    latency_ms = (time.time() - start_time) * 1000
    SERVING_LATENCY.labels(entity_type=request.entity_type, view_name="batch").observe(latency_ms / 1000)
    
    return FeatureBatchResponse(
        entity_type=request.entity_type,
        results=results,
        total_entities=len(request.entity_ids),
        found_entities=len(results),
        timestamp=datetime.utcnow().isoformat(),
        latency_ms=round(latency_ms, 3)
    )


@router.post("/online/write")
async def write_online_features(
    request: FeatureWriteRequest,
    redis: FeatureStoreRedisClient = Depends(get_redis)
):
    """
    Write features to online store.
    
    Used for real-time feature updates from streaming sources.
    """
    start_time = time.time()
    
    success = await redis.set_feature_values(
        request.entity_type,
        request.entity_id,
        request.features,
        request.ttl_seconds
    )
    
    if not success:
        raise HTTPException(status_code=500, detail="Failed to write features")
    
    # Publish update for streaming consumers
    await redis.publish_feature_update(
        request.entity_type,
        request.entity_id,
        request.features
    )
    
    latency_ms = (time.time() - start_time) * 1000
    
    return {
        "status": "success",
        "entity_type": request.entity_type,
        "entity_id": request.entity_id,
        "features_written": len(request.features),
        "latency_ms": round(latency_ms, 3)
    }


@router.post("/online/write/batch")
async def write_online_features_batch(
    request: FeatureWriteBatchRequest,
    redis: FeatureStoreRedisClient = Depends(get_redis)
):
    """
    Write features for multiple entities to online store.
    """
    start_time = time.time()
    
    success_count = 0
    for entity_id, features in request.entities.items():
        success = await redis.set_feature_values(
            request.entity_type,
            entity_id,
            features,
            request.ttl_seconds
        )
        if success:
            success_count += 1
    
    latency_ms = (time.time() - start_time) * 1000
    
    return {
        "status": "success",
        "entity_type": request.entity_type,
        "total_entities": len(request.entities),
        "success_count": success_count,
        "latency_ms": round(latency_ms, 3)
    }


@router.delete("/online/{entity_type}/{entity_id}")
async def delete_online_features(
    entity_type: str,
    entity_id: str,
    features: Optional[str] = Query(None, description="Comma-separated feature names to delete"),
    redis: FeatureStoreRedisClient = Depends(get_redis)
):
    """Delete features from online store."""
    feature_names = None
    if features:
        feature_names = [f.strip() for f in features.split(",")]
    
    success = await redis.delete_feature_values(entity_type, entity_id, feature_names)
    
    return {
        "status": "success" if success else "failed",
        "entity_type": entity_type,
        "entity_id": entity_id,
        "deleted_features": feature_names or "all"
    }


# =============================================================================
# FEATURE VIEW SERVING ENDPOINTS
# =============================================================================

@router.get("/view/{feature_view_name}/{entity_id}")
async def get_features_by_view(
    feature_view_name: str,
    entity_id: str,
    db: AsyncSession = Depends(get_db),
    redis: FeatureStoreRedisClient = Depends(get_redis)
) -> FeatureViewResponse:
    """
    Get features using a feature view.
    
    Combines features from multiple feature groups with optional transformations.
    """
    start_time = time.time()
    
    # Check cache first
    cached = await redis.get_cached_feature_view(feature_view_name, "entity", entity_id)
    if cached:
        latency_ms = (time.time() - start_time) * 1000
        return FeatureViewResponse(
            feature_view=feature_view_name,
            entity_id=entity_id,
            features=cached,
            timestamp=datetime.utcnow().isoformat(),
            latency_ms=round(latency_ms, 3)
        )
    
    # Get feature view
    result = await db.execute(
        select(FeatureView)
        .options(selectinload(FeatureView.sources).selectinload(FeatureViewSource.feature_group))
        .where(FeatureView.name == feature_view_name)
    )
    feature_view = result.scalar_one_or_none()
    
    if not feature_view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    if feature_view.status != "active":
        raise HTTPException(status_code=400, detail="Feature view is not active")
    
    # Collect features from all sources
    all_features = {}
    
    for source in feature_view.sources:
        # Get features from online store for this group
        source_features = await redis.get_feature_values(
            feature_view.entity_type,
            entity_id,
            source.feature_names if source.feature_names else None
        )
        
        if source_features:
            # Apply aliases
            for original, alias in source.feature_aliases.items():
                if original in source_features:
                    source_features[alias] = source_features.pop(original)
            
            all_features.update(source_features)
    
    # Apply on-demand transformations if any
    # (simplified - would need more complex logic for real transformations)
    for transform in feature_view.on_demand_transformations:
        transform_type = transform.get("type")
        input_feature = transform.get("input")
        output_feature = transform.get("output")
        
        if transform_type and input_feature in all_features:
            # Apply simple transformations
            value = all_features.get(input_feature)
            if value is not None:
                if transform_type == "log":
                    import math
                    all_features[output_feature] = math.log(float(value) + 1)
                elif transform_type == "square":
                    all_features[output_feature] = float(value) ** 2
    
    # Cache the result
    await redis.cache_feature_view(
        feature_view_name,
        feature_view.entity_type,
        entity_id,
        all_features,
        feature_view.ttl_seconds
    )
    
    # Update access stats
    feature_view.request_count += 1
    feature_view.last_accessed_at = datetime.utcnow()
    await db.commit()
    
    latency_ms = (time.time() - start_time) * 1000
    SERVING_LATENCY.labels(entity_type=feature_view.entity_type, view_name=feature_view_name).observe(latency_ms / 1000)
    
    return FeatureViewResponse(
        feature_view=feature_view_name,
        entity_id=entity_id,
        features=all_features,
        timestamp=datetime.utcnow().isoformat(),
        latency_ms=round(latency_ms, 3)
    )


@router.post("/view/batch")
async def get_features_by_view_batch(
    request: FeatureViewBatchRequest,
    db: AsyncSession = Depends(get_db),
    redis: FeatureStoreRedisClient = Depends(get_redis)
):
    """
    Get features for multiple entities using a feature view.
    """
    start_time = time.time()
    
    # Get feature view
    result = await db.execute(
        select(FeatureView)
        .options(selectinload(FeatureView.sources))
        .where(FeatureView.name == request.feature_view_name)
    )
    feature_view = result.scalar_one_or_none()
    
    if not feature_view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    if feature_view.status != "active":
        raise HTTPException(status_code=400, detail="Feature view is not active")
    
    # Collect all feature names from all sources
    all_feature_names = []
    for source in feature_view.sources:
        if source.feature_names:
            all_feature_names.extend(source.feature_names)
    
    # Batch get from online store
    results = await redis.get_feature_values_batch(
        feature_view.entity_type,
        request.entity_ids,
        all_feature_names if all_feature_names else None
    )
    
    # Update access stats
    feature_view.request_count += len(request.entity_ids)
    feature_view.last_accessed_at = datetime.utcnow()
    await db.commit()
    
    latency_ms = (time.time() - start_time) * 1000
    
    return {
        "feature_view": request.feature_view_name,
        "results": results,
        "total_entities": len(request.entity_ids),
        "found_entities": len(results),
        "timestamp": datetime.utcnow().isoformat(),
        "latency_ms": round(latency_ms, 3)
    }


# =============================================================================
# AGENT-SPECIFIC SERVING ENDPOINTS
# =============================================================================

@router.get("/agent/{agent_name}/{entity_id}")
async def get_agent_features(
    agent_name: str,
    entity_id: str,
    redis: FeatureStoreRedisClient = Depends(get_redis)
):
    """
    Get features for a specific AI agent.
    
    Uses agent-specific feature namespaces for optimized retrieval.
    """
    from config import AGENT_FEATURE_NAMESPACES
    
    if agent_name not in AGENT_FEATURE_NAMESPACES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown agent. Must be one of: {list(AGENT_FEATURE_NAMESPACES.keys())}"
        )
    
    start_time = time.time()
    
    agent_config = AGENT_FEATURE_NAMESPACES[agent_name]
    prefix = agent_config["prefix"]
    key_features = agent_config["key_features"]
    
    # Get prefixed features
    prefixed_names = [f"{prefix}{f}" for f in key_features]
    
    result = await redis.get_feature_values("asset", entity_id, prefixed_names)
    
    # Also get unprefixed versions
    unprefixed_result = await redis.get_feature_values("asset", entity_id, key_features)
    
    # Merge results
    features = {}
    if result:
        features.update(result)
    if unprefixed_result:
        features.update(unprefixed_result)
    
    latency_ms = (time.time() - start_time) * 1000
    
    return {
        "agent": agent_name,
        "entity_id": entity_id,
        "features": features,
        "expected_features": key_features,
        "found_features": len(features),
        "timestamp": datetime.utcnow().isoformat(),
        "latency_ms": round(latency_ms, 3)
    }


@router.post("/agent/{agent_name}/batch")
async def get_agent_features_batch(
    agent_name: str,
    entity_ids: List[str],
    redis: FeatureStoreRedisClient = Depends(get_redis)
):
    """
    Get features for a specific AI agent for multiple entities.
    """
    from config import AGENT_FEATURE_NAMESPACES
    
    if agent_name not in AGENT_FEATURE_NAMESPACES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown agent. Must be one of: {list(AGENT_FEATURE_NAMESPACES.keys())}"
        )
    
    start_time = time.time()
    
    agent_config = AGENT_FEATURE_NAMESPACES[agent_name]
    key_features = agent_config["key_features"]
    
    results = await redis.get_feature_values_batch("asset", entity_ids, key_features)
    
    latency_ms = (time.time() - start_time) * 1000
    
    return {
        "agent": agent_name,
        "results": results,
        "total_entities": len(entity_ids),
        "found_entities": len(results),
        "timestamp": datetime.utcnow().isoformat(),
        "latency_ms": round(latency_ms, 3)
    }


# =============================================================================
# ONLINE STORE STATS
# =============================================================================

@router.get("/stats")
async def get_serving_stats(
    redis: FeatureStoreRedisClient = Depends(get_redis)
):
    """Get online store statistics."""
    stats = await redis.get_online_store_stats()
    
    return {
        "online_store": stats,
        "configuration": {
            "ttl_seconds": settings.ONLINE_STORE_TTL_SECONDS,
            "max_keys": settings.ONLINE_STORE_MAX_KEYS,
            "serving_timeout_ms": settings.SERVING_TIMEOUT_MS,
            "max_features_per_request": settings.SERVING_MAX_FEATURES_PER_REQUEST
        },
        "timestamp": datetime.utcnow().isoformat()
    }
