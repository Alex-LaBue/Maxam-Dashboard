"""
IQ-167 V5.0 ULTRA - Feature Store Service
Statistics Service - Feature statistics and drift detection.
"""

import logging
import math
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, and_, func

from models import Feature, FeatureStatistics, FeatureDriftAlert
from redis_client import redis_manager

logger = logging.getLogger(__name__)


class StatisticsService:
    """Service for computing and managing feature statistics."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ================================================================
    # Statistics Computation
    # ================================================================
    
    async def compute_statistics(
        self,
        feature_id: UUID,
        values: List[Any],
        window_start: datetime,
        window_end: datetime
    ) -> FeatureStatistics:
        """Compute statistics for a feature from raw values."""
        # Get feature for dtype
        result = await self.db.execute(
            select(Feature).where(Feature.id == feature_id)
        )
        feature = result.scalar_one_or_none()
        if not feature:
            raise ValueError(f"Feature {feature_id} not found")
        
        # Basic counts
        total_count = len(values)
        null_count = sum(1 for v in values if v is None)
        non_null_values = [v for v in values if v is not None]
        
        stats = FeatureStatistics(
            id=uuid4(),
            feature_id=feature_id,
            window_start=window_start,
            window_end=window_end,
            count=total_count,
            null_count=null_count,
            computed_at=datetime.utcnow()
        )
        
        # Compute based on dtype
        if feature.dtype in ["float64", "float32", "int64"]:
            stats = self._compute_numeric_stats(stats, non_null_values)
        elif feature.dtype == "string":
            stats = self._compute_categorical_stats(stats, non_null_values)
        
        self.db.add(stats)
        await self.db.commit()
        await self.db.refresh(stats)
        
        # Update feature with latest stats
        feature.null_percentage = null_count / total_count if total_count > 0 else 0
        feature.cardinality = stats.unique_count
        feature.mean_value = stats.mean
        feature.std_value = stats.std
        await self.db.commit()
        
        # Cache stats
        await redis_manager.cache_feature_stats(
            str(feature_id),
            {
                "count": stats.count,
                "null_count": stats.null_count,
                "mean": stats.mean,
                "std": stats.std,
                "min": stats.min_value,
                "max": stats.max_value
            }
        )
        
        return stats
    
    def _compute_numeric_stats(
        self,
        stats: FeatureStatistics,
        values: List[float]
    ) -> FeatureStatistics:
        """Compute statistics for numeric features."""
        if not values:
            return stats
        
        n = len(values)
        sorted_values = sorted(values)
        
        # Basic stats
        stats.unique_count = len(set(values))
        stats.min_value = min(values)
        stats.max_value = max(values)
        stats.mean = sum(values) / n
        
        # Standard deviation
        variance = sum((x - stats.mean) ** 2 for x in values) / n
        stats.std = math.sqrt(variance)
        
        # Percentiles
        def percentile(p: float) -> float:
            k = (n - 1) * p
            f = math.floor(k)
            c = math.ceil(k)
            if f == c:
                return sorted_values[int(k)]
            return sorted_values[int(f)] * (c - k) + sorted_values[int(c)] * (k - f)
        
        stats.percentile_25 = percentile(0.25)
        stats.percentile_50 = percentile(0.50)
        stats.percentile_75 = percentile(0.75)
        stats.percentile_95 = percentile(0.95)
        stats.percentile_99 = percentile(0.99)
        
        # Histogram (10 bins)
        bin_count = 10
        bin_width = (stats.max_value - stats.min_value) / bin_count if stats.max_value != stats.min_value else 1
        histogram = {f"bin_{i}": 0 for i in range(bin_count)}
        for v in values:
            bin_idx = min(int((v - stats.min_value) / bin_width), bin_count - 1)
            histogram[f"bin_{bin_idx}"] += 1
        stats.histogram = histogram
        
        # Detect outliers (IQR method)
        iqr = stats.percentile_75 - stats.percentile_25
        lower_bound = stats.percentile_25 - 1.5 * iqr
        upper_bound = stats.percentile_75 + 1.5 * iqr
        stats.outlier_count = sum(1 for v in values if v < lower_bound or v > upper_bound)
        
        return stats
    
    def _compute_categorical_stats(
        self,
        stats: FeatureStatistics,
        values: List[str]
    ) -> FeatureStatistics:
        """Compute statistics for categorical features."""
        if not values:
            return stats
        
        # Value counts
        value_counts = {}
        for v in values:
            value_counts[v] = value_counts.get(v, 0) + 1
        
        stats.unique_count = len(value_counts)
        
        # Top values (limit to 100)
        sorted_counts = sorted(value_counts.items(), key=lambda x: x[1], reverse=True)
        stats.value_counts = dict(sorted_counts[:100])
        
        return stats
    
    # ================================================================
    # Statistics Retrieval
    # ================================================================
    
    async def get_statistics(
        self,
        feature_id: UUID,
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None
    ) -> Optional[FeatureStatistics]:
        """Get statistics for a feature."""
        query = select(FeatureStatistics).where(
            FeatureStatistics.feature_id == feature_id
        )
        
        if window_start:
            query = query.where(FeatureStatistics.window_start >= window_start)
        if window_end:
            query = query.where(FeatureStatistics.window_end <= window_end)
        
        query = query.order_by(FeatureStatistics.computed_at.desc()).limit(1)
        
        result = await self.db.execute(query)
        return result.scalar_one_or_none()
    
    async def get_statistics_history(
        self,
        feature_id: UUID,
        days: int = 30,
        limit: int = 100
    ) -> List[FeatureStatistics]:
        """Get historical statistics for a feature."""
        since = datetime.utcnow() - timedelta(days=days)
        
        query = select(FeatureStatistics).where(
            and_(
                FeatureStatistics.feature_id == feature_id,
                FeatureStatistics.computed_at >= since
            )
        ).order_by(FeatureStatistics.computed_at.desc()).limit(limit)
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
    
    async def get_cached_statistics(self, feature_id: UUID) -> Optional[Dict[str, Any]]:
        """Get cached statistics from Redis."""
        return await redis_manager.get_feature_stats(str(feature_id))
    
    # ================================================================
    # Drift Detection
    # ================================================================
    
    async def detect_drift(
        self,
        feature_id: UUID,
        baseline_stats_id: UUID,
        current_stats_id: UUID,
        thresholds: Optional[Dict[str, float]] = None
    ) -> Optional[FeatureDriftAlert]:
        """
        Detect drift between baseline and current statistics.
        """
        # Get statistics
        baseline = await self.db.execute(
            select(FeatureStatistics).where(FeatureStatistics.id == baseline_stats_id)
        )
        baseline_stats = baseline.scalar_one_or_none()
        
        current = await self.db.execute(
            select(FeatureStatistics).where(FeatureStatistics.id == current_stats_id)
        )
        current_stats = current.scalar_one_or_none()
        
        if not baseline_stats or not current_stats:
            raise ValueError("Statistics not found")
        
        # Default thresholds
        thresholds = thresholds or {
            "mean_shift": 0.5,  # std deviations
            "std_change": 0.3,  # relative change
            "null_rate_change": 0.1,  # absolute change
            "distribution": 0.1  # PSI threshold
        }
        
        drift_details = {}
        drift_score = 0.0
        drift_type = None
        
        # Mean shift detection
        if baseline_stats.mean is not None and current_stats.mean is not None:
            if baseline_stats.std and baseline_stats.std > 0:
                mean_shift = abs(current_stats.mean - baseline_stats.mean) / baseline_stats.std
                drift_details["mean_shift_std"] = mean_shift
                if mean_shift > thresholds["mean_shift"]:
                    drift_score = max(drift_score, min(mean_shift / thresholds["mean_shift"], 1.0))
                    drift_type = "mean_shift"
        
        # Std change detection
        if baseline_stats.std is not None and current_stats.std is not None:
            if baseline_stats.std > 0:
                std_change = abs(current_stats.std - baseline_stats.std) / baseline_stats.std
                drift_details["std_change"] = std_change
                if std_change > thresholds["std_change"]:
                    drift_score = max(drift_score, min(std_change / thresholds["std_change"], 1.0))
                    drift_type = drift_type or "variance_shift"
        
        # Null rate change
        baseline_null_rate = baseline_stats.null_count / baseline_stats.count if baseline_stats.count > 0 else 0
        current_null_rate = current_stats.null_count / current_stats.count if current_stats.count > 0 else 0
        null_rate_change = abs(current_null_rate - baseline_null_rate)
        drift_details["null_rate_change"] = null_rate_change
        if null_rate_change > thresholds["null_rate_change"]:
            drift_score = max(drift_score, min(null_rate_change / thresholds["null_rate_change"], 1.0))
            drift_type = drift_type or "null_rate_drift"
        
        # PSI (Population Stability Index) for distribution drift
        if baseline_stats.histogram and current_stats.histogram:
            psi = self._calculate_psi(baseline_stats.histogram, current_stats.histogram)
            drift_details["psi"] = psi
            if psi > thresholds["distribution"]:
                drift_score = max(drift_score, min(psi / 0.25, 1.0))  # 0.25 is major shift
                drift_type = drift_type or "distribution_drift"
        
        # No significant drift
        if drift_score < 0.3:
            return None
        
        # Determine severity
        if drift_score >= 0.8:
            severity = "critical"
        elif drift_score >= 0.6:
            severity = "high"
        elif drift_score >= 0.4:
            severity = "medium"
        else:
            severity = "low"
        
        # Create alert
        alert = FeatureDriftAlert(
            id=uuid4(),
            feature_id=feature_id,
            drift_type=drift_type or "unknown",
            drift_score=drift_score,
            threshold=thresholds.get(drift_type, 0.5) if drift_type else 0.5,
            baseline_stats_id=baseline_stats_id,
            current_stats_id=current_stats_id,
            details=drift_details,
            severity=severity,
            status="active",
            detected_at=datetime.utcnow()
        )
        
        self.db.add(alert)
        await self.db.commit()
        await self.db.refresh(alert)
        
        return alert
    
    def _calculate_psi(
        self,
        baseline_hist: Dict[str, int],
        current_hist: Dict[str, int]
    ) -> float:
        """Calculate Population Stability Index."""
        # Get total counts
        baseline_total = sum(baseline_hist.values())
        current_total = sum(current_hist.values())
        
        if baseline_total == 0 or current_total == 0:
            return 0.0
        
        psi = 0.0
        epsilon = 0.0001  # Avoid log(0)
        
        # Get all bins
        all_bins = set(baseline_hist.keys()) | set(current_hist.keys())
        
        for bin_name in all_bins:
            baseline_pct = (baseline_hist.get(bin_name, 0) + epsilon) / baseline_total
            current_pct = (current_hist.get(bin_name, 0) + epsilon) / current_total
            
            psi += (current_pct - baseline_pct) * math.log(current_pct / baseline_pct)
        
        return psi
    
    # ================================================================
    # Alert Management
    # ================================================================
    
    async def get_alerts(
        self,
        feature_id: Optional[UUID] = None,
        status: Optional[str] = None,
        severity: Optional[str] = None,
        limit: int = 50
    ) -> List[FeatureDriftAlert]:
        """Get drift alerts with filters."""
        query = select(FeatureDriftAlert)
        
        if feature_id:
            query = query.where(FeatureDriftAlert.feature_id == feature_id)
        if status:
            query = query.where(FeatureDriftAlert.status == status)
        if severity:
            query = query.where(FeatureDriftAlert.severity == severity)
        
        query = query.order_by(FeatureDriftAlert.detected_at.desc()).limit(limit)
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
    
    async def acknowledge_alert(
        self,
        alert_id: UUID,
        acknowledged_by: str
    ) -> FeatureDriftAlert:
        """Acknowledge a drift alert."""
        result = await self.db.execute(
            select(FeatureDriftAlert).where(FeatureDriftAlert.id == alert_id)
        )
        alert = result.scalar_one_or_none()
        
        if not alert:
            raise ValueError(f"Alert {alert_id} not found")
        
        alert.status = "acknowledged"
        alert.acknowledged_by = acknowledged_by
        alert.acknowledged_at = datetime.utcnow()
        
        await self.db.commit()
        await self.db.refresh(alert)
        
        return alert
    
    async def resolve_alert(self, alert_id: UUID) -> FeatureDriftAlert:
        """Resolve a drift alert."""
        result = await self.db.execute(
            select(FeatureDriftAlert).where(FeatureDriftAlert.id == alert_id)
        )
        alert = result.scalar_one_or_none()
        
        if not alert:
            raise ValueError(f"Alert {alert_id} not found")
        
        alert.status = "resolved"
        alert.resolved_at = datetime.utcnow()
        
        await self.db.commit()
        await self.db.refresh(alert)
        
        return alert
    
    # ================================================================
    # Data Quality
    # ================================================================
    
    async def get_data_quality_report(
        self,
        feature_id: UUID
    ) -> Dict[str, Any]:
        """Generate data quality report for a feature."""
        # Get feature
        result = await self.db.execute(
            select(Feature).where(Feature.id == feature_id)
        )
        feature = result.scalar_one_or_none()
        
        if not feature:
            raise ValueError(f"Feature {feature_id} not found")
        
        # Get latest statistics
        stats = await self.get_statistics(feature_id)
        
        # Get recent alerts
        alerts = await self.get_alerts(feature_id=feature_id, status="active", limit=10)
        
        # Calculate quality scores
        completeness = 1 - (feature.null_percentage or 0)
        
        # Validity score based on constraints
        validity = 1.0
        if stats:
            if feature.min_value is not None and stats.min_value is not None:
                if stats.min_value < feature.min_value:
                    validity -= 0.2
            if feature.max_value is not None and stats.max_value is not None:
                if stats.max_value > feature.max_value:
                    validity -= 0.2
        
        # Consistency (no active drift alerts)
        consistency = 1.0 - (len(alerts) * 0.1)
        consistency = max(0, consistency)
        
        # Overall quality
        overall_quality = (completeness + validity + consistency) / 3
        
        return {
            "feature_id": str(feature_id),
            "feature_name": feature.name,
            "quality_scores": {
                "overall": round(overall_quality, 3),
                "completeness": round(completeness, 3),
                "validity": round(validity, 3),
                "consistency": round(consistency, 3)
            },
            "statistics": {
                "count": stats.count if stats else None,
                "null_percentage": feature.null_percentage,
                "cardinality": feature.cardinality,
                "mean": feature.mean_value,
                "std": feature.std_value
            },
            "active_alerts": len(alerts),
            "computed_at": datetime.utcnow().isoformat()
        }
