"""
IQ-167 V5.0 ULTRA - Data Validation Service Quality Router

Data quality metrics, scoring, and monitoring endpoints.
"""

import uuid
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings, QUALITY_DIMENSIONS
from models import QualityScore, ValidationSchema, QualityRule, QualitySLA

router = APIRouter(prefix="/quality", tags=["Data Quality"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class QualityScoreRequest(BaseModel):
    """Request to calculate quality score."""
    schema_id: str
    data: List[Dict[str, Any]] = Field(..., min_items=1, max_items=10000)
    custom_weights: Optional[Dict[str, float]] = None


class DimensionScore(BaseModel):
    """Score for a quality dimension."""
    dimension: str
    score: float
    weight: float
    weighted_score: float
    metrics: Dict[str, float]
    issues: List[str]


class QualityScoreResponse(BaseModel):
    """Quality score response."""
    id: str
    schema_id: str
    schema_name: str
    overall_score: float
    grade: str
    record_count: int
    dimensions: List[DimensionScore]
    issues_count: int
    recommendations: List[str]
    computed_at: datetime

    class Config:
        from_attributes = True


class QualityRuleCreate(BaseModel):
    """Create a quality rule."""
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    schema_id: str
    dimension: str
    rule_type: str
    field: Optional[str] = None
    condition: str
    threshold: float = Field(ge=0, le=1)
    severity: str = Field(default="warning", pattern="^(info|warning|error|critical)$")
    enabled: bool = Field(default=True)
    tags: List[str] = Field(default_factory=list)


class QualityRuleResponse(BaseModel):
    """Quality rule response."""
    id: str
    name: str
    description: Optional[str]
    schema_id: str
    dimension: str
    rule_type: str
    field: Optional[str]
    condition: str
    threshold: float
    severity: str
    enabled: bool
    violations_count: int
    last_checked_at: Optional[datetime]
    tags: List[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class SLACreate(BaseModel):
    """Create a quality SLA."""
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    schema_id: str
    dimension: str
    target_score: float = Field(ge=0, le=100)
    warning_threshold: float = Field(ge=0, le=100)
    critical_threshold: float = Field(ge=0, le=100)
    evaluation_window_hours: int = Field(default=24, ge=1, le=720)
    enabled: bool = Field(default=True)
    alert_on_breach: bool = Field(default=True)


class SLAResponse(BaseModel):
    """Quality SLA response."""
    id: str
    name: str
    description: Optional[str]
    schema_id: str
    dimension: str
    target_score: float
    warning_threshold: float
    critical_threshold: float
    current_score: Optional[float]
    status: str
    evaluation_window_hours: int
    enabled: bool
    alert_on_breach: bool
    last_evaluated_at: Optional[datetime]
    breaches_count: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# =============================================================================
# Helper Functions
# =============================================================================

def calculate_completeness(data: List[Dict], schema_fields: Dict) -> Dict[str, Any]:
    """Calculate completeness dimension metrics."""
    total_records = len(data)
    if total_records == 0:
        return {"score": 0, "metrics": {}, "issues": ["No data provided"]}
    
    required_fields = [f for f, cfg in schema_fields.items() if cfg.get("required", False)]
    
    null_counts = {}
    for field in schema_fields.keys():
        null_counts[field] = sum(1 for r in data if r.get(field) is None or r.get(field) == "")
    
    # Record completeness (% of records with all required fields)
    complete_records = sum(
        1 for r in data
        if all(r.get(f) is not None and r.get(f) != "" for f in required_fields)
    )
    record_completeness = complete_records / total_records
    
    # Field coverage (avg % of non-null values across fields)
    field_coverages = [1 - (null_counts[f] / total_records) for f in schema_fields.keys()]
    avg_field_coverage = sum(field_coverages) / len(field_coverages) if field_coverages else 0
    
    # Required field coverage
    required_coverage = 1.0
    if required_fields:
        required_coverages = [1 - (null_counts[f] / total_records) for f in required_fields]
        required_coverage = sum(required_coverages) / len(required_coverages)
    
    score = (record_completeness * 0.4 + avg_field_coverage * 0.3 + required_coverage * 0.3) * 100
    
    issues = []
    for field, null_count in null_counts.items():
        null_ratio = null_count / total_records
        if null_ratio > 0.1:
            issues.append(f"Field '{field}' has {null_ratio*100:.1f}% null values")
    
    return {
        "score": round(score, 2),
        "metrics": {
            "record_completeness": round(record_completeness * 100, 2),
            "field_coverage": round(avg_field_coverage * 100, 2),
            "required_field_coverage": round(required_coverage * 100, 2)
        },
        "issues": issues
    }


def calculate_accuracy(data: List[Dict], schema_fields: Dict) -> Dict[str, Any]:
    """Calculate accuracy dimension metrics."""
    total_records = len(data)
    if total_records == 0:
        return {"score": 0, "metrics": {}, "issues": ["No data provided"]}
    
    format_violations = 0
    range_violations = 0
    type_violations = 0
    issues = []
    
    for field, config in schema_fields.items():
        field_type = config.get("type", "string")
        min_val = config.get("min")
        max_val = config.get("max")
        allowed = config.get("allowed")
        pattern = config.get("pattern")
        
        for record in data:
            value = record.get(field)
            if value is None:
                continue
            
            # Type check
            if field_type in ["float", "integer"]:
                try:
                    float(value)
                except (ValueError, TypeError):
                    type_violations += 1
            
            # Range check
            if min_val is not None or max_val is not None:
                try:
                    num_val = float(value)
                    if min_val is not None and num_val < min_val:
                        range_violations += 1
                    if max_val is not None and num_val > max_val:
                        range_violations += 1
                except (ValueError, TypeError):
                    pass
            
            # Allowed values check
            if allowed and value not in allowed:
                format_violations += 1
    
    total_checks = total_records * len(schema_fields)
    total_violations = format_violations + range_violations + type_violations
    
    format_compliance = 1 - (format_violations / total_checks) if total_checks > 0 else 1
    range_compliance = 1 - (range_violations / total_checks) if total_checks > 0 else 1
    type_compliance = 1 - (type_violations / total_checks) if total_checks > 0 else 1
    
    score = (format_compliance * 0.3 + range_compliance * 0.4 + type_compliance * 0.3) * 100
    
    if format_violations > 0:
        issues.append(f"{format_violations} format violations detected")
    if range_violations > 0:
        issues.append(f"{range_violations} range violations detected")
    if type_violations > 0:
        issues.append(f"{type_violations} type violations detected")
    
    return {
        "score": round(score, 2),
        "metrics": {
            "format_compliance": round(format_compliance * 100, 2),
            "range_compliance": round(range_compliance * 100, 2),
            "type_compliance": round(type_compliance * 100, 2)
        },
        "issues": issues
    }


def calculate_consistency(data: List[Dict], schema_fields: Dict) -> Dict[str, Any]:
    """Calculate consistency dimension metrics."""
    total_records = len(data)
    if total_records == 0:
        return {"score": 0, "metrics": {}, "issues": ["No data provided"]}
    
    issues = []
    
    # Check for consistent data types within fields
    type_consistency = {}
    for field in schema_fields.keys():
        types = set()
        for record in data:
            value = record.get(field)
            if value is not None:
                types.add(type(value).__name__)
        type_consistency[field] = 1 if len(types) <= 1 else 0.5
    
    avg_type_consistency = sum(type_consistency.values()) / len(type_consistency) if type_consistency else 1
    
    # Check temporal consistency (if timestamp field exists)
    temporal_consistency = 1.0
    timestamp_fields = [f for f in schema_fields.keys() if "timestamp" in f.lower() or "time" in f.lower() or "date" in f.lower()]
    
    if timestamp_fields and total_records > 1:
        # Check for monotonicity or reasonable ordering
        for ts_field in timestamp_fields:
            timestamps = [r.get(ts_field) for r in data if r.get(ts_field) is not None]
            if len(timestamps) > 1:
                # Simple check: timestamps should generally increase
                increasing = sum(1 for i in range(len(timestamps)-1) if timestamps[i] <= timestamps[i+1])
                temporal_consistency = min(temporal_consistency, increasing / (len(timestamps) - 1))
    
    score = (avg_type_consistency * 0.5 + temporal_consistency * 0.5) * 100
    
    inconsistent_fields = [f for f, v in type_consistency.items() if v < 1]
    if inconsistent_fields:
        issues.append(f"Fields with type inconsistency: {', '.join(inconsistent_fields[:5])}")
    
    if temporal_consistency < 0.9:
        issues.append("Temporal ordering inconsistency detected")
    
    return {
        "score": round(score, 2),
        "metrics": {
            "type_consistency": round(avg_type_consistency * 100, 2),
            "temporal_consistency": round(temporal_consistency * 100, 2)
        },
        "issues": issues
    }


def calculate_timeliness(data: List[Dict], schema_fields: Dict) -> Dict[str, Any]:
    """Calculate timeliness dimension metrics."""
    total_records = len(data)
    if total_records == 0:
        return {"score": 0, "metrics": {}, "issues": ["No data provided"]}
    
    issues = []
    now = datetime.utcnow()
    
    # Find timestamp fields
    timestamp_fields = [f for f in schema_fields.keys() if "timestamp" in f.lower() or "time" in f.lower()]
    
    if not timestamp_fields:
        return {
            "score": 100.0,
            "metrics": {"freshness": 100.0},
            "issues": []
        }
    
    # Calculate data freshness
    freshness_scores = []
    for ts_field in timestamp_fields:
        fresh_records = 0
        for record in data:
            ts_value = record.get(ts_field)
            if ts_value is not None:
                try:
                    if isinstance(ts_value, str):
                        ts = datetime.fromisoformat(ts_value.replace("Z", "+00:00").replace("+00:00", ""))
                    elif isinstance(ts_value, datetime):
                        ts = ts_value
                    else:
                        continue
                    
                    age_hours = (now - ts).total_seconds() / 3600
                    if age_hours <= 24:
                        fresh_records += 1
                except Exception:
                    pass
        
        freshness = fresh_records / total_records if total_records > 0 else 0
        freshness_scores.append(freshness)
    
    avg_freshness = sum(freshness_scores) / len(freshness_scores) if freshness_scores else 1
    score = avg_freshness * 100
    
    if avg_freshness < 0.9:
        issues.append(f"Data freshness is {avg_freshness*100:.1f}% (target: 90%)")
    
    return {
        "score": round(score, 2),
        "metrics": {
            "freshness": round(avg_freshness * 100, 2)
        },
        "issues": issues
    }


def calculate_uniqueness(data: List[Dict], schema_fields: Dict) -> Dict[str, Any]:
    """Calculate uniqueness dimension metrics."""
    total_records = len(data)
    if total_records == 0:
        return {"score": 0, "metrics": {}, "issues": ["No data provided"]}
    
    issues = []
    
    # Check for duplicate records
    record_hashes = []
    for record in data:
        # Create a simple hash of the record
        record_str = str(sorted(record.items()))
        record_hashes.append(hash(record_str))
    
    unique_records = len(set(record_hashes))
    duplicate_rate = 1 - (unique_records / total_records)
    record_uniqueness = 1 - duplicate_rate
    
    # Check for unique keys (fields that should be unique)
    key_fields = [f for f in schema_fields.keys() if "id" in f.lower() or "key" in f.lower()]
    
    key_uniqueness = 1.0
    if key_fields:
        for key_field in key_fields:
            values = [r.get(key_field) for r in data if r.get(key_field) is not None]
            if values:
                unique_values = len(set(values))
                field_uniqueness = unique_values / len(values)
                key_uniqueness = min(key_uniqueness, field_uniqueness)
    
    score = (record_uniqueness * 0.5 + key_uniqueness * 0.5) * 100
    
    if duplicate_rate > 0.01:
        issues.append(f"Duplicate rate: {duplicate_rate*100:.2f}%")
    
    if key_uniqueness < 1.0:
        issues.append(f"Key uniqueness: {key_uniqueness*100:.1f}%")
    
    return {
        "score": round(score, 2),
        "metrics": {
            "record_uniqueness": round(record_uniqueness * 100, 2),
            "key_uniqueness": round(key_uniqueness * 100, 2),
            "duplicate_rate": round(duplicate_rate * 100, 2)
        },
        "issues": issues
    }


def get_grade(score: float) -> str:
    """Convert score to letter grade."""
    if score >= 95:
        return "A+"
    elif score >= 90:
        return "A"
    elif score >= 85:
        return "B+"
    elif score >= 80:
        return "B"
    elif score >= 75:
        return "C+"
    elif score >= 70:
        return "C"
    elif score >= 60:
        return "D"
    else:
        return "F"


# =============================================================================
# Endpoints
# =============================================================================

@router.post("/score", response_model=QualityScoreResponse)
async def calculate_quality_score(
    request: QualityScoreRequest,
    db: AsyncSession = Depends(get_db)
):
    """Calculate data quality score."""
    # Get schema
    result = await db.execute(
        select(ValidationSchema).where(ValidationSchema.id == request.schema_id)
    )
    schema = result.scalar_one_or_none()
    
    if not schema:
        raise HTTPException(status_code=404, detail="Schema not found")
    
    schema_fields = schema.fields or {}
    data = request.data
    
    # Get weights
    weights = request.custom_weights or QUALITY_DIMENSIONS
    if isinstance(weights, dict) and "completeness" not in weights:
        weights = {k: v.get("weight", 0.2) for k, v in QUALITY_DIMENSIONS.items()}
    elif isinstance(weights, dict) and isinstance(list(weights.values())[0], dict):
        weights = {k: v.get("weight", 0.2) for k, v in weights.items()}
    
    # Calculate dimension scores
    dimensions = []
    all_issues = []
    
    completeness = calculate_completeness(data, schema_fields)
    dimensions.append(DimensionScore(
        dimension="completeness",
        score=completeness["score"],
        weight=weights.get("completeness", 0.25),
        weighted_score=completeness["score"] * weights.get("completeness", 0.25),
        metrics=completeness["metrics"],
        issues=completeness["issues"]
    ))
    all_issues.extend(completeness["issues"])
    
    accuracy = calculate_accuracy(data, schema_fields)
    dimensions.append(DimensionScore(
        dimension="accuracy",
        score=accuracy["score"],
        weight=weights.get("accuracy", 0.25),
        weighted_score=accuracy["score"] * weights.get("accuracy", 0.25),
        metrics=accuracy["metrics"],
        issues=accuracy["issues"]
    ))
    all_issues.extend(accuracy["issues"])
    
    consistency = calculate_consistency(data, schema_fields)
    dimensions.append(DimensionScore(
        dimension="consistency",
        score=consistency["score"],
        weight=weights.get("consistency", 0.20),
        weighted_score=consistency["score"] * weights.get("consistency", 0.20),
        metrics=consistency["metrics"],
        issues=consistency["issues"]
    ))
    all_issues.extend(consistency["issues"])
    
    timeliness = calculate_timeliness(data, schema_fields)
    dimensions.append(DimensionScore(
        dimension="timeliness",
        score=timeliness["score"],
        weight=weights.get("timeliness", 0.15),
        weighted_score=timeliness["score"] * weights.get("timeliness", 0.15),
        metrics=timeliness["metrics"],
        issues=timeliness["issues"]
    ))
    all_issues.extend(timeliness["issues"])
    
    uniqueness = calculate_uniqueness(data, schema_fields)
    dimensions.append(DimensionScore(
        dimension="uniqueness",
        score=uniqueness["score"],
        weight=weights.get("uniqueness", 0.15),
        weighted_score=uniqueness["score"] * weights.get("uniqueness", 0.15),
        metrics=uniqueness["metrics"],
        issues=uniqueness["issues"]
    ))
    all_issues.extend(uniqueness["issues"])
    
    # Calculate overall score
    overall_score = sum(d.weighted_score for d in dimensions)
    
    # Generate recommendations
    recommendations = []
    for dim in dimensions:
        if dim.score < 80:
            recommendations.append(f"Improve {dim.dimension}: current score {dim.score:.1f}%")
    
    # Save quality score
    db_score = QualityScore(
        id=str(uuid.uuid4()),
        schema_id=schema.id,
        overall_score=overall_score,
        record_count=len(data),
        dimension_scores={d.dimension: d.score for d in dimensions},
        issues_count=len(all_issues)
    )
    
    db.add(db_score)
    await db.commit()
    
    return QualityScoreResponse(
        id=db_score.id,
        schema_id=schema.id,
        schema_name=schema.name,
        overall_score=round(overall_score, 2),
        grade=get_grade(overall_score),
        record_count=len(data),
        dimensions=dimensions,
        issues_count=len(all_issues),
        recommendations=recommendations,
        computed_at=datetime.utcnow()
    )


@router.get("/dimensions")
async def list_quality_dimensions():
    """List available quality dimensions."""
    return QUALITY_DIMENSIONS


@router.get("/scores", response_model=List[Dict[str, Any]])
async def list_quality_scores(
    schema_id: Optional[str] = None,
    min_score: Optional[float] = Query(None, ge=0, le=100),
    days: int = Query(30, ge=1, le=365),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List historical quality scores."""
    query = select(QualityScore)
    
    filters = []
    
    if schema_id:
        filters.append(QualityScore.schema_id == schema_id)
    
    if min_score is not None:
        filters.append(QualityScore.overall_score >= min_score)
    
    cutoff = datetime.utcnow() - timedelta(days=days)
    filters.append(QualityScore.created_at >= cutoff)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(QualityScore.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    scores = result.scalars().all()
    
    return [
        {
            "id": s.id,
            "schema_id": s.schema_id,
            "overall_score": s.overall_score,
            "grade": get_grade(s.overall_score),
            "record_count": s.record_count,
            "dimension_scores": s.dimension_scores,
            "issues_count": s.issues_count,
            "created_at": s.created_at.isoformat()
        }
        for s in scores
    ]


@router.get("/scores/{score_id}")
async def get_quality_score(
    score_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a specific quality score."""
    result = await db.execute(
        select(QualityScore).where(QualityScore.id == score_id)
    )
    score = result.scalar_one_or_none()
    
    if not score:
        raise HTTPException(status_code=404, detail="Score not found")
    
    return {
        "id": score.id,
        "schema_id": score.schema_id,
        "overall_score": score.overall_score,
        "grade": get_grade(score.overall_score),
        "record_count": score.record_count,
        "dimension_scores": score.dimension_scores,
        "issues_count": score.issues_count,
        "created_at": score.created_at.isoformat()
    }


@router.post("/rules", response_model=QualityRuleResponse, status_code=201)
async def create_quality_rule(
    rule: QualityRuleCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a quality rule."""
    # Validate dimension
    if rule.dimension not in QUALITY_DIMENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid dimension. Valid dimensions: {list(QUALITY_DIMENSIONS.keys())}"
        )
    
    # Verify schema exists
    result = await db.execute(
        select(ValidationSchema).where(ValidationSchema.id == rule.schema_id)
    )
    schema = result.scalar_one_or_none()
    if not schema:
        raise HTTPException(status_code=404, detail="Schema not found")
    
    db_rule = QualityRule(
        id=str(uuid.uuid4()),
        name=rule.name,
        description=rule.description,
        schema_id=rule.schema_id,
        dimension=rule.dimension,
        rule_type=rule.rule_type,
        field=rule.field,
        condition=rule.condition,
        threshold=rule.threshold,
        severity=rule.severity,
        enabled=rule.enabled,
        violations_count=0,
        tags=rule.tags
    )
    
    db.add(db_rule)
    await db.commit()
    await db.refresh(db_rule)
    
    return QualityRuleResponse.model_validate(db_rule)


@router.get("/rules", response_model=List[QualityRuleResponse])
async def list_quality_rules(
    schema_id: Optional[str] = None,
    dimension: Optional[str] = None,
    enabled: Optional[bool] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List quality rules."""
    query = select(QualityRule)
    
    filters = []
    
    if schema_id:
        filters.append(QualityRule.schema_id == schema_id)
    
    if dimension:
        filters.append(QualityRule.dimension == dimension)
    
    if enabled is not None:
        filters.append(QualityRule.enabled == enabled)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(QualityRule.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    rules = result.scalars().all()
    
    return [QualityRuleResponse.model_validate(r) for r in rules]


@router.delete("/rules/{rule_id}", status_code=204)
async def delete_quality_rule(
    rule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a quality rule."""
    result = await db.execute(
        select(QualityRule).where(QualityRule.id == rule_id)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    
    await db.delete(rule)
    await db.commit()


@router.post("/slas", response_model=SLAResponse, status_code=201)
async def create_sla(
    sla: SLACreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a quality SLA."""
    # Validate dimension
    if sla.dimension not in QUALITY_DIMENSIONS and sla.dimension != "overall":
        raise HTTPException(
            status_code=400,
            detail=f"Invalid dimension. Valid: overall, {list(QUALITY_DIMENSIONS.keys())}"
        )
    
    # Verify schema exists
    result = await db.execute(
        select(ValidationSchema).where(ValidationSchema.id == sla.schema_id)
    )
    schema = result.scalar_one_or_none()
    if not schema:
        raise HTTPException(status_code=404, detail="Schema not found")
    
    db_sla = QualitySLA(
        id=str(uuid.uuid4()),
        name=sla.name,
        description=sla.description,
        schema_id=sla.schema_id,
        dimension=sla.dimension,
        target_score=sla.target_score,
        warning_threshold=sla.warning_threshold,
        critical_threshold=sla.critical_threshold,
        evaluation_window_hours=sla.evaluation_window_hours,
        enabled=sla.enabled,
        alert_on_breach=sla.alert_on_breach,
        status="unknown",
        breaches_count=0
    )
    
    db.add(db_sla)
    await db.commit()
    await db.refresh(db_sla)
    
    return SLAResponse.model_validate(db_sla)


@router.get("/slas", response_model=List[SLAResponse])
async def list_slas(
    schema_id: Optional[str] = None,
    status: Optional[str] = None,
    enabled: Optional[bool] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List quality SLAs."""
    query = select(QualitySLA)
    
    filters = []
    
    if schema_id:
        filters.append(QualitySLA.schema_id == schema_id)
    
    if status:
        filters.append(QualitySLA.status == status)
    
    if enabled is not None:
        filters.append(QualitySLA.enabled == enabled)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(QualitySLA.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    slas = result.scalars().all()
    
    return [SLAResponse.model_validate(s) for s in slas]


@router.delete("/slas/{sla_id}", status_code=204)
async def delete_sla(
    sla_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a quality SLA."""
    result = await db.execute(
        select(QualitySLA).where(QualitySLA.id == sla_id)
    )
    sla = result.scalar_one_or_none()
    
    if not sla:
        raise HTTPException(status_code=404, detail="SLA not found")
    
    await db.delete(sla)
    await db.commit()


@router.get("/stats")
async def get_quality_stats(
    schema_id: Optional[str] = None,
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db)
):
    """Get quality statistics."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    filters = [QualityScore.created_at >= cutoff]
    if schema_id:
        filters.append(QualityScore.schema_id == schema_id)
    
    # Average scores
    avg_query = select(func.avg(QualityScore.overall_score)).where(and_(*filters))
    result = await db.execute(avg_query)
    avg_score = result.scalar() or 0
    
    # Score distribution
    score_query = select(
        func.count(QualityScore.id)
    ).where(and_(*filters))
    
    result = await db.execute(score_query)
    total_scores = result.scalar() or 0
    
    # Trend (last 7 days vs previous 7 days)
    recent_cutoff = datetime.utcnow() - timedelta(days=7)
    prev_cutoff = datetime.utcnow() - timedelta(days=14)
    
    recent_query = select(func.avg(QualityScore.overall_score)).where(
        and_(QualityScore.created_at >= recent_cutoff, *([QualityScore.schema_id == schema_id] if schema_id else []))
    )
    result = await db.execute(recent_query)
    recent_avg = result.scalar() or 0
    
    prev_query = select(func.avg(QualityScore.overall_score)).where(
        and_(
            QualityScore.created_at >= prev_cutoff,
            QualityScore.created_at < recent_cutoff,
            *([QualityScore.schema_id == schema_id] if schema_id else [])
        )
    )
    result = await db.execute(prev_query)
    prev_avg = result.scalar() or recent_avg
    
    trend = round(recent_avg - prev_avg, 2) if prev_avg else 0
    
    return {
        "time_range_days": days,
        "total_scores": total_scores,
        "average_score": round(avg_score, 2),
        "average_grade": get_grade(avg_score),
        "trend": {
            "direction": "up" if trend > 0 else "down" if trend < 0 else "stable",
            "change": trend
        }
    }
