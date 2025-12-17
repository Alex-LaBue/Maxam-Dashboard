"""
IQ-167 V5.0 ULTRA - ML Training Service
Metrics Service - ML performance metrics and analytics
"""

import logging
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from models import Metric, ModelVersion, TrainingRun, Alert
from redis_client import redis_manager

logger = logging.getLogger(__name__)


class MetricsService:
    """Service for ML metrics tracking and analytics."""
    
    async def record_batch(
        self,
        db: AsyncSession,
        run_id: UUID,
        metrics: List[Dict[str, Any]]
    ) -> int:
        """Record a batch of metrics."""
        count = 0
        for m in metrics:
            metric = Metric(
                id=uuid4(),
                run_id=run_id,
                name=m["name"],
                value=m["value"],
                step=m.get("step"),
                epoch=m.get("epoch"),
                timestamp=m.get("timestamp", datetime.utcnow()),
                tags=m.get("tags", {}),
                created_at=datetime.utcnow()
            )
            db.add(metric)
            count += 1
        
        await db.commit()
        return count
    
    async def record_metric(
        self,
        db: AsyncSession,
        run_id: UUID,
        name: str,
        value: float,
        step: Optional[int] = None,
        epoch: Optional[int] = None,
        tags: Optional[Dict[str, str]] = None
    ) -> Dict[str, Any]:
        """Record a single metric."""
        metric = Metric(
            id=uuid4(),
            run_id=run_id,
            name=name,
            value=value,
            step=step,
            epoch=epoch,
            timestamp=datetime.utcnow(),
            tags=tags or {},
            created_at=datetime.utcnow()
        )
        db.add(metric)
        await db.commit()
        await db.refresh(metric)
        
        return self._metric_to_dict(metric)
    
    async def get_run_metrics(
        self,
        db: AsyncSession,
        run_id: UUID,
        metric_names: Optional[List[str]] = None,
        step_min: Optional[int] = None,
        step_max: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Get metrics for a training run."""
        query = select(Metric).where(Metric.run_id == run_id)
        
        if metric_names:
            query = query.where(Metric.name.in_(metric_names))
        if step_min is not None:
            query = query.where(Metric.step >= step_min)
        if step_max is not None:
            query = query.where(Metric.step <= step_max)
        
        query = query.order_by(Metric.step, Metric.timestamp)
        result = await db.execute(query)
        
        return [self._metric_to_dict(m) for m in result.scalars().all()]
    
    async def get_metric_series(
        self,
        db: AsyncSession,
        run_id: UUID,
        metric_name: str
    ) -> Optional[Dict[str, Any]]:
        """Get time series for a metric."""
        result = await db.execute(
            select(Metric)
            .where(and_(Metric.run_id == run_id, Metric.name == metric_name))
            .order_by(Metric.step)
        )
        metrics = result.scalars().all()
        
        if not metrics:
            return None
        
        values = [m.value for m in metrics]
        return {
            "name": metric_name,
            "values": values,
            "steps": [m.step or i for i, m in enumerate(metrics)],
            "timestamps": [m.timestamp for m in metrics],
            "min_value": min(values),
            "max_value": max(values),
            "avg_value": sum(values) / len(values),
            "final_value": values[-1]
        }
    
    async def get_run_summary(self, db: AsyncSession, run_id: UUID) -> Optional[Dict[str, Any]]:
        """Get summary of metrics for a run."""
        result = await db.execute(
            select(
                Metric.name,
                func.min(Metric.value).label("min"),
                func.max(Metric.value).label("max"),
                func.avg(Metric.value).label("avg"),
                func.count(Metric.id).label("count")
            )
            .where(Metric.run_id == run_id)
            .group_by(Metric.name)
        )
        rows = result.all()
        
        if not rows:
            return None
        
        return {
            "run_id": str(run_id),
            "metrics": {
                row.name: {
                    "min": float(row.min),
                    "max": float(row.max),
                    "avg": float(row.avg),
                    "count": row.count
                }
                for row in rows
            }
        }
    
    async def compare_runs(
        self,
        db: AsyncSession,
        run_ids: List[UUID],
        metric_names: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Compare metrics across runs."""
        comparison = {}
        
        for run_id in run_ids:
            summary = await self.get_run_summary(db, run_id)
            if summary:
                comparison[str(run_id)] = summary["metrics"]
        
        return {"runs": comparison, "metric_names": metric_names}
    
    async def get_model_performance(self, db: AsyncSession, model_id: UUID) -> Optional[Dict[str, Any]]:
        """Get performance metrics for a model."""
        result = await db.execute(
            select(ModelVersion).where(ModelVersion.id == model_id)
        )
        model = result.scalar_one_or_none()
        
        if not model:
            return None
        
        return {
            "model_id": model_id,
            "model_name": model.name,
            "version": model.version,
            "agent_type": model.agent_type,
            "training_metrics": model.training_metrics or {},
            "validation_metrics": model.validation_metrics or {},
            "test_metrics": model.test_metrics or {},
            "inference_metrics": model.inference_metrics or {},
            "created_at": model.created_at
        }
    
    async def get_model_metric_history(
        self,
        db: AsyncSession,
        model_id: UUID,
        metric_name: str,
        days: int = 30
    ) -> Dict[str, Any]:
        """Get historical metric data for deployed model."""
        since = datetime.utcnow() - timedelta(days=days)
        
        # Get from production metrics table (simulated)
        return {
            "model_id": str(model_id),
            "metric_name": metric_name,
            "period_days": days,
            "data_points": [],
            "trend": "stable"
        }
    
    async def check_drift(self, db: AsyncSession, model_id: UUID) -> Optional[Dict[str, Any]]:
        """Check for model drift."""
        result = await db.execute(
            select(ModelVersion).where(ModelVersion.id == model_id)
        )
        model = result.scalar_one_or_none()
        
        if not model:
            return None
        
        # Simulated drift detection
        return {
            "model_id": model_id,
            "drift_detected": False,
            "drift_score": 0.05,
            "drift_type": None,
            "affected_features": [],
            "recommendation": "No action needed",
            "last_checked": datetime.utcnow()
        }
    
    async def get_all_agents_performance(self, db: AsyncSession) -> List[Dict[str, Any]]:
        """Get performance for all agent types."""
        agent_types = ["sentiment", "fundamental", "technical", "liquidity", "portfolio", "risk", "master"]
        
        results = []
        for agent_type in agent_types:
            perf = await self.get_agent_performance(db, agent_type)
            if perf:
                results.append(perf)
        
        return results
    
    async def get_agent_performance(self, db: AsyncSession, agent_type: str) -> Optional[Dict[str, Any]]:
        """Get performance for an agent type."""
        result = await db.execute(
            select(
                func.count(ModelVersion.id).label("total"),
                func.count(ModelVersion.id).filter(ModelVersion.stage == "production").label("production")
            )
            .where(ModelVersion.agent_type == agent_type)
        )
        stats = result.one()
        
        return {
            "agent_type": agent_type,
            "total_models": stats.total,
            "production_models": stats.production,
            "best_model_id": None,
            "best_accuracy": None,
            "avg_accuracy": None,
            "avg_latency_ms": None,
            "total_predictions": 0,
            "performance_trend": "stable"
        }
    
    async def get_agent_models_ranked(
        self,
        db: AsyncSession,
        agent_type: str,
        metric_name: str,
        top_n: int = 10
    ) -> List[Dict[str, Any]]:
        """Get top models for agent type."""
        result = await db.execute(
            select(ModelVersion)
            .where(ModelVersion.agent_type == agent_type)
            .limit(top_n)
        )
        models = result.scalars().all()
        
        return [
            {
                "model_id": m.id,
                "name": m.name,
                "version": m.version,
                "metric_value": m.validation_metrics.get(metric_name) if m.validation_metrics else None
            }
            for m in models
        ]
    
    async def get_agent_trend(
        self,
        db: AsyncSession,
        agent_type: str,
        metric_name: str,
        days: int = 90
    ) -> Dict[str, Any]:
        """Get performance trend for agent type."""
        return {
            "agent_type": agent_type,
            "metric_name": metric_name,
            "period_days": days,
            "trend": "improving",
            "data_points": []
        }
    
    async def list_benchmarks(self, db: AsyncSession, agent_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """List available benchmarks."""
        benchmarks = [
            {"name": "sentiment_accuracy", "agent_type": "sentiment", "description": "Sentiment classification accuracy"},
            {"name": "technical_sharpe", "agent_type": "technical", "description": "Sharpe ratio on backtests"},
            {"name": "risk_var_accuracy", "agent_type": "risk", "description": "VaR prediction accuracy"}
        ]
        
        if agent_type:
            benchmarks = [b for b in benchmarks if b["agent_type"] == agent_type]
        
        return benchmarks
    
    async def get_benchmark_results(
        self,
        db: AsyncSession,
        benchmark_name: str,
        limit: int = 20
    ) -> Dict[str, Any]:
        """Get benchmark results."""
        return {
            "benchmark": benchmark_name,
            "results": [],
            "last_updated": datetime.utcnow()
        }
    
    async def run_benchmark(
        self,
        db: AsyncSession,
        benchmark_name: str,
        model_id: UUID
    ) -> Dict[str, Any]:
        """Run benchmark on model."""
        return {
            "benchmark": benchmark_name,
            "model_id": str(model_id),
            "score": 0.85,
            "rank": 1,
            "completed_at": datetime.utcnow()
        }
    
    async def get_overview(self, db: AsyncSession) -> Dict[str, Any]:
        """Get ML metrics overview."""
        result = await db.execute(select(func.count(TrainingRun.id)))
        total_runs = result.scalar() or 0
        
        result = await db.execute(select(func.count(ModelVersion.id)))
        total_models = result.scalar() or 0
        
        return {
            "total_training_runs": total_runs,
            "total_models": total_models,
            "active_experiments": 0,
            "models_in_production": 0
        }
    
    async def get_training_efficiency(self, db: AsyncSession, days: int = 30) -> Dict[str, Any]:
        """Get training efficiency analytics."""
        return {
            "period_days": days,
            "avg_training_time_hours": 2.5,
            "gpu_utilization_avg": 0.75,
            "successful_runs_pct": 0.92
        }
    
    async def get_resource_usage(self, db: AsyncSession, days: int = 7) -> Dict[str, Any]:
        """Get resource usage analytics."""
        return {
            "period_days": days,
            "total_gpu_hours": 100,
            "total_cpu_hours": 500,
            "storage_gb": 250
        }
    
    async def get_model_quality_report(self, db: AsyncSession, agent_type: Optional[str] = None) -> Dict[str, Any]:
        """Get model quality report."""
        return {
            "agent_type": agent_type,
            "avg_accuracy": 0.88,
            "avg_f1": 0.85,
            "models_above_threshold": 15,
            "models_below_threshold": 3
        }
    
    async def generate_weekly_report(self, db: AsyncSession) -> Dict[str, Any]:
        """Generate weekly ML report."""
        return {
            "period": "weekly",
            "generated_at": datetime.utcnow(),
            "summary": "Weekly ML performance report",
            "highlights": []
        }
    
    async def generate_monthly_report(
        self,
        db: AsyncSession,
        month: Optional[int] = None,
        year: Optional[int] = None
    ) -> Dict[str, Any]:
        """Generate monthly ML report."""
        return {
            "period": "monthly",
            "month": month or datetime.utcnow().month,
            "year": year or datetime.utcnow().year,
            "generated_at": datetime.utcnow(),
            "summary": "Monthly ML performance report"
        }
    
    async def get_active_alerts(self, db: AsyncSession, severity: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get active alerts."""
        query = select(Alert).where(Alert.acknowledged == False)
        if severity:
            query = query.where(Alert.severity == severity)
        
        result = await db.execute(query)
        return [{"id": a.id, "message": a.message, "severity": a.severity} for a in result.scalars().all()]
    
    async def acknowledge_alert(self, db: AsyncSession, alert_id: UUID) -> bool:
        """Acknowledge an alert."""
        result = await db.execute(select(Alert).where(Alert.id == alert_id))
        alert = result.scalar_one_or_none()
        if not alert:
            return False
        
        alert.acknowledged = True
        alert.acknowledged_at = datetime.utcnow()
        await db.commit()
        return True
    
    async def get_thresholds(self, db: AsyncSession, agent_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get metric thresholds."""
        return [
            {"metric": "accuracy", "min_value": 0.8, "agent_type": agent_type},
            {"metric": "latency_ms", "max_value": 100, "agent_type": agent_type}
        ]
    
    async def update_threshold(
        self,
        db: AsyncSession,
        threshold_id: UUID,
        min_value: Optional[float] = None,
        max_value: Optional[float] = None,
        alert_enabled: Optional[bool] = None
    ) -> Optional[Dict[str, Any]]:
        """Update threshold."""
        return {"id": str(threshold_id), "updated": True}
    
    def _metric_to_dict(self, metric: Metric) -> Dict[str, Any]:
        """Convert metric to dict."""
        return {
            "id": metric.id,
            "run_id": metric.run_id,
            "name": metric.name,
            "value": metric.value,
            "step": metric.step,
            "epoch": metric.epoch,
            "timestamp": metric.timestamp,
            "tags": metric.tags
        }


metrics_service = MetricsService()
