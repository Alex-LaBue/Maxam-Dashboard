"""
IQ-167 V5.0 ULTRA - ML Training Service
Metrics Router - ML performance metrics and model analytics
"""

import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services.metrics_service import metrics_service

logger = logging.getLogger(__name__)
router = APIRouter()


# ============================================================
# Schemas
# ============================================================

class MetricRecord(BaseModel):
    """Single metric record."""
    name: str = Field(..., description="Metric name")
    value: float = Field(..., description="Metric value")
    step: Optional[int] = Field(None, description="Training step")
    epoch: Optional[int] = Field(None, description="Training epoch")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    tags: Dict[str, str] = Field(default_factory=dict)


class MetricsBatchCreate(BaseModel):
    """Batch create metrics."""
    run_id: UUID = Field(..., description="Training run ID")
    metrics: List[MetricRecord] = Field(..., min_items=1, max_items=1000)


class MetricResponse(BaseModel):
    """Metric response."""
    id: UUID
    run_id: UUID
    name: str
    value: float
    step: Optional[int]
    epoch: Optional[int]
    timestamp: datetime
    tags: Dict[str, str]


class MetricSeriesResponse(BaseModel):
    """Time series metric response."""
    name: str
    values: List[float]
    steps: List[int]
    timestamps: List[datetime]
    min_value: float
    max_value: float
    avg_value: float
    final_value: float


class ModelPerformanceResponse(BaseModel):
    """Model performance metrics."""
    model_id: UUID
    model_name: str
    version: str
    agent_type: str
    training_metrics: Dict[str, float]
    validation_metrics: Dict[str, float]
    test_metrics: Dict[str, float]
    inference_metrics: Dict[str, float]
    created_at: datetime


class AgentPerformanceResponse(BaseModel):
    """Agent performance across models."""
    agent_type: str
    total_models: int
    production_models: int
    best_model_id: Optional[UUID]
    best_accuracy: Optional[float]
    avg_accuracy: Optional[float]
    avg_latency_ms: Optional[float]
    total_predictions: int
    performance_trend: str


class DriftDetectionResponse(BaseModel):
    """Model drift detection results."""
    model_id: UUID
    drift_detected: bool
    drift_score: float
    drift_type: Optional[str]
    affected_features: List[str]
    recommendation: str
    last_checked: datetime


# ============================================================
# Metrics Recording Endpoints
# ============================================================

@router.post("/batch", status_code=201)
async def record_metrics_batch(
    batch: MetricsBatchCreate,
    db: AsyncSession = Depends(get_db)
):
    """Record a batch of metrics for a training run."""
    try:
        count = await metrics_service.record_batch(
            db=db,
            run_id=batch.run_id,
            metrics=[m.dict() for m in batch.metrics]
        )
        return {"success": True, "recorded": count}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to record metrics: {e}")
        raise HTTPException(status_code=500, detail="Failed to record metrics")


@router.post("/runs/{run_id}/metric", status_code=201)
async def record_single_metric(
    run_id: UUID,
    metric: MetricRecord,
    db: AsyncSession = Depends(get_db)
):
    """Record a single metric for a training run."""
    try:
        result = await metrics_service.record_metric(
            db=db,
            run_id=run_id,
            name=metric.name,
            value=metric.value,
            step=metric.step,
            epoch=metric.epoch,
            tags=metric.tags
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ============================================================
# Metrics Query Endpoints
# ============================================================

@router.get("/runs/{run_id}", response_model=List[MetricResponse])
async def get_run_metrics(
    run_id: UUID,
    metric_names: Optional[List[str]] = Query(None, description="Filter by metric names"),
    step_min: Optional[int] = Query(None, ge=0),
    step_max: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Get all metrics for a training run."""
    metrics = await metrics_service.get_run_metrics(
        db=db,
        run_id=run_id,
        metric_names=metric_names,
        step_min=step_min,
        step_max=step_max
    )
    return metrics


@router.get("/runs/{run_id}/series/{metric_name}", response_model=MetricSeriesResponse)
async def get_metric_series(
    run_id: UUID,
    metric_name: str,
    db: AsyncSession = Depends(get_db)
):
    """Get time series data for a specific metric."""
    series = await metrics_service.get_metric_series(db, run_id, metric_name)
    if not series:
        raise HTTPException(status_code=404, detail="Metric not found")
    return series


@router.get("/runs/{run_id}/summary")
async def get_run_summary(
    run_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get summary of all metrics for a run."""
    summary = await metrics_service.get_run_summary(db, run_id)
    if not summary:
        raise HTTPException(status_code=404, detail="Run not found")
    return summary


@router.get("/compare")
async def compare_runs(
    run_ids: List[UUID] = Query(..., min_items=2, max_items=10, description="Run IDs to compare"),
    metric_names: Optional[List[str]] = Query(None, description="Metrics to compare"),
    db: AsyncSession = Depends(get_db)
):
    """Compare metrics across multiple runs."""
    comparison = await metrics_service.compare_runs(
        db=db,
        run_ids=run_ids,
        metric_names=metric_names
    )
    return comparison


# ============================================================
# Model Performance Endpoints
# ============================================================

@router.get("/models/{model_id}/performance", response_model=ModelPerformanceResponse)
async def get_model_performance(
    model_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get comprehensive performance metrics for a model."""
    performance = await metrics_service.get_model_performance(db, model_id)
    if not performance:
        raise HTTPException(status_code=404, detail="Model not found")
    return performance


@router.get("/models/{model_id}/history")
async def get_model_metric_history(
    model_id: UUID,
    metric_name: str = Query(..., description="Metric to track"),
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db)
):
    """Get historical metric data for a model in production."""
    history = await metrics_service.get_model_metric_history(
        db=db,
        model_id=model_id,
        metric_name=metric_name,
        days=days
    )
    return history


@router.get("/models/{model_id}/drift", response_model=DriftDetectionResponse)
async def check_model_drift(
    model_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Check for model drift."""
    drift = await metrics_service.check_drift(db, model_id)
    if not drift:
        raise HTTPException(status_code=404, detail="Model not found")
    return drift


# ============================================================
# Agent Performance Endpoints
# ============================================================

@router.get("/agents/performance", response_model=List[AgentPerformanceResponse])
async def get_all_agents_performance(
    db: AsyncSession = Depends(get_db)
):
    """Get performance metrics for all agent types."""
    return await metrics_service.get_all_agents_performance(db)


@router.get("/agents/{agent_type}/performance", response_model=AgentPerformanceResponse)
async def get_agent_performance(
    agent_type: str,
    db: AsyncSession = Depends(get_db)
):
    """Get performance metrics for a specific agent type."""
    performance = await metrics_service.get_agent_performance(db, agent_type)
    if not performance:
        raise HTTPException(status_code=404, detail="Agent type not found")
    return performance


@router.get("/agents/{agent_type}/models")
async def get_agent_models_comparison(
    agent_type: str,
    metric_name: str = Query("accuracy", description="Metric to compare"),
    top_n: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db)
):
    """Get top models for an agent type ranked by metric."""
    models = await metrics_service.get_agent_models_ranked(
        db=db,
        agent_type=agent_type,
        metric_name=metric_name,
        top_n=top_n
    )
    return models


@router.get("/agents/{agent_type}/trend")
async def get_agent_performance_trend(
    agent_type: str,
    metric_name: str = Query("accuracy", description="Metric to track"),
    days: int = Query(90, ge=7, le=365),
    db: AsyncSession = Depends(get_db)
):
    """Get performance trend for an agent type."""
    trend = await metrics_service.get_agent_trend(
        db=db,
        agent_type=agent_type,
        metric_name=metric_name,
        days=days
    )
    return trend


# ============================================================
# Benchmark Endpoints
# ============================================================

@router.get("/benchmarks")
async def list_benchmarks(
    agent_type: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """List available benchmarks."""
    benchmarks = await metrics_service.list_benchmarks(db, agent_type)
    return benchmarks


@router.get("/benchmarks/{benchmark_name}/results")
async def get_benchmark_results(
    benchmark_name: str,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """Get results for a specific benchmark."""
    results = await metrics_service.get_benchmark_results(
        db=db,
        benchmark_name=benchmark_name,
        limit=limit
    )
    return results


@router.post("/benchmarks/{benchmark_name}/run")
async def run_benchmark(
    benchmark_name: str,
    model_id: UUID = Query(..., description="Model to benchmark"),
    db: AsyncSession = Depends(get_db)
):
    """Run a benchmark on a model."""
    try:
        result = await metrics_service.run_benchmark(
            db=db,
            benchmark_name=benchmark_name,
            model_id=model_id
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ============================================================
# Analytics & Reporting
# ============================================================

@router.get("/analytics/overview")
async def get_metrics_overview(
    db: AsyncSession = Depends(get_db)
):
    """Get overall ML metrics overview."""
    return await metrics_service.get_overview(db)


@router.get("/analytics/training-efficiency")
async def get_training_efficiency(
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db)
):
    """Get training efficiency analytics."""
    return await metrics_service.get_training_efficiency(db, days)


@router.get("/analytics/resource-usage")
async def get_resource_usage(
    days: int = Query(7, ge=1, le=90),
    db: AsyncSession = Depends(get_db)
):
    """Get resource usage analytics."""
    return await metrics_service.get_resource_usage(db, days)


@router.get("/analytics/model-quality")
async def get_model_quality_report(
    agent_type: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Get model quality analytics."""
    return await metrics_service.get_model_quality_report(db, agent_type)


@router.get("/reports/weekly")
async def get_weekly_report(
    db: AsyncSession = Depends(get_db)
):
    """Get weekly ML performance report."""
    return await metrics_service.generate_weekly_report(db)


@router.get("/reports/monthly")
async def get_monthly_report(
    month: Optional[int] = Query(None, ge=1, le=12),
    year: Optional[int] = Query(None, ge=2020, le=2100),
    db: AsyncSession = Depends(get_db)
):
    """Get monthly ML performance report."""
    return await metrics_service.generate_monthly_report(db, month, year)


# ============================================================
# Alerting & Thresholds
# ============================================================

@router.get("/alerts")
async def get_active_alerts(
    severity: Optional[str] = Query(None, description="Filter by severity"),
    db: AsyncSession = Depends(get_db)
):
    """Get active ML performance alerts."""
    alerts = await metrics_service.get_active_alerts(db, severity)
    return alerts


@router.post("/alerts/{alert_id}/acknowledge")
async def acknowledge_alert(
    alert_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Acknowledge an alert."""
    result = await metrics_service.acknowledge_alert(db, alert_id)
    if not result:
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"success": True, "message": "Alert acknowledged"}


@router.get("/thresholds")
async def get_metric_thresholds(
    agent_type: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Get configured metric thresholds."""
    return await metrics_service.get_thresholds(db, agent_type)


@router.put("/thresholds/{threshold_id}")
async def update_metric_threshold(
    threshold_id: UUID,
    min_value: Optional[float] = Query(None),
    max_value: Optional[float] = Query(None),
    alert_enabled: Optional[bool] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Update a metric threshold."""
    result = await metrics_service.update_threshold(
        db=db,
        threshold_id=threshold_id,
        min_value=min_value,
        max_value=max_value,
        alert_enabled=alert_enabled
    )
    if not result:
        raise HTTPException(status_code=404, detail="Threshold not found")
    return result
