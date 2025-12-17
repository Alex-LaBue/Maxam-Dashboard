"""
IQ-167 V5.0 ULTRA - Model Registry Service
Metrics Router - Model performance metrics and monitoring.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func

from database import get_db
from models import Model, ModelVersion, ModelMetric, PredictionLog
from config import settings, METRIC_TYPES

router = APIRouter(prefix="/metrics", tags=["Model Metrics"])


# ================================================================
# Request/Response Schemas
# ================================================================

class MetricRecord(BaseModel):
    """Metric record request."""
    name: str
    value: float
    step: Optional[int] = None
    timestamp: Optional[datetime] = None
    tags: Dict[str, str] = Field(default_factory=dict)


class MetricsLogRequest(BaseModel):
    """Log multiple metrics."""
    version_id: UUID
    metrics: List[MetricRecord]


class MetricResponse(BaseModel):
    """Metric response."""
    id: UUID
    version_id: UUID
    name: str
    value: float
    step: Optional[int]
    timestamp: datetime
    tags: Dict[str, str]


class MetricSummaryResponse(BaseModel):
    """Metric summary response."""
    name: str
    count: int
    min_value: float
    max_value: float
    avg_value: float
    last_value: float
    last_updated: datetime


class PredictionLogRequest(BaseModel):
    """Log a prediction."""
    version_id: UUID
    input_data: Dict[str, Any]
    output_data: Dict[str, Any]
    latency_ms: float
    success: bool = True
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class PredictionLogResponse(BaseModel):
    """Prediction log response."""
    id: UUID
    version_id: UUID
    input_data: Dict[str, Any]
    output_data: Dict[str, Any]
    latency_ms: float
    success: bool
    error_message: Optional[str]
    timestamp: datetime


# ================================================================
# Metrics Logging
# ================================================================

@router.post("/log", status_code=201)
async def log_metrics(
    data: MetricsLogRequest,
    db: AsyncSession = Depends(get_db)
):
    """Log multiple metrics for a model version."""
    # Verify version exists
    version_result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == data.version_id)
    )
    version = version_result.scalar_one_or_none()
    
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    
    logged = []
    for m in data.metrics:
        metric = ModelMetric(
            id=uuid4(),
            version_id=data.version_id,
            name=m.name,
            value=m.value,
            step=m.step,
            timestamp=m.timestamp or datetime.utcnow(),
            tags=m.tags
        )
        db.add(metric)
        logged.append(m.name)
    
    await db.commit()
    
    return {"logged": len(logged), "metrics": logged}


@router.post("/log/single", response_model=MetricResponse, status_code=201)
async def log_single_metric(
    version_id: UUID = Query(...),
    name: str = Query(...),
    value: float = Query(...),
    step: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Log a single metric."""
    # Verify version exists
    version_result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == version_id)
    )
    if not version_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Version not found")
    
    metric = ModelMetric(
        id=uuid4(),
        version_id=version_id,
        name=name,
        value=value,
        step=step,
        timestamp=datetime.utcnow(),
        tags={}
    )
    
    db.add(metric)
    await db.commit()
    await db.refresh(metric)
    
    return MetricResponse(
        id=metric.id,
        version_id=metric.version_id,
        name=metric.name,
        value=metric.value,
        step=metric.step,
        timestamp=metric.timestamp,
        tags=metric.tags or {}
    )


# ================================================================
# Metrics Retrieval
# ================================================================

@router.get("/version/{version_id}", response_model=List[MetricResponse])
async def get_version_metrics(
    version_id: UUID = Path(...),
    metric_name: Optional[str] = Query(None),
    hours: int = Query(24, ge=1, le=168),
    limit: int = Query(1000, ge=1, le=10000),
    db: AsyncSession = Depends(get_db)
):
    """Get metrics for a model version."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    query = select(ModelMetric).where(
        and_(
            ModelMetric.version_id == version_id,
            ModelMetric.timestamp >= cutoff
        )
    )
    
    if metric_name:
        query = query.where(ModelMetric.name == metric_name)
    
    query = query.order_by(ModelMetric.timestamp.desc()).limit(limit)
    
    result = await db.execute(query)
    metrics = result.scalars().all()
    
    return [
        MetricResponse(
            id=m.id,
            version_id=m.version_id,
            name=m.name,
            value=m.value,
            step=m.step,
            timestamp=m.timestamp,
            tags=m.tags or {}
        )
        for m in metrics
    ]


@router.get("/version/{version_id}/summary")
async def get_version_metrics_summary(
    version_id: UUID = Path(...),
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
):
    """Get metrics summary for a model version."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    result = await db.execute(
        select(
            ModelMetric.name,
            func.count(ModelMetric.id),
            func.min(ModelMetric.value),
            func.max(ModelMetric.value),
            func.avg(ModelMetric.value),
            func.max(ModelMetric.timestamp)
        )
        .where(and_(
            ModelMetric.version_id == version_id,
            ModelMetric.timestamp >= cutoff
        ))
        .group_by(ModelMetric.name)
    )
    
    summaries = result.all()
    
    return {
        "version_id": str(version_id),
        "period_hours": hours,
        "metrics": [
            {
                "name": name,
                "count": count,
                "min": round(min_val, 6) if min_val else None,
                "max": round(max_val, 6) if max_val else None,
                "avg": round(avg_val, 6) if avg_val else None,
                "last_updated": last_ts.isoformat() if last_ts else None
            }
            for name, count, min_val, max_val, avg_val, last_ts in summaries
        ]
    }


@router.get("/version/{version_id}/latest")
async def get_latest_metrics(
    version_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get latest value for each metric of a version."""
    # Subquery to get latest timestamp per metric
    subq = (
        select(
            ModelMetric.name,
            func.max(ModelMetric.timestamp).label("max_ts")
        )
        .where(ModelMetric.version_id == version_id)
        .group_by(ModelMetric.name)
        .subquery()
    )
    
    result = await db.execute(
        select(ModelMetric)
        .join(
            subq,
            and_(
                ModelMetric.name == subq.c.name,
                ModelMetric.timestamp == subq.c.max_ts
            )
        )
        .where(ModelMetric.version_id == version_id)
    )
    
    metrics = result.scalars().all()
    
    return {
        "version_id": str(version_id),
        "metrics": {
            m.name: {
                "value": m.value,
                "timestamp": m.timestamp.isoformat(),
                "step": m.step
            }
            for m in metrics
        }
    }


# ================================================================
# Metric Types
# ================================================================

@router.get("/types")
async def list_metric_types():
    """List available metric types and their properties."""
    return {
        "metric_types": METRIC_TYPES,
        "categories": list(set(m["type"] for m in METRIC_TYPES.values()))
    }


# ================================================================
# Prediction Logging
# ================================================================

@router.post("/predictions/log", status_code=201)
async def log_prediction(
    data: PredictionLogRequest,
    db: AsyncSession = Depends(get_db)
):
    """Log a model prediction."""
    # Verify version exists
    version_result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == data.version_id)
    )
    if not version_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Version not found")
    
    # Apply sampling
    import random
    if random.random() > settings.PREDICTION_LOG_SAMPLE_RATE:
        return {"logged": False, "reason": "sampled_out"}
    
    log = PredictionLog(
        id=uuid4(),
        version_id=data.version_id,
        input_data=data.input_data,
        output_data=data.output_data,
        latency_ms=data.latency_ms,
        success=data.success,
        error_message=data.error_message,
        metadata=data.metadata,
        timestamp=datetime.utcnow()
    )
    
    db.add(log)
    await db.commit()
    
    return {"logged": True, "id": str(log.id)}


@router.get("/predictions/{version_id}", response_model=List[PredictionLogResponse])
async def get_predictions(
    version_id: UUID = Path(...),
    success: Optional[bool] = Query(None),
    hours: int = Query(24, ge=1, le=168),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db)
):
    """Get prediction logs for a version."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    query = select(PredictionLog).where(
        and_(
            PredictionLog.version_id == version_id,
            PredictionLog.timestamp >= cutoff
        )
    )
    
    if success is not None:
        query = query.where(PredictionLog.success == success)
    
    query = query.order_by(PredictionLog.timestamp.desc()).limit(limit)
    
    result = await db.execute(query)
    logs = result.scalars().all()
    
    return [
        PredictionLogResponse(
            id=l.id,
            version_id=l.version_id,
            input_data=l.input_data or {},
            output_data=l.output_data or {},
            latency_ms=l.latency_ms,
            success=l.success,
            error_message=l.error_message,
            timestamp=l.timestamp
        )
        for l in logs
    ]


@router.get("/predictions/{version_id}/stats")
async def get_prediction_stats(
    version_id: UUID = Path(...),
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
):
    """Get prediction statistics for a version."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    result = await db.execute(
        select(
            func.count(PredictionLog.id),
            func.sum(func.cast(PredictionLog.success, sqlalchemy.Integer)),
            func.avg(PredictionLog.latency_ms),
            func.min(PredictionLog.latency_ms),
            func.max(PredictionLog.latency_ms)
        )
        .where(and_(
            PredictionLog.version_id == version_id,
            PredictionLog.timestamp >= cutoff
        ))
    )
    
    stats = result.one()
    total, success_count, avg_latency, min_latency, max_latency = stats
    
    success_rate = (success_count / total * 100) if total and success_count else 0
    
    return {
        "version_id": str(version_id),
        "period_hours": hours,
        "total_predictions": total or 0,
        "successful_predictions": success_count or 0,
        "failed_predictions": (total or 0) - (success_count or 0),
        "success_rate_percent": round(success_rate, 2),
        "latency_ms": {
            "avg": round(avg_latency, 2) if avg_latency else 0,
            "min": round(min_latency, 2) if min_latency else 0,
            "max": round(max_latency, 2) if max_latency else 0
        }
    }


# ================================================================
# Comparison
# ================================================================

@router.get("/compare")
async def compare_version_metrics(
    version_ids: List[UUID] = Query(..., min_length=2, max_length=5),
    metric_names: List[str] = Query(..., min_length=1),
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
):
    """Compare metrics across multiple versions."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    comparison = {}
    
    for version_id in version_ids:
        result = await db.execute(
            select(
                ModelMetric.name,
                func.avg(ModelMetric.value),
                func.count(ModelMetric.id)
            )
            .where(and_(
                ModelMetric.version_id == version_id,
                ModelMetric.name.in_(metric_names),
                ModelMetric.timestamp >= cutoff
            ))
            .group_by(ModelMetric.name)
        )
        
        version_metrics = result.all()
        
        comparison[str(version_id)] = {
            name: {"avg": round(avg, 6), "count": count}
            for name, avg, count in version_metrics
        }
    
    return {
        "versions": [str(v) for v in version_ids],
        "metrics": metric_names,
        "period_hours": hours,
        "comparison": comparison
    }


# ================================================================
# Export
# ================================================================

@router.get("/export/{version_id}")
async def export_metrics(
    version_id: UUID = Path(...),
    metric_names: Optional[List[str]] = Query(None),
    hours: int = Query(24, ge=1, le=168),
    format: str = Query("json", description="json or csv"),
    db: AsyncSession = Depends(get_db)
):
    """Export metrics data."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    query = select(ModelMetric).where(
        and_(
            ModelMetric.version_id == version_id,
            ModelMetric.timestamp >= cutoff
        )
    )
    
    if metric_names:
        query = query.where(ModelMetric.name.in_(metric_names))
    
    query = query.order_by(ModelMetric.timestamp)
    
    result = await db.execute(query)
    metrics = result.scalars().all()
    
    if format == "csv":
        import io
        import csv
        
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["timestamp", "name", "value", "step"])
        
        for m in metrics:
            writer.writerow([m.timestamp.isoformat(), m.name, m.value, m.step])
        
        from fastapi.responses import Response
        return Response(
            content=output.getvalue(),
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=metrics_{version_id}.csv"
            }
        )
    
    return {
        "version_id": str(version_id),
        "count": len(metrics),
        "data": [
            {
                "timestamp": m.timestamp.isoformat(),
                "name": m.name,
                "value": m.value,
                "step": m.step
            }
            for m in metrics
        ]
    }


# Need to add missing import
import sqlalchemy
