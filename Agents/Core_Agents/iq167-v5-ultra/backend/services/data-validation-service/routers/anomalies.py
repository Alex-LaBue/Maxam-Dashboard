"""
IQ-167 V5.0 ULTRA - Data Validation Service Anomaly Detection Router

Real-time and batch anomaly detection for market data streams.
"""

import uuid
import math
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings, ANOMALY_DETECTION_METHODS
from models import Anomaly, ValidationSchema, AnomalyDetector

router = APIRouter(prefix="/anomalies", tags=["Anomaly Detection"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class AnomalyDetectionRequest(BaseModel):
    """Request for anomaly detection."""
    schema_id: Optional[str] = None
    field: str = Field(..., description="Field to check for anomalies")
    values: List[float] = Field(..., min_items=10, max_items=100000)
    reference_values: Optional[List[float]] = Field(default=None, description="Historical reference values")
    method: str = Field(default="zscore", description="Detection method")
    threshold: Optional[float] = Field(default=None, description="Custom threshold")
    return_all: bool = Field(default=False, description="Return all values with scores")


class DetectorCreate(BaseModel):
    """Create an anomaly detector."""
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    schema_id: str
    field: str
    method: str = Field(default="zscore")
    parameters: Dict[str, Any] = Field(default_factory=dict)
    threshold: Optional[float] = None
    enabled: bool = Field(default=True)
    alert_on_anomaly: bool = Field(default=True)
    tags: List[str] = Field(default_factory=list)


class DetectorUpdate(BaseModel):
    """Update an anomaly detector."""
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    threshold: Optional[float] = None
    enabled: Optional[bool] = None
    alert_on_anomaly: Optional[bool] = None
    tags: Optional[List[str]] = None


class DetectorResponse(BaseModel):
    """Anomaly detector response."""
    id: str
    name: str
    description: Optional[str]
    schema_id: str
    field: str
    method: str
    parameters: Dict[str, Any]
    threshold: float
    enabled: bool
    alert_on_anomaly: bool
    anomalies_detected: int
    last_run_at: Optional[datetime]
    tags: List[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AnomalyResponse(BaseModel):
    """Response for detected anomaly."""
    id: str
    detector_id: Optional[str]
    schema_id: Optional[str]
    field: str
    value: float
    expected_value: Optional[float]
    score: float
    method: str
    threshold: float
    is_anomaly: bool
    severity: str
    context: Dict[str, Any]
    detected_at: datetime

    class Config:
        from_attributes = True


class AnomalyDetectionResult(BaseModel):
    """Result of anomaly detection."""
    total_values: int
    anomaly_count: int
    anomaly_rate: float
    method: str
    threshold: float
    statistics: Dict[str, float]
    anomalies: List[Dict[str, Any]]


# =============================================================================
# Helper Functions
# =============================================================================

def detect_zscore(values: List[float], threshold: float = 3.0) -> List[Dict[str, Any]]:
    """Z-score based anomaly detection."""
    n = len(values)
    mean = sum(values) / n
    variance = sum((x - mean) ** 2 for x in values) / n
    std = math.sqrt(variance) if variance > 0 else 1
    
    anomalies = []
    for i, v in enumerate(values):
        z = abs(v - mean) / std if std > 0 else 0
        is_anomaly = z > threshold
        anomalies.append({
            "index": i,
            "value": v,
            "score": round(z, 4),
            "expected_value": round(mean, 4),
            "is_anomaly": is_anomaly,
            "severity": "critical" if z > threshold * 1.5 else "warning" if is_anomaly else "normal"
        })
    
    return anomalies


def detect_iqr(values: List[float], multiplier: float = 1.5) -> List[Dict[str, Any]]:
    """IQR based anomaly detection."""
    sorted_values = sorted(values)
    n = len(sorted_values)
    
    q1 = sorted_values[int(n * 0.25)]
    q3 = sorted_values[int(n * 0.75)]
    iqr = q3 - q1
    
    lower = q1 - multiplier * iqr
    upper = q3 + multiplier * iqr
    median = sorted_values[n // 2]
    
    anomalies = []
    for i, v in enumerate(values):
        is_lower = v < lower
        is_upper = v > upper
        is_anomaly = is_lower or is_upper
        
        # Calculate a score based on distance from bounds
        if is_lower:
            score = (lower - v) / iqr if iqr > 0 else 0
        elif is_upper:
            score = (v - upper) / iqr if iqr > 0 else 0
        else:
            score = 0
        
        anomalies.append({
            "index": i,
            "value": v,
            "score": round(abs(score), 4),
            "expected_value": round(median, 4),
            "is_anomaly": is_anomaly,
            "severity": "critical" if score > multiplier * 2 else "warning" if is_anomaly else "normal",
            "bounds": {"lower": round(lower, 4), "upper": round(upper, 4)}
        })
    
    return anomalies


def detect_mad(values: List[float], threshold: float = 3.5) -> List[Dict[str, Any]]:
    """Median Absolute Deviation anomaly detection."""
    sorted_values = sorted(values)
    n = len(sorted_values)
    median = sorted_values[n // 2]
    
    abs_deviations = [abs(v - median) for v in values]
    mad = sorted(abs_deviations)[n // 2]
    
    # Modified z-score
    k = 1.4826  # Consistency constant for normal distribution
    
    anomalies = []
    for i, v in enumerate(values):
        deviation = abs(v - median)
        modified_z = (deviation / (k * mad)) if mad > 0 else 0
        is_anomaly = modified_z > threshold
        
        anomalies.append({
            "index": i,
            "value": v,
            "score": round(modified_z, 4),
            "expected_value": round(median, 4),
            "is_anomaly": is_anomaly,
            "severity": "critical" if modified_z > threshold * 1.5 else "warning" if is_anomaly else "normal"
        })
    
    return anomalies


def detect_moving_average(values: List[float], window: int = 20, threshold: float = 2.0) -> List[Dict[str, Any]]:
    """Moving average deviation anomaly detection."""
    anomalies = []
    n = len(values)
    
    for i in range(n):
        # Calculate moving average and std for window
        start = max(0, i - window)
        window_values = values[start:i] if i > 0 else values[:window]
        
        if len(window_values) < 3:
            anomalies.append({
                "index": i,
                "value": values[i],
                "score": 0,
                "expected_value": values[i],
                "is_anomaly": False,
                "severity": "normal"
            })
            continue
        
        ma = sum(window_values) / len(window_values)
        variance = sum((x - ma) ** 2 for x in window_values) / len(window_values)
        std = math.sqrt(variance) if variance > 0 else 1
        
        deviation = abs(values[i] - ma)
        score = deviation / std if std > 0 else 0
        is_anomaly = score > threshold
        
        anomalies.append({
            "index": i,
            "value": values[i],
            "score": round(score, 4),
            "expected_value": round(ma, 4),
            "is_anomaly": is_anomaly,
            "severity": "critical" if score > threshold * 1.5 else "warning" if is_anomaly else "normal"
        })
    
    return anomalies


def detect_ewma(values: List[float], span: int = 20, threshold: float = 2.5) -> List[Dict[str, Any]]:
    """Exponentially weighted moving average anomaly detection."""
    alpha = 2 / (span + 1)
    anomalies = []
    
    ewma = values[0]
    ewmvar = 0
    
    for i, v in enumerate(values):
        if i > 0:
            diff = v - ewma
            ewma = alpha * v + (1 - alpha) * ewma
            ewmvar = (1 - alpha) * (ewmvar + alpha * diff ** 2)
        
        ewmstd = math.sqrt(ewmvar) if ewmvar > 0 else 1
        score = abs(v - ewma) / ewmstd if ewmstd > 0 else 0
        is_anomaly = score > threshold
        
        anomalies.append({
            "index": i,
            "value": v,
            "score": round(score, 4),
            "expected_value": round(ewma, 4),
            "is_anomaly": is_anomaly,
            "severity": "critical" if score > threshold * 1.5 else "warning" if is_anomaly else "normal"
        })
    
    return anomalies


DETECTION_FUNCTIONS = {
    "zscore": detect_zscore,
    "iqr": detect_iqr,
    "mad": detect_mad,
    "moving_average": detect_moving_average,
    "ewma": detect_ewma
}


# =============================================================================
# Endpoints
# =============================================================================

@router.post("/detect", response_model=AnomalyDetectionResult)
async def detect_anomalies(
    request: AnomalyDetectionRequest,
    db: AsyncSession = Depends(get_db)
):
    """Detect anomalies in provided values."""
    # Validate method
    if request.method not in ANOMALY_DETECTION_METHODS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid method. Valid methods: {list(ANOMALY_DETECTION_METHODS.keys())}"
        )
    
    method_config = ANOMALY_DETECTION_METHODS[request.method]
    
    # Get threshold
    threshold = request.threshold
    if threshold is None:
        default_params = method_config.get("parameters", {})
        threshold = default_params.get("threshold", default_params.get("multiplier", 3.0))
    
    # Run detection
    detection_func = DETECTION_FUNCTIONS.get(request.method, detect_zscore)
    
    if request.method == "iqr":
        results = detection_func(request.values, multiplier=threshold)
    elif request.method in ["moving_average", "ewma"]:
        results = detection_func(request.values, threshold=threshold)
    else:
        results = detection_func(request.values, threshold=threshold)
    
    # Filter anomalies
    anomalies = [r for r in results if r["is_anomaly"]]
    
    # Calculate statistics
    values = request.values
    n = len(values)
    stats = {
        "count": n,
        "mean": round(sum(values) / n, 4),
        "min": min(values),
        "max": max(values),
        "std": round(math.sqrt(sum((x - sum(values)/n)**2 for x in values) / n), 4)
    }
    
    # Store anomalies if schema provided
    if request.schema_id and anomalies:
        for a in anomalies[:100]:  # Limit stored anomalies
            db_anomaly = Anomaly(
                id=str(uuid.uuid4()),
                schema_id=request.schema_id,
                field=request.field,
                value=a["value"],
                expected_value=a.get("expected_value"),
                score=a["score"],
                method=request.method,
                threshold=threshold,
                is_anomaly=True,
                severity=a["severity"],
                context={"index": a["index"]}
            )
            db.add(db_anomaly)
        await db.commit()
    
    return AnomalyDetectionResult(
        total_values=n,
        anomaly_count=len(anomalies),
        anomaly_rate=round(len(anomalies) / n * 100, 2) if n > 0 else 0,
        method=request.method,
        threshold=threshold,
        statistics=stats,
        anomalies=anomalies if request.return_all else anomalies[:100]
    )


@router.get("/methods")
async def list_detection_methods():
    """List available anomaly detection methods."""
    return ANOMALY_DETECTION_METHODS


@router.post("/detectors", response_model=DetectorResponse, status_code=201)
async def create_detector(
    detector: DetectorCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create an anomaly detector."""
    # Validate method
    if detector.method not in ANOMALY_DETECTION_METHODS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid method. Valid methods: {list(ANOMALY_DETECTION_METHODS.keys())}"
        )
    
    # Verify schema exists
    result = await db.execute(
        select(ValidationSchema).where(ValidationSchema.id == detector.schema_id)
    )
    schema = result.scalar_one_or_none()
    if not schema:
        raise HTTPException(status_code=404, detail="Schema not found")
    
    # Get default threshold
    method_config = ANOMALY_DETECTION_METHODS[detector.method]
    threshold = detector.threshold
    if threshold is None:
        default_params = method_config.get("parameters", {})
        threshold = default_params.get("threshold", default_params.get("multiplier", 3.0))
    
    db_detector = AnomalyDetector(
        id=str(uuid.uuid4()),
        name=detector.name,
        description=detector.description,
        schema_id=detector.schema_id,
        field=detector.field,
        method=detector.method,
        parameters=detector.parameters,
        threshold=threshold,
        enabled=detector.enabled,
        alert_on_anomaly=detector.alert_on_anomaly,
        anomalies_detected=0,
        tags=detector.tags
    )
    
    db.add(db_detector)
    await db.commit()
    await db.refresh(db_detector)
    
    return DetectorResponse.model_validate(db_detector)


@router.get("/detectors", response_model=List[DetectorResponse])
async def list_detectors(
    schema_id: Optional[str] = None,
    method: Optional[str] = None,
    enabled: Optional[bool] = None,
    search: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List anomaly detectors."""
    query = select(AnomalyDetector)
    
    filters = []
    
    if schema_id:
        filters.append(AnomalyDetector.schema_id == schema_id)
    
    if method:
        filters.append(AnomalyDetector.method == method)
    
    if enabled is not None:
        filters.append(AnomalyDetector.enabled == enabled)
    
    if search:
        filters.append(
            or_(
                AnomalyDetector.name.ilike(f"%{search}%"),
                AnomalyDetector.description.ilike(f"%{search}%"),
                AnomalyDetector.field.ilike(f"%{search}%")
            )
        )
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(AnomalyDetector.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    detectors = result.scalars().all()
    
    return [DetectorResponse.model_validate(d) for d in detectors]


@router.get("/detectors/{detector_id}", response_model=DetectorResponse)
async def get_detector(
    detector_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a specific anomaly detector."""
    result = await db.execute(
        select(AnomalyDetector).where(AnomalyDetector.id == detector_id)
    )
    detector = result.scalar_one_or_none()
    
    if not detector:
        raise HTTPException(status_code=404, detail="Detector not found")
    
    return DetectorResponse.model_validate(detector)


@router.put("/detectors/{detector_id}", response_model=DetectorResponse)
async def update_detector(
    detector_id: str,
    update: DetectorUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update an anomaly detector."""
    result = await db.execute(
        select(AnomalyDetector).where(AnomalyDetector.id == detector_id)
    )
    detector = result.scalar_one_or_none()
    
    if not detector:
        raise HTTPException(status_code=404, detail="Detector not found")
    
    update_data = update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(detector, field, value)
    
    detector.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(detector)
    
    return DetectorResponse.model_validate(detector)


@router.delete("/detectors/{detector_id}", status_code=204)
async def delete_detector(
    detector_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete an anomaly detector."""
    result = await db.execute(
        select(AnomalyDetector).where(AnomalyDetector.id == detector_id)
    )
    detector = result.scalar_one_or_none()
    
    if not detector:
        raise HTTPException(status_code=404, detail="Detector not found")
    
    await db.delete(detector)
    await db.commit()


@router.post("/detectors/{detector_id}/enable", response_model=DetectorResponse)
async def enable_detector(
    detector_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Enable an anomaly detector."""
    result = await db.execute(
        select(AnomalyDetector).where(AnomalyDetector.id == detector_id)
    )
    detector = result.scalar_one_or_none()
    
    if not detector:
        raise HTTPException(status_code=404, detail="Detector not found")
    
    detector.enabled = True
    detector.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(detector)
    
    return DetectorResponse.model_validate(detector)


@router.post("/detectors/{detector_id}/disable", response_model=DetectorResponse)
async def disable_detector(
    detector_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Disable an anomaly detector."""
    result = await db.execute(
        select(AnomalyDetector).where(AnomalyDetector.id == detector_id)
    )
    detector = result.scalar_one_or_none()
    
    if not detector:
        raise HTTPException(status_code=404, detail="Detector not found")
    
    detector.enabled = False
    detector.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(detector)
    
    return DetectorResponse.model_validate(detector)


@router.get("", response_model=List[AnomalyResponse])
async def list_anomalies(
    schema_id: Optional[str] = None,
    detector_id: Optional[str] = None,
    field: Optional[str] = None,
    severity: Optional[str] = None,
    method: Optional[str] = None,
    hours: int = Query(24, ge=1, le=720),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db)
):
    """List detected anomalies."""
    query = select(Anomaly)
    
    filters = []
    
    if schema_id:
        filters.append(Anomaly.schema_id == schema_id)
    
    if detector_id:
        filters.append(Anomaly.detector_id == detector_id)
    
    if field:
        filters.append(Anomaly.field == field)
    
    if severity:
        filters.append(Anomaly.severity == severity)
    
    if method:
        filters.append(Anomaly.method == method)
    
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    filters.append(Anomaly.detected_at >= cutoff)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(Anomaly.detected_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    anomalies = result.scalars().all()
    
    return [AnomalyResponse.model_validate(a) for a in anomalies]


@router.get("/stats")
async def get_anomaly_stats(
    schema_id: Optional[str] = None,
    hours: int = Query(24, ge=1, le=720),
    db: AsyncSession = Depends(get_db)
):
    """Get anomaly detection statistics."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    # Base filter
    filters = [Anomaly.detected_at >= cutoff]
    if schema_id:
        filters.append(Anomaly.schema_id == schema_id)
    
    # Count by severity
    severity_query = select(
        Anomaly.severity,
        func.count(Anomaly.id)
    ).where(and_(*filters)).group_by(Anomaly.severity)
    
    result = await db.execute(severity_query)
    by_severity = {row[0]: row[1] for row in result.all()}
    
    # Count by method
    method_query = select(
        Anomaly.method,
        func.count(Anomaly.id)
    ).where(and_(*filters)).group_by(Anomaly.method)
    
    result = await db.execute(method_query)
    by_method = {row[0]: row[1] for row in result.all()}
    
    # Count by field
    field_query = select(
        Anomaly.field,
        func.count(Anomaly.id)
    ).where(and_(*filters)).group_by(Anomaly.field).limit(20)
    
    result = await db.execute(field_query)
    by_field = {row[0]: row[1] for row in result.all()}
    
    # Total count
    total_query = select(func.count(Anomaly.id)).where(and_(*filters))
    result = await db.execute(total_query)
    total = result.scalar()
    
    return {
        "time_range_hours": hours,
        "total_anomalies": total,
        "by_severity": by_severity,
        "by_method": by_method,
        "by_field": by_field
    }
