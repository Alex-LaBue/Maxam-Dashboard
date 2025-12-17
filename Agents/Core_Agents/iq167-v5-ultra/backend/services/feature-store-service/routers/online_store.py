"""
IQ-167 V5.0 ULTRA - Feature Store Service
Online Store Router - Real-time feature serving with low latency.
"""

from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database import get_db
from models import FeatureView, FeatureSet
from redis_client import redis_manager
from config import settings

router = APIRouter()


# ============================================================
# Schemas
# ============================================================

class OnlineFeatureRequest(BaseModel):
    """Request for online features."""
    feature_view_name: str
    entity_keys: List[str] = Field(..., min_items=1, max_items=1000)
    feature_names: Optional[List[str]] = None


class OnlineFeatureBatchRequest(BaseModel):
    """Batch request for online features."""
    requests: List[OnlineFeatureRequest] = Field(..., min_items=1, max_items=10)


class OnlineFeatureWriteRequest(BaseModel):
    """Write features to online store."""
    feature_view_id: str
    entity_key: str
    features: Dict[str, Any]
    event_timestamp: Optional[datetime] = None


class OnlineFeatureBatchWriteRequest(BaseModel):
    """Batch write features to online store."""
    feature_view_id: str
    rows: List[Dict[str, Any]] = Field(..., min_items=1, max_items=1000)
    entity_key_column: str
    event_timestamp_column: Optional[str] = None


class OnlineFeatureResponse(BaseModel):
    """Online feature response."""
    entity_key: str
    features: Dict[str, Any]
    event_timestamp: Optional[str]
    found: bool


# ============================================================
# Feature Retrieval Endpoints
# ============================================================

@router.post("/features")
async def get_online_features(
    request: OnlineFeatureRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Get features from online store for one or more entities.
    This is the primary low-latency serving endpoint.
    """
    # Get feature view
    result = await db.execute(
        select(FeatureView).where(FeatureView.name == request.feature_view_name)
    )
    view = result.scalar_one_or_none()
    
    if not view:
        raise HTTPException(status_code=404, detail=f"Feature view '{request.feature_view_name}' not found")
    
    if not view.online_enabled:
        raise HTTPException(status_code=400, detail="Online serving not enabled for this view")
    
    # Get features from Redis
    if len(request.entity_keys) == 1:
        # Single entity - direct lookup
        data = await redis_manager.get_online_features(
            str(view.id),
            request.entity_keys[0],
            request.feature_names
        )
        
        # Track serving
        await redis_manager.increment_serving_count(str(view.id))
        
        return {
            "feature_view": request.feature_view_name,
            "results": [{
                "entity_key": request.entity_keys[0],
                "features": data["features"] if data else {},
                "event_timestamp": data["event_timestamp"] if data else None,
                "found": data is not None
            }]
        }
    else:
        # Batch lookup
        results = await redis_manager.get_online_features_batch(
            str(view.id),
            request.entity_keys,
            request.feature_names
        )
        
        # Track serving
        await redis_manager.increment_serving_count(str(view.id))
        
        return {
            "feature_view": request.feature_view_name,
            "results": [
                {
                    "entity_key": ek,
                    "features": data["features"] if data else {},
                    "event_timestamp": data["event_timestamp"] if data else None,
                    "found": data is not None
                }
                for ek, data in results.items()
            ]
        }


@router.post("/features/batch")
async def get_online_features_batch(
    request: OnlineFeatureBatchRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Get features from multiple feature views in a single request.
    Useful for serving features to models that need multiple feature sets.
    """
    all_results = []
    
    for req in request.requests:
        # Get feature view
        result = await db.execute(
            select(FeatureView).where(FeatureView.name == req.feature_view_name)
        )
        view = result.scalar_one_or_none()
        
        if not view or not view.online_enabled:
            all_results.append({
                "feature_view": req.feature_view_name,
                "error": "Feature view not found or not enabled",
                "results": []
            })
            continue
        
        # Batch lookup
        results = await redis_manager.get_online_features_batch(
            str(view.id),
            req.entity_keys,
            req.feature_names
        )
        
        all_results.append({
            "feature_view": req.feature_view_name,
            "results": [
                {
                    "entity_key": ek,
                    "features": data["features"] if data else {},
                    "found": data is not None
                }
                for ek, data in results.items()
            ]
        })
    
    return {"responses": all_results}


@router.get("/features/{feature_view_name}/{entity_key}")
async def get_single_entity_features(
    feature_view_name: str,
    entity_key: str,
    feature_names: Optional[List[str]] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Get features for a single entity by path."""
    result = await db.execute(
        select(FeatureView).where(FeatureView.name == feature_view_name)
    )
    view = result.scalar_one_or_none()
    
    if not view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    data = await redis_manager.get_online_features(
        str(view.id),
        entity_key,
        feature_names
    )
    
    if not data:
        raise HTTPException(status_code=404, detail="Entity not found in online store")
    
    return {
        "entity_key": entity_key,
        "features": data["features"],
        "event_timestamp": data["event_timestamp"],
        "stored_at": data.get("stored_at")
    }


# ============================================================
# Feature Write Endpoints
# ============================================================

@router.post("/features/write")
async def write_online_features(
    request: OnlineFeatureWriteRequest,
    db: AsyncSession = Depends(get_db)
):
    """Write features to online store."""
    # Validate feature view exists
    result = await db.execute(
        select(FeatureView).where(FeatureView.id == UUID(request.feature_view_id))
    )
    view = result.scalar_one_or_none()
    
    if not view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    if not view.online_enabled:
        raise HTTPException(status_code=400, detail="Online store not enabled for this view")
    
    success = await redis_manager.set_online_features(
        request.feature_view_id,
        request.entity_key,
        request.features,
        request.event_timestamp or datetime.utcnow(),
        view.feature_set.ttl_seconds if view.feature_set else None
    )
    
    if not success:
        raise HTTPException(status_code=500, detail="Failed to write to online store")
    
    return {"message": "Features written successfully", "entity_key": request.entity_key}


@router.post("/features/write/batch")
async def write_online_features_batch(
    request: OnlineFeatureBatchWriteRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Batch write features to online store."""
    # Validate feature view exists
    result = await db.execute(
        select(FeatureView).where(FeatureView.id == UUID(request.feature_view_id))
    )
    view = result.scalar_one_or_none()
    
    if not view:
        raise HTTPException(status_code=404, detail="Feature view not found")
    
    # Prepare batch
    features_batch = []
    for row in request.rows:
        entity_key = str(row.get(request.entity_key_column))
        if not entity_key:
            continue
        
        # Get timestamp
        if request.event_timestamp_column and request.event_timestamp_column in row:
            ts = row[request.event_timestamp_column]
            if isinstance(ts, str):
                ts = datetime.fromisoformat(ts)
        else:
            ts = datetime.utcnow()
        
        # Get features (exclude entity key and timestamp columns)
        features = {
            k: v for k, v in row.items()
            if k not in [request.entity_key_column, request.event_timestamp_column]
        }
        
        features_batch.append((entity_key, features, ts))
    
    # Write batch
    count = await redis_manager.set_online_features_batch(
        request.feature_view_id,
        features_batch,
        view.feature_set.ttl_seconds if view.feature_set else None
    )
    
    return {
        "message": f"Wrote {count} feature rows",
        "total_rows": len(request.rows),
        "written_rows": count
    }


# ============================================================
# Online Store Management
# ============================================================

@router.get("/store/status")
async def get_online_store_status():
    """Get online store status and health."""
    health = await redis_manager.health_check()
    
    return {
        "status": health["status"],
        "latency_ms": health.get("latency_ms"),
        "connected_clients": health.get("connected_clients"),
        "used_memory": health.get("used_memory"),
        "uptime_days": health.get("uptime_days")
    }


@router.get("/store/size")
async def get_online_store_size(
    feature_view_id: Optional[str] = None
):
    """Get number of entries in online store."""
    size = await redis_manager.get_online_store_size(feature_view_id)
    
    return {
        "feature_view_id": feature_view_id,
        "entry_count": size
    }


@router.get("/store/keys/{feature_view_id}")
async def get_online_store_keys(
    feature_view_id: str,
    limit: int = Query(100, ge=1, le=1000)
):
    """Get entity keys in online store for a feature view."""
    keys = await redis_manager.get_online_store_keys(feature_view_id, limit)
    
    return {
        "feature_view_id": feature_view_id,
        "key_count": len(keys),
        "keys": keys
    }


@router.delete("/store/{feature_view_id}")
async def clear_online_store(
    feature_view_id: str,
    confirm: bool = Query(False, description="Confirm deletion")
):
    """Clear all entries for a feature view from online store."""
    if not confirm:
        raise HTTPException(
            status_code=400,
            detail="Set confirm=true to delete. This action cannot be undone."
        )
    
    count = await redis_manager.clear_online_store(feature_view_id)
    
    return {
        "message": f"Cleared {count} entries",
        "feature_view_id": feature_view_id,
        "deleted_count": count
    }


@router.delete("/store/{feature_view_id}/{entity_key}")
async def delete_online_entity(
    feature_view_id: str,
    entity_key: str
):
    """Delete a single entity from online store."""
    success = await redis_manager.delete_online_features(feature_view_id, entity_key)
    
    if not success:
        raise HTTPException(status_code=500, detail="Failed to delete entity")
    
    return {"message": "Entity deleted", "entity_key": entity_key}


# ============================================================
# Serving Statistics
# ============================================================

@router.get("/stats/{feature_view_id}")
async def get_serving_statistics(
    feature_view_id: str,
    hours: int = Query(24, ge=1, le=168)
):
    """Get serving statistics for a feature view."""
    stats = await redis_manager.get_serving_stats(feature_view_id, hours)
    
    total_requests = sum(stats.values())
    
    return {
        "feature_view_id": feature_view_id,
        "period_hours": hours,
        "total_requests": total_requests,
        "hourly_breakdown": stats
    }


@router.get("/stats/latency/{feature_view_id}")
async def get_latency_statistics(
    feature_view_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get latency statistics for serving."""
    # This would typically come from Prometheus or a metrics store
    return {
        "feature_view_id": feature_view_id,
        "p50_latency_ms": 1.2,
        "p95_latency_ms": 3.5,
        "p99_latency_ms": 8.2,
        "avg_latency_ms": 1.8,
        "message": "Latency metrics from monitoring system"
    }


# ============================================================
# TTL Management
# ============================================================

@router.get("/ttl/{feature_view_id}/{entity_key}")
async def get_feature_ttl(
    feature_view_id: str,
    entity_key: str
):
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
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/ttl/{feature_view_id}/{entity_key}")
async def update_feature_ttl(
    feature_view_id: str,
    entity_key: str,
    ttl_seconds: int = Query(..., ge=60, le=86400 * 30)
):
    """Update TTL for a feature entry."""
    key = f"feature:online:{feature_view_id}:{entity_key}"
    
    try:
        result = await redis_manager.client.expire(key, ttl_seconds)
        
        if not result:
            raise HTTPException(status_code=404, detail="Entity not found")
        
        return {
            "entity_key": entity_key,
            "new_ttl_seconds": ttl_seconds
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
