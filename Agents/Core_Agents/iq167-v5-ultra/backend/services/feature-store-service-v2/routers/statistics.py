"""
IQ-167 V5.0 ULTRA - Feature Store Service Statistics Router

Endpoints for computing and retrieving feature statistics and drift detection.
"""

import uuid
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
import statistics as stats_lib

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field

from database import get_db
from redis_client import get_redis, FeatureStoreRedisClient
from models import Feature, FeatureGroup, FeatureStatistics
from config import get_settings, STATISTICS_TYPES, DRIFT_DETECTION_METHODS

router = APIRouter()
settings = get_settings()


# =============================================================================
# SCHEMAS
# =============================================================================

class StatisticsComputeRequest(BaseModel):
    """Schema for computing statistics on sample data."""
    feature_id: str = Field(..., description="Feature to compute statistics for")
    data_sample: List[Any] = Field(..., min_items=1, description="Sample data")
    period_start: Optional[datetime] = None
    period_end: Optional[datetime] = None


class DriftDetectionRequest(BaseModel):
    """Schema for drift detection request."""
    feature_id: str
    reference_data: List[Any] = Field(..., min_items=10, description="Reference distribution")
    current_data: List[Any] = Field(..., min_items=10, description="Current distribution")
    method: Optional[str] = None


class StatisticsResponse(BaseModel):
    """Schema for statistics response."""
    id: str
    feature_id: str
    feature_name: Optional[str]
    computed_at: datetime
    period_start: Optional[datetime]
    period_end: Optional[datetime]
    count: Optional[int]
    null_count: Optional[int]
    null_ratio: Optional[float]
    unique_count: Optional[int]
    unique_ratio: Optional[float]
    min_value: Optional[float]
    max_value: Optional[float]
    mean_value: Optional[float]
    std_value: Optional[float]
    median_value: Optional[float]
    p25_value: Optional[float]
    p75_value: Optional[float]
    p95_value: Optional[float]
    p99_value: Optional[float]
    top_values: List[Dict[str, Any]]
    histogram: Dict[str, Any]
    drift_score: Optional[float]
    drift_detected: bool
    sample_size: Optional[int]
    computation_time_ms: Optional[float]
    created_at: datetime
    
    class Config:
        from_attributes = True


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.post("/compute", response_model=StatisticsResponse)
async def compute_statistics(
    data: StatisticsComputeRequest,
    db: AsyncSession = Depends(get_db),
    redis: FeatureStoreRedisClient = Depends(get_redis)
):
    """
    Compute statistics for a feature from sample data.
    
    Computes basic statistics, distribution metrics, and stores the results.
    """
    import time
    start_time = time.time()
    
    # Validate feature
    try:
        f_uuid = uuid.UUID(data.feature_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature ID format")
    
    result = await db.execute(
        select(Feature).options(selectinload(Feature.feature_group)).where(Feature.id == f_uuid)
    )
    feature = result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    # Compute statistics
    sample = data.data_sample
    numeric_values = []
    null_count = 0
    
    for v in sample:
        if v is None:
            null_count += 1
        else:
            try:
                numeric_values.append(float(v))
            except (ValueError, TypeError):
                pass
    
    count = len(sample)
    unique_values = set(str(v) for v in sample if v is not None)
    unique_count = len(unique_values)
    
    # Numerical statistics
    min_val = max_val = mean_val = std_val = median_val = None
    p25 = p75 = p95 = p99 = None
    
    if numeric_values:
        numeric_values.sort()
        min_val = min(numeric_values)
        max_val = max(numeric_values)
        mean_val = stats_lib.mean(numeric_values)
        std_val = stats_lib.stdev(numeric_values) if len(numeric_values) > 1 else 0.0
        median_val = stats_lib.median(numeric_values)
        
        # Percentiles
        n = len(numeric_values)
        p25 = numeric_values[int(n * 0.25)]
        p75 = numeric_values[int(n * 0.75)]
        p95 = numeric_values[int(n * 0.95)]
        p99 = numeric_values[int(n * 0.99)]
    
    # Top values (for categorical)
    from collections import Counter
    value_counts = Counter(str(v) for v in sample if v is not None)
    top_values = [
        {"value": val, "count": cnt, "percentage": cnt / count * 100}
        for val, cnt in value_counts.most_common(10)
    ]
    
    # Histogram (for numerical)
    histogram = {}
    if numeric_values:
        num_bins = min(20, len(set(numeric_values)))
        bin_width = (max_val - min_val) / num_bins if max_val != min_val else 1
        bins = [min_val + i * bin_width for i in range(num_bins + 1)]
        counts = [0] * num_bins
        
        for v in numeric_values:
            bin_idx = min(int((v - min_val) / bin_width), num_bins - 1)
            counts[bin_idx] += 1
        
        histogram = {"bins": bins, "counts": counts}
    
    computation_time_ms = (time.time() - start_time) * 1000
    
    # Store statistics
    feature_stats = FeatureStatistics(
        feature_id=f_uuid,
        computed_at=datetime.utcnow(),
        period_start=data.period_start,
        period_end=data.period_end,
        count=count,
        null_count=null_count,
        null_ratio=null_count / count if count > 0 else 0,
        unique_count=unique_count,
        unique_ratio=unique_count / count if count > 0 else 0,
        min_value=min_val,
        max_value=max_val,
        mean_value=mean_val,
        std_value=std_val,
        median_value=median_val,
        p25_value=p25,
        p75_value=p75,
        p95_value=p95,
        p99_value=p99,
        top_values=top_values,
        histogram=histogram,
        sample_size=count,
        computation_time_ms=computation_time_ms
    )
    
    db.add(feature_stats)
    
    # Update feature's latest statistics
    feature.statistics = {
        "count": count,
        "null_ratio": null_count / count if count > 0 else 0,
        "mean": mean_val,
        "std": std_val,
        "min": min_val,
        "max": max_val,
        "computed_at": datetime.utcnow().isoformat()
    }
    
    await db.commit()
    await db.refresh(feature_stats)
    
    # Cache in Redis
    await redis.update_feature_statistics(
        feature.name,
        str(feature.feature_group_id),
        feature.statistics
    )
    
    return StatisticsResponse(
        id=str(feature_stats.id),
        feature_id=str(feature_stats.feature_id),
        feature_name=feature.name,
        computed_at=feature_stats.computed_at,
        period_start=feature_stats.period_start,
        period_end=feature_stats.period_end,
        count=feature_stats.count,
        null_count=feature_stats.null_count,
        null_ratio=feature_stats.null_ratio,
        unique_count=feature_stats.unique_count,
        unique_ratio=feature_stats.unique_ratio,
        min_value=feature_stats.min_value,
        max_value=feature_stats.max_value,
        mean_value=feature_stats.mean_value,
        std_value=feature_stats.std_value,
        median_value=feature_stats.median_value,
        p25_value=feature_stats.p25_value,
        p75_value=feature_stats.p75_value,
        p95_value=feature_stats.p95_value,
        p99_value=feature_stats.p99_value,
        top_values=feature_stats.top_values,
        histogram=feature_stats.histogram,
        drift_score=feature_stats.drift_score,
        drift_detected=feature_stats.drift_detected,
        sample_size=feature_stats.sample_size,
        computation_time_ms=feature_stats.computation_time_ms,
        created_at=feature_stats.created_at
    )


@router.get("/feature/{feature_id}", response_model=List[StatisticsResponse])
async def get_feature_statistics(
    feature_id: str,
    limit: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """Get historical statistics for a feature."""
    try:
        f_uuid = uuid.UUID(feature_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature ID format")
    
    result = await db.execute(
        select(FeatureStatistics)
        .where(FeatureStatistics.feature_id == f_uuid)
        .order_by(FeatureStatistics.computed_at.desc())
        .limit(limit)
    )
    stats_list = result.scalars().all()
    
    return [
        StatisticsResponse(
            id=str(s.id),
            feature_id=str(s.feature_id),
            feature_name=None,
            computed_at=s.computed_at,
            period_start=s.period_start,
            period_end=s.period_end,
            count=s.count,
            null_count=s.null_count,
            null_ratio=s.null_ratio,
            unique_count=s.unique_count,
            unique_ratio=s.unique_ratio,
            min_value=s.min_value,
            max_value=s.max_value,
            mean_value=s.mean_value,
            std_value=s.std_value,
            median_value=s.median_value,
            p25_value=s.p25_value,
            p75_value=s.p75_value,
            p95_value=s.p95_value,
            p99_value=s.p99_value,
            top_values=s.top_values,
            histogram=s.histogram,
            drift_score=s.drift_score,
            drift_detected=s.drift_detected,
            sample_size=s.sample_size,
            computation_time_ms=s.computation_time_ms,
            created_at=s.created_at
        )
        for s in stats_list
    ]


@router.get("/feature/{feature_id}/latest")
async def get_latest_statistics(
    feature_id: str,
    db: AsyncSession = Depends(get_db),
    redis: FeatureStoreRedisClient = Depends(get_redis)
):
    """Get latest statistics for a feature."""
    try:
        f_uuid = uuid.UUID(feature_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature ID format")
    
    result = await db.execute(
        select(Feature).where(Feature.id == f_uuid)
    )
    feature = result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    # Try Redis first
    cached = await redis.get_feature_statistics(feature.name, str(feature.feature_group_id))
    if cached:
        return {
            "feature_id": feature_id,
            "feature_name": feature.name,
            "statistics": cached,
            "source": "redis"
        }
    
    return {
        "feature_id": feature_id,
        "feature_name": feature.name,
        "statistics": feature.statistics,
        "source": "database"
    }


@router.post("/drift/detect")
async def detect_drift(
    data: DriftDetectionRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Detect distribution drift between reference and current data.
    
    Uses statistical tests to identify significant changes in feature distributions.
    """
    # Validate feature
    try:
        f_uuid = uuid.UUID(data.feature_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feature ID format")
    
    result = await db.execute(
        select(Feature).where(Feature.id == f_uuid)
    )
    feature = result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    # Determine drift detection method
    method = data.method or feature.drift_method or "psi"
    
    if method not in DRIFT_DETECTION_METHODS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid drift method. Must be one of: {list(DRIFT_DETECTION_METHODS.keys())}"
        )
    
    # Convert to numeric
    ref_values = [float(v) for v in data.reference_data if v is not None]
    curr_values = [float(v) for v in data.current_data if v is not None]
    
    if len(ref_values) < 10 or len(curr_values) < 10:
        raise HTTPException(
            status_code=400,
            detail="Need at least 10 numeric values in each dataset"
        )
    
    # Calculate drift
    drift_score = 0.0
    drift_detected = False
    threshold = feature.drift_threshold or DRIFT_DETECTION_METHODS[method]["default_threshold"]
    
    if method == "psi":
        # Population Stability Index
        def calculate_psi(expected, actual, buckets=10):
            min_val = min(min(expected), min(actual))
            max_val = max(max(expected), max(actual))
            breakpoints = [min_val + i * (max_val - min_val) / buckets for i in range(buckets + 1)]
            
            def bucket_percentages(data):
                counts = [0] * buckets
                for v in data:
                    for i in range(buckets):
                        if breakpoints[i] <= v < breakpoints[i + 1] or (i == buckets - 1 and v == breakpoints[i + 1]):
                            counts[i] += 1
                            break
                return [c / len(data) + 0.0001 for c in counts]  # Add small value to avoid log(0)
            
            exp_pct = bucket_percentages(expected)
            act_pct = bucket_percentages(actual)
            
            import math
            psi = sum((a - e) * math.log(a / e) for a, e in zip(act_pct, exp_pct))
            return psi
        
        drift_score = calculate_psi(ref_values, curr_values)
        drift_detected = drift_score > threshold
    
    elif method == "ks_test":
        # Kolmogorov-Smirnov test
        from scipy import stats as scipy_stats
        statistic, p_value = scipy_stats.ks_2samp(ref_values, curr_values)
        drift_score = statistic
        drift_detected = p_value < threshold
    
    # Update feature if drift detected
    if feature.drift_detection_enabled:
        # Store drift detection result in latest statistics
        result = await db.execute(
            select(FeatureStatistics)
            .where(FeatureStatistics.feature_id == f_uuid)
            .order_by(FeatureStatistics.computed_at.desc())
            .limit(1)
        )
        latest_stats = result.scalar_one_or_none()
        
        if latest_stats:
            latest_stats.drift_score = drift_score
            latest_stats.drift_detected = drift_detected
            await db.commit()
    
    return {
        "feature_id": data.feature_id,
        "feature_name": feature.name,
        "method": method,
        "drift_score": drift_score,
        "threshold": threshold,
        "drift_detected": drift_detected,
        "reference_size": len(ref_values),
        "current_size": len(curr_values),
        "timestamp": datetime.utcnow().isoformat()
    }


@router.get("/types")
async def list_statistics_types():
    """List all available statistics types."""
    return STATISTICS_TYPES


@router.get("/drift-methods")
async def list_drift_methods():
    """List all available drift detection methods."""
    return DRIFT_DETECTION_METHODS
