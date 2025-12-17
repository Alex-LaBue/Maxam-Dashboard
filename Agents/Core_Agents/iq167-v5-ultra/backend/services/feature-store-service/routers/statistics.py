"""
IQ-167 V5.0 ULTRA - Feature Store Service
Statistics Router - Feature statistics, monitoring, and drift detection.
"""

from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, func, and_

from database import get_db
from models import FeatureStatistics, FeatureDriftAlert, Feature, FeatureSet
from redis_client import redis_manager

router = APIRouter()


# ============================================================
# Schemas
# ============================================================

class StatisticsComputeRequest(BaseModel):
    """Request to compute statistics."""
    feature_ids: Optional[List[UUID]] = None
    feature_set_id: Optional[UUID] = None
    window_hours: int = Field(24, ge=1, le=720)


class DriftCheckRequest(BaseModel):
    """Request to check for drift."""
    feature_ids: Optional[List[UUID]] = None
    feature_set_id: Optional[UUID] = None
    baseline_window_days: int = Field(7, ge=1, le=90)
    current_window_hours: int = Field(24, ge=1, le=168)
    thresholds: Optional[Dict[str, float]] = None


class DriftAlertResponse(BaseModel):
    """Drift alert response."""
    id: UUID
    feature_id: UUID
    feature_name: Optional[str]
    drift_type: str
    drift_score: float
    threshold: float
    severity: str
    status: str
    detected_at: datetime
    details: Optional[Dict[str, Any]]

    class Config:
        from_attributes = True


class FeatureStatisticsResponse(BaseModel):
    """Feature statistics response."""
    feature_id: UUID
    feature_name: Optional[str]
    window_start: datetime
    window_end: datetime
    count: int
    null_count: int
    null_rate: float
    unique_count: Optional[int]
    mean: Optional[float]
    std: Optional[float]
    min_value: Optional[float]
    max_value: Optional[float]
    percentiles: Dict[str, Optional[float]]
    computed_at: datetime


# ============================================================
# Statistics Computation
# ============================================================

@router.post("/compute")
async def compute_statistics(
    request: StatisticsComputeRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Compute statistics for features."""
    feature_ids = request.feature_ids or []
    
    # If feature set specified, get all features
    if request.feature_set_id:
        fs_result = await db.execute(select(FeatureSet).where(FeatureSet.id == request.feature_set_id))
        feature_set = fs_result.scalar_one_or_none()
        
        if not feature_set:
            raise HTTPException(status_code=404, detail="Feature set not found")
        
        feature_ids.extend([f.id for f in feature_set.features])
    
    if not feature_ids:
        raise HTTPException(status_code=400, detail="No features specified")
    
    # Compute window
    window_end = datetime.utcnow()
    window_start = window_end - timedelta(hours=request.window_hours)
    
    job_id = str(uuid4())
    
    # In production, queue background job
    # background_tasks.add_task(compute_stats_job, feature_ids, window_start, window_end)
    
    return {
        "job_id": job_id,
        "feature_count": len(feature_ids),
        "window": {
            "start": window_start.isoformat(),
            "end": window_end.isoformat()
        },
        "status": "submitted"
    }


@router.get("/feature/{feature_id}")
async def get_feature_statistics(
    feature_id: UUID,
    window_hours: int = Query(24, ge=1, le=720),
    db: AsyncSession = Depends(get_db)
):
    """Get statistics for a feature."""
    # Get feature
    feature_result = await db.execute(select(Feature).where(Feature.id == feature_id))
    feature = feature_result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    # Try cache first
    cached = await redis_manager.get_feature_stats(str(feature_id))
    if cached:
        return cached
    
    # Get latest statistics
    window_start = datetime.utcnow() - timedelta(hours=window_hours)
    
    stats_result = await db.execute(
        select(FeatureStatistics)
        .where(and_(
            FeatureStatistics.feature_id == feature_id,
            FeatureStatistics.window_end >= window_start
        ))
        .order_by(FeatureStatistics.computed_at.desc())
        .limit(1)
    )
    stats = stats_result.scalar_one_or_none()
    
    if not stats:
        return {
            "feature_id": str(feature_id),
            "feature_name": feature.name,
            "message": "No statistics available for this time window"
        }
    
    response = FeatureStatisticsResponse(
        feature_id=stats.feature_id,
        feature_name=feature.name,
        window_start=stats.window_start,
        window_end=stats.window_end,
        count=stats.count,
        null_count=stats.null_count,
        null_rate=stats.null_count / max(stats.count, 1),
        unique_count=stats.unique_count,
        mean=stats.mean,
        std=stats.std,
        min_value=stats.min_value,
        max_value=stats.max_value,
        percentiles={
            "p25": stats.percentile_25,
            "p50": stats.percentile_50,
            "p75": stats.percentile_75,
            "p95": stats.percentile_95,
            "p99": stats.percentile_99
        },
        computed_at=stats.computed_at
    )
    
    # Cache result
    await redis_manager.cache_feature_stats(str(feature_id), response.model_dump(), ttl_seconds=3600)
    
    return response


@router.get("/feature/{feature_id}/history")
async def get_feature_statistics_history(
    feature_id: UUID,
    days: int = Query(7, ge=1, le=90),
    db: AsyncSession = Depends(get_db)
):
    """Get historical statistics for a feature."""
    feature_result = await db.execute(select(Feature).where(Feature.id == feature_id))
    feature = feature_result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    since = datetime.utcnow() - timedelta(days=days)
    
    result = await db.execute(
        select(FeatureStatistics)
        .where(and_(
            FeatureStatistics.feature_id == feature_id,
            FeatureStatistics.computed_at >= since
        ))
        .order_by(FeatureStatistics.computed_at.asc())
    )
    stats_list = result.scalars().all()
    
    return {
        "feature_id": str(feature_id),
        "feature_name": feature.name,
        "period_days": days,
        "data_points": len(stats_list),
        "history": [
            {
                "window_end": s.window_end.isoformat(),
                "count": s.count,
                "null_rate": s.null_count / max(s.count, 1),
                "mean": s.mean,
                "std": s.std
            }
            for s in stats_list
        ]
    }


@router.get("/feature-set/{feature_set_id}")
async def get_feature_set_statistics(
    feature_set_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get statistics summary for all features in a set."""
    fs_result = await db.execute(select(FeatureSet).where(FeatureSet.id == feature_set_id))
    feature_set = fs_result.scalar_one_or_none()
    
    if not feature_set:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    feature_stats = []
    
    for feature in feature_set.features:
        # Get latest stats
        stats_result = await db.execute(
            select(FeatureStatistics)
            .where(FeatureStatistics.feature_id == feature.id)
            .order_by(FeatureStatistics.computed_at.desc())
            .limit(1)
        )
        stats = stats_result.scalar_one_or_none()
        
        feature_stats.append({
            "feature_id": str(feature.id),
            "feature_name": feature.name,
            "dtype": feature.dtype,
            "has_statistics": stats is not None,
            "count": stats.count if stats else None,
            "null_rate": stats.null_count / max(stats.count, 1) if stats else None,
            "mean": stats.mean if stats else None,
            "std": stats.std if stats else None
        })
    
    return {
        "feature_set_id": str(feature_set_id),
        "feature_set_name": feature_set.name,
        "feature_count": len(feature_stats),
        "features": feature_stats
    }


# ============================================================
# Drift Detection
# ============================================================

@router.post("/drift/check")
async def check_for_drift(
    request: DriftCheckRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Check features for drift."""
    feature_ids = request.feature_ids or []
    
    if request.feature_set_id:
        fs_result = await db.execute(select(FeatureSet).where(FeatureSet.id == request.feature_set_id))
        feature_set = fs_result.scalar_one_or_none()
        
        if feature_set:
            feature_ids.extend([f.id for f in feature_set.features])
    
    if not feature_ids:
        raise HTTPException(status_code=400, detail="No features specified")
    
    # Default thresholds
    thresholds = request.thresholds or {
        "distribution": 0.1,  # KL divergence
        "null_rate": 0.05,  # Absolute change in null rate
        "mean": 2.0,  # Std deviations
        "std": 0.5  # Ratio change
    }
    
    job_id = str(uuid4())
    
    # In production, this would run actual drift detection
    return {
        "job_id": job_id,
        "feature_count": len(feature_ids),
        "baseline_window_days": request.baseline_window_days,
        "current_window_hours": request.current_window_hours,
        "thresholds": thresholds,
        "status": "submitted"
    }


@router.get("/drift/alerts", response_model=List[DriftAlertResponse])
async def list_drift_alerts(
    feature_id: Optional[UUID] = None,
    status: Optional[str] = None,
    severity: Optional[str] = None,
    since: Optional[datetime] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List drift alerts."""
    query = select(FeatureDriftAlert)
    
    if feature_id:
        query = query.where(FeatureDriftAlert.feature_id == feature_id)
    if status:
        query = query.where(FeatureDriftAlert.status == status)
    if severity:
        query = query.where(FeatureDriftAlert.severity == severity)
    if since:
        query = query.where(FeatureDriftAlert.detected_at >= since)
    
    query = query.order_by(FeatureDriftAlert.detected_at.desc()).offset(skip).limit(limit)
    
    result = await db.execute(query)
    alerts = result.scalars().all()
    
    responses = []
    for alert in alerts:
        feature_result = await db.execute(select(Feature).where(Feature.id == alert.feature_id))
        feature = feature_result.scalar_one_or_none()
        
        responses.append(DriftAlertResponse(
            id=alert.id,
            feature_id=alert.feature_id,
            feature_name=feature.name if feature else None,
            drift_type=alert.drift_type,
            drift_score=alert.drift_score,
            threshold=alert.threshold,
            severity=alert.severity,
            status=alert.status,
            detected_at=alert.detected_at,
            details=alert.details
        ))
    
    return responses


@router.get("/drift/alerts/{alert_id}")
async def get_drift_alert(
    alert_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get drift alert details."""
    result = await db.execute(select(FeatureDriftAlert).where(FeatureDriftAlert.id == alert_id))
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    feature_result = await db.execute(select(Feature).where(Feature.id == alert.feature_id))
    feature = feature_result.scalar_one_or_none()
    
    return {
        "id": str(alert.id),
        "feature_id": str(alert.feature_id),
        "feature_name": feature.name if feature else None,
        "drift_type": alert.drift_type,
        "drift_score": alert.drift_score,
        "threshold": alert.threshold,
        "severity": alert.severity,
        "status": alert.status,
        "detected_at": alert.detected_at.isoformat(),
        "details": alert.details,
        "acknowledged_by": alert.acknowledged_by,
        "acknowledged_at": alert.acknowledged_at.isoformat() if alert.acknowledged_at else None,
        "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None
    }


@router.post("/drift/alerts/{alert_id}/acknowledge")
async def acknowledge_drift_alert(
    alert_id: UUID,
    acknowledged_by: str,
    db: AsyncSession = Depends(get_db)
):
    """Acknowledge a drift alert."""
    result = await db.execute(select(FeatureDriftAlert).where(FeatureDriftAlert.id == alert_id))
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    alert.status = "acknowledged"
    alert.acknowledged_by = acknowledged_by
    alert.acknowledged_at = datetime.utcnow()
    
    await db.commit()
    
    return {"message": "Alert acknowledged", "alert_id": str(alert_id)}


@router.post("/drift/alerts/{alert_id}/resolve")
async def resolve_drift_alert(
    alert_id: UUID,
    resolution_note: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """Resolve a drift alert."""
    result = await db.execute(select(FeatureDriftAlert).where(FeatureDriftAlert.id == alert_id))
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    alert.status = "resolved"
    alert.resolved_at = datetime.utcnow()
    if resolution_note:
        alert.details = alert.details or {}
        alert.details["resolution_note"] = resolution_note
    
    await db.commit()
    
    return {"message": "Alert resolved", "alert_id": str(alert_id)}


# ============================================================
# Data Quality
# ============================================================

@router.get("/quality/feature/{feature_id}")
async def get_feature_quality(
    feature_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get data quality metrics for a feature."""
    feature_result = await db.execute(select(Feature).where(Feature.id == feature_id))
    feature = feature_result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    # Get latest statistics
    stats_result = await db.execute(
        select(FeatureStatistics)
        .where(FeatureStatistics.feature_id == feature_id)
        .order_by(FeatureStatistics.computed_at.desc())
        .limit(1)
    )
    stats = stats_result.scalar_one_or_none()
    
    quality_score = 100.0
    issues = []
    
    if stats:
        # Check null rate
        null_rate = stats.null_count / max(stats.count, 1)
        if null_rate > 0.1:
            quality_score -= 20
            issues.append({"type": "high_null_rate", "value": null_rate, "severity": "warning"})
        elif null_rate > 0.3:
            quality_score -= 40
            issues.append({"type": "very_high_null_rate", "value": null_rate, "severity": "critical"})
        
        # Check schema violations
        if stats.schema_violations > 0:
            quality_score -= min(stats.schema_violations * 5, 30)
            issues.append({"type": "schema_violations", "count": stats.schema_violations, "severity": "error"})
        
        # Check outliers
        if stats.outlier_count > stats.count * 0.05:
            quality_score -= 10
            issues.append({"type": "high_outlier_rate", "count": stats.outlier_count, "severity": "warning"})
    else:
        quality_score = 0
        issues.append({"type": "no_statistics", "message": "Statistics not computed", "severity": "error"})
    
    return {
        "feature_id": str(feature_id),
        "feature_name": feature.name,
        "quality_score": max(quality_score, 0),
        "issues": issues,
        "last_checked": stats.computed_at.isoformat() if stats else None
    }


@router.get("/quality/feature-set/{feature_set_id}")
async def get_feature_set_quality(
    feature_set_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get data quality summary for a feature set."""
    fs_result = await db.execute(select(FeatureSet).where(FeatureSet.id == feature_set_id))
    feature_set = fs_result.scalar_one_or_none()
    
    if not feature_set:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    total_score = 0
    feature_quality = []
    
    for feature in feature_set.features:
        stats_result = await db.execute(
            select(FeatureStatistics)
            .where(FeatureStatistics.feature_id == feature.id)
            .order_by(FeatureStatistics.computed_at.desc())
            .limit(1)
        )
        stats = stats_result.scalar_one_or_none()
        
        score = 100.0
        if stats:
            null_rate = stats.null_count / max(stats.count, 1)
            if null_rate > 0.1:
                score -= 20
            if stats.schema_violations > 0:
                score -= min(stats.schema_violations * 5, 30)
        else:
            score = 0
        
        total_score += score
        feature_quality.append({
            "feature_name": feature.name,
            "quality_score": max(score, 0)
        })
    
    avg_score = total_score / max(len(feature_set.features), 1)
    
    return {
        "feature_set_id": str(feature_set_id),
        "feature_set_name": feature_set.name,
        "overall_quality_score": round(avg_score, 1),
        "feature_count": len(feature_set.features),
        "features": feature_quality
    }


# ============================================================
# Monitoring Dashboard Data
# ============================================================

@router.get("/dashboard")
async def get_monitoring_dashboard(
    db: AsyncSession = Depends(get_db)
):
    """Get data for monitoring dashboard."""
    # Count features
    feature_count_result = await db.execute(select(func.count(Feature.id)))
    feature_count = feature_count_result.scalar() or 0
    
    # Count feature sets
    fs_count_result = await db.execute(select(func.count(FeatureSet.id)))
    fs_count = fs_count_result.scalar() or 0
    
    # Active drift alerts
    active_alerts_result = await db.execute(
        select(func.count(FeatureDriftAlert.id)).where(FeatureDriftAlert.status == "active")
    )
    active_alerts = active_alerts_result.scalar() or 0
    
    # Recent statistics computations
    recent_stats_result = await db.execute(
        select(func.count(FeatureStatistics.id))
        .where(FeatureStatistics.computed_at >= datetime.utcnow() - timedelta(hours=24))
    )
    recent_stats = recent_stats_result.scalar() or 0
    
    return {
        "summary": {
            "total_features": feature_count,
            "total_feature_sets": fs_count,
            "active_drift_alerts": active_alerts,
            "statistics_computed_24h": recent_stats
        },
        "timestamp": datetime.utcnow().isoformat()
    }


@router.get("/dashboard/alerts-by-severity")
async def get_alerts_by_severity(
    db: AsyncSession = Depends(get_db)
):
    """Get alert counts by severity."""
    counts = {}
    for severity in ["low", "medium", "high", "critical"]:
        result = await db.execute(
            select(func.count(FeatureDriftAlert.id))
            .where(and_(
                FeatureDriftAlert.severity == severity,
                FeatureDriftAlert.status == "active"
            ))
        )
        counts[severity] = result.scalar() or 0
    
    return {
        "severity_counts": counts,
        "total_active": sum(counts.values())
    }
