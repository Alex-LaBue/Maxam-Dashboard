"""
IQ-167 V5.0 ULTRA - Data Validation Service Profiling Router

Data profiling endpoints for understanding data characteristics,
distributions, and quality metrics.
"""

import uuid
import math
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query
from sqlalchemy import select, func, and_, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings, DATA_TYPES
from models import DataProfile, ValidationSchema

router = APIRouter(prefix="/profiling", tags=["Data Profiling"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class ProfileRequest(BaseModel):
    """Request to profile data."""
    schema_id: str = Field(..., description="Schema to profile against")
    data: List[Dict[str, Any]] = Field(..., min_items=1, max_items=10000)
    include_samples: bool = Field(default=True)
    sample_size: int = Field(default=5, ge=1, le=20)


class ColumnProfile(BaseModel):
    """Profile for a single column/field."""
    name: str
    data_type: str
    total_count: int
    null_count: int
    null_ratio: float
    unique_count: int
    unique_ratio: float
    
    # Numeric stats (if applicable)
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    mean_value: Optional[float] = None
    median_value: Optional[float] = None
    std_value: Optional[float] = None
    sum_value: Optional[float] = None
    p25_value: Optional[float] = None
    p75_value: Optional[float] = None
    p95_value: Optional[float] = None
    p99_value: Optional[float] = None
    
    # String stats (if applicable)
    min_length: Optional[int] = None
    max_length: Optional[int] = None
    avg_length: Optional[float] = None
    
    # Distribution
    top_values: List[Dict[str, Any]] = Field(default_factory=list)
    histogram: Optional[Dict[str, Any]] = None
    
    # Quality indicators
    is_constant: bool = False
    has_outliers: bool = False
    outlier_count: int = 0
    
    # Samples
    sample_values: List[Any] = Field(default_factory=list)


class DataProfileResponse(BaseModel):
    """Response with complete data profile."""
    id: str
    schema_id: str
    schema_name: str
    record_count: int
    column_count: int
    profiled_at: datetime
    duration_ms: float
    columns: List[ColumnProfile]
    correlations: Optional[Dict[str, Dict[str, float]]] = None
    quality_score: float
    issues: List[Dict[str, Any]]


class ProfileHistoryResponse(BaseModel):
    """Historical profile information."""
    id: str
    schema_id: str
    schema_name: str
    record_count: int
    column_count: int
    quality_score: float
    profiled_at: datetime

    class Config:
        from_attributes = True


# =============================================================================
# Helper Functions
# =============================================================================

def profile_column(name: str, values: List[Any], include_samples: bool = True, sample_size: int = 5) -> ColumnProfile:
    """Profile a single column."""
    total = len(values)
    non_null = [v for v in values if v is not None]
    null_count = total - len(non_null)
    
    # Determine data type
    types = set(type(v).__name__ for v in non_null[:100] if v is not None)
    if not types:
        data_type = "null"
    elif len(types) == 1:
        data_type = types.pop()
    else:
        data_type = "mixed"
    
    # Unique values
    try:
        unique_values = set(str(v) for v in non_null)
        unique_count = len(unique_values)
    except:
        unique_count = len(non_null)
    
    profile = ColumnProfile(
        name=name,
        data_type=data_type,
        total_count=total,
        null_count=null_count,
        null_ratio=round(null_count / total, 4) if total > 0 else 0,
        unique_count=unique_count,
        unique_ratio=round(unique_count / len(non_null), 4) if non_null else 0,
        is_constant=unique_count <= 1
    )
    
    # Numeric statistics
    if data_type in ["int", "float", "Decimal"] and non_null:
        try:
            numeric = [float(v) for v in non_null if isinstance(v, (int, float))]
            if numeric:
                numeric_sorted = sorted(numeric)
                n = len(numeric)
                
                profile.min_value = min(numeric)
                profile.max_value = max(numeric)
                profile.mean_value = round(sum(numeric) / n, 4)
                profile.sum_value = sum(numeric)
                
                # Median and percentiles
                profile.median_value = numeric_sorted[n // 2]
                profile.p25_value = numeric_sorted[int(n * 0.25)]
                profile.p75_value = numeric_sorted[int(n * 0.75)]
                profile.p95_value = numeric_sorted[int(n * 0.95)]
                profile.p99_value = numeric_sorted[int(n * 0.99)]
                
                # Standard deviation
                mean = profile.mean_value
                variance = sum((x - mean) ** 2 for x in numeric) / n
                profile.std_value = round(math.sqrt(variance), 4)
                
                # Outlier detection (IQR method)
                q1 = profile.p25_value
                q3 = profile.p75_value
                iqr = q3 - q1
                lower = q1 - 1.5 * iqr
                upper = q3 + 1.5 * iqr
                outliers = [v for v in numeric if v < lower or v > upper]
                profile.outlier_count = len(outliers)
                profile.has_outliers = len(outliers) > 0
                
                # Histogram
                if n >= 10:
                    num_bins = min(20, int(math.sqrt(n)))
                    bin_width = (profile.max_value - profile.min_value) / num_bins if profile.max_value > profile.min_value else 1
                    bins = []
                    for i in range(num_bins):
                        bin_start = profile.min_value + i * bin_width
                        bin_end = bin_start + bin_width
                        count = sum(1 for v in numeric if bin_start <= v < bin_end)
                        bins.append({
                            "start": round(bin_start, 4),
                            "end": round(bin_end, 4),
                            "count": count
                        })
                    profile.histogram = {"bins": bins, "num_bins": num_bins}
        except Exception:
            pass
    
    # String statistics
    if data_type == "str" and non_null:
        try:
            lengths = [len(str(v)) for v in non_null]
            profile.min_length = min(lengths)
            profile.max_length = max(lengths)
            profile.avg_length = round(sum(lengths) / len(lengths), 2)
        except Exception:
            pass
    
    # Top values
    try:
        value_counts = Counter(str(v) for v in non_null)
        top = value_counts.most_common(10)
        profile.top_values = [
            {"value": v, "count": c, "percentage": round(c / len(non_null) * 100, 2)}
            for v, c in top
        ]
    except Exception:
        pass
    
    # Sample values
    if include_samples and non_null:
        profile.sample_values = non_null[:sample_size]
    
    return profile


def calculate_correlations(data: List[Dict], numeric_columns: List[str]) -> Dict[str, Dict[str, float]]:
    """Calculate correlation matrix for numeric columns."""
    if len(numeric_columns) < 2:
        return {}
    
    correlations = {}
    for col1 in numeric_columns:
        correlations[col1] = {}
        for col2 in numeric_columns:
            if col1 == col2:
                correlations[col1][col2] = 1.0
            elif col2 in correlations and col1 in correlations[col2]:
                correlations[col1][col2] = correlations[col2][col1]
            else:
                # Calculate Pearson correlation
                try:
                    vals1 = [float(r.get(col1, 0)) for r in data if r.get(col1) is not None and r.get(col2) is not None]
                    vals2 = [float(r.get(col2, 0)) for r in data if r.get(col1) is not None and r.get(col2) is not None]
                    
                    if len(vals1) < 3:
                        correlations[col1][col2] = 0.0
                        continue
                    
                    n = len(vals1)
                    mean1 = sum(vals1) / n
                    mean2 = sum(vals2) / n
                    
                    cov = sum((v1 - mean1) * (v2 - mean2) for v1, v2 in zip(vals1, vals2)) / n
                    std1 = math.sqrt(sum((v - mean1) ** 2 for v in vals1) / n)
                    std2 = math.sqrt(sum((v - mean2) ** 2 for v in vals2) / n)
                    
                    if std1 > 0 and std2 > 0:
                        correlations[col1][col2] = round(cov / (std1 * std2), 4)
                    else:
                        correlations[col1][col2] = 0.0
                except Exception:
                    correlations[col1][col2] = 0.0
    
    return correlations


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=DataProfileResponse)
async def profile_data(
    request: ProfileRequest,
    db: AsyncSession = Depends(get_db)
):
    """Profile data against a schema."""
    start_time = datetime.utcnow()
    
    # Get schema
    result = await db.execute(
        select(ValidationSchema).where(ValidationSchema.id == request.schema_id)
    )
    schema = result.scalar_one_or_none()
    
    if not schema:
        raise HTTPException(status_code=404, detail="Schema not found")
    
    data = request.data
    record_count = len(data)
    
    # Get all column names
    all_columns = set()
    for record in data:
        all_columns.update(record.keys())
    
    # Profile each column
    columns = []
    numeric_columns = []
    issues = []
    
    for col_name in sorted(all_columns):
        values = [r.get(col_name) for r in data]
        col_profile = profile_column(
            col_name, values, 
            request.include_samples, 
            request.sample_size
        )
        columns.append(col_profile)
        
        if col_profile.data_type in ["int", "float", "Decimal"]:
            numeric_columns.append(col_name)
        
        # Identify issues
        if col_profile.null_ratio > 0.5:
            issues.append({
                "column": col_name,
                "issue": "high_null_ratio",
                "severity": "warning",
                "detail": f"Column has {col_profile.null_ratio * 100:.1f}% null values"
            })
        
        if col_profile.is_constant:
            issues.append({
                "column": col_name,
                "issue": "constant_value",
                "severity": "info",
                "detail": "Column has only one unique value"
            })
        
        if col_profile.has_outliers and col_profile.outlier_count > record_count * 0.05:
            issues.append({
                "column": col_name,
                "issue": "many_outliers",
                "severity": "warning",
                "detail": f"Column has {col_profile.outlier_count} outliers"
            })
    
    # Calculate correlations for numeric columns
    correlations = None
    if len(numeric_columns) >= 2 and record_count >= 10:
        correlations = calculate_correlations(data, numeric_columns[:10])  # Limit to 10 columns
    
    # Calculate quality score
    quality_scores = []
    for col in columns:
        col_score = 1.0
        col_score -= col.null_ratio * 0.5  # Penalize nulls
        if col.is_constant:
            col_score -= 0.2
        quality_scores.append(max(0, col_score))
    
    overall_quality = round(sum(quality_scores) / len(quality_scores) * 100, 2) if quality_scores else 100.0
    
    duration_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
    
    # Save profile
    profile = DataProfile(
        id=str(uuid.uuid4()),
        schema_id=schema.id,
        record_count=record_count,
        column_count=len(columns),
        quality_score=overall_quality,
        profile_data={
            "columns": [c.model_dump() for c in columns],
            "correlations": correlations,
            "issues": issues
        },
        duration_ms=duration_ms
    )
    
    db.add(profile)
    await db.commit()
    
    return DataProfileResponse(
        id=profile.id,
        schema_id=schema.id,
        schema_name=schema.name,
        record_count=record_count,
        column_count=len(columns),
        profiled_at=datetime.utcnow(),
        duration_ms=duration_ms,
        columns=columns,
        correlations=correlations,
        quality_score=overall_quality,
        issues=issues
    )


@router.get("", response_model=List[ProfileHistoryResponse])
async def list_profiles(
    schema_id: Optional[str] = None,
    min_quality: Optional[float] = Query(None, ge=0, le=100),
    days: int = Query(30, ge=1, le=365),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List data profiles."""
    query = select(DataProfile).join(ValidationSchema)
    
    filters = []
    
    if schema_id:
        filters.append(DataProfile.schema_id == schema_id)
    
    if min_quality is not None:
        filters.append(DataProfile.quality_score >= min_quality)
    
    cutoff = datetime.utcnow() - timedelta(days=days)
    filters.append(DataProfile.created_at >= cutoff)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(DataProfile.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    profiles = result.scalars().all()
    
    return [ProfileHistoryResponse.model_validate(p) for p in profiles]


@router.get("/{profile_id}", response_model=DataProfileResponse)
async def get_profile(
    profile_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a specific data profile."""
    result = await db.execute(
        select(DataProfile).join(ValidationSchema).where(DataProfile.id == profile_id)
    )
    profile = result.scalar_one_or_none()
    
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    
    profile_data = profile.profile_data or {}
    
    return DataProfileResponse(
        id=profile.id,
        schema_id=profile.schema_id,
        schema_name=profile.schema.name if profile.schema else "Unknown",
        record_count=profile.record_count,
        column_count=profile.column_count,
        profiled_at=profile.created_at,
        duration_ms=profile.duration_ms,
        columns=[ColumnProfile(**c) for c in profile_data.get("columns", [])],
        correlations=profile_data.get("correlations"),
        quality_score=profile.quality_score,
        issues=profile_data.get("issues", [])
    )


@router.delete("/{profile_id}", status_code=204)
async def delete_profile(
    profile_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a data profile."""
    result = await db.execute(
        select(DataProfile).where(DataProfile.id == profile_id)
    )
    profile = result.scalar_one_or_none()
    
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    
    await db.delete(profile)
    await db.commit()


@router.get("/schema/{schema_id}/latest", response_model=DataProfileResponse)
async def get_latest_profile(
    schema_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get the most recent profile for a schema."""
    result = await db.execute(
        select(DataProfile)
        .join(ValidationSchema)
        .where(DataProfile.schema_id == schema_id)
        .order_by(desc(DataProfile.created_at))
        .limit(1)
    )
    profile = result.scalar_one_or_none()
    
    if not profile:
        raise HTTPException(status_code=404, detail="No profiles found for schema")
    
    profile_data = profile.profile_data or {}
    
    return DataProfileResponse(
        id=profile.id,
        schema_id=profile.schema_id,
        schema_name=profile.schema.name if profile.schema else "Unknown",
        record_count=profile.record_count,
        column_count=profile.column_count,
        profiled_at=profile.created_at,
        duration_ms=profile.duration_ms,
        columns=[ColumnProfile(**c) for c in profile_data.get("columns", [])],
        correlations=profile_data.get("correlations"),
        quality_score=profile.quality_score,
        issues=profile_data.get("issues", [])
    )


@router.post("/compare")
async def compare_profiles(
    profile_ids: List[str] = Query(..., min_items=2, max_items=5),
    db: AsyncSession = Depends(get_db)
):
    """Compare multiple data profiles."""
    result = await db.execute(
        select(DataProfile).where(DataProfile.id.in_(profile_ids))
    )
    profiles = result.scalars().all()
    
    if len(profiles) != len(profile_ids):
        raise HTTPException(status_code=404, detail="One or more profiles not found")
    
    # Build comparison
    comparison = {
        "profiles": [],
        "column_comparison": {},
        "quality_trend": []
    }
    
    all_columns = set()
    for profile in sorted(profiles, key=lambda p: p.created_at):
        profile_data = profile.profile_data or {}
        columns = profile_data.get("columns", [])
        
        comparison["profiles"].append({
            "id": profile.id,
            "profiled_at": profile.created_at.isoformat(),
            "record_count": profile.record_count,
            "quality_score": profile.quality_score
        })
        
        comparison["quality_trend"].append({
            "date": profile.created_at.isoformat(),
            "score": profile.quality_score
        })
        
        for col in columns:
            col_name = col["name"]
            all_columns.add(col_name)
            
            if col_name not in comparison["column_comparison"]:
                comparison["column_comparison"][col_name] = []
            
            comparison["column_comparison"][col_name].append({
                "profile_id": profile.id,
                "null_ratio": col.get("null_ratio"),
                "unique_ratio": col.get("unique_ratio"),
                "mean_value": col.get("mean_value"),
                "std_value": col.get("std_value")
            })
    
    return comparison


@router.get("/stats")
async def get_profiling_stats(
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db)
):
    """Get profiling statistics."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    # Total profiles
    count_query = select(func.count(DataProfile.id)).where(
        DataProfile.created_at >= cutoff
    )
    result = await db.execute(count_query)
    total_profiles = result.scalar()
    
    # Average quality
    quality_query = select(
        func.avg(DataProfile.quality_score),
        func.min(DataProfile.quality_score),
        func.max(DataProfile.quality_score)
    ).where(DataProfile.created_at >= cutoff)
    
    result = await db.execute(quality_query)
    row = result.one()
    
    # Profiles by schema
    by_schema_query = select(
        DataProfile.schema_id,
        func.count(DataProfile.id)
    ).where(
        DataProfile.created_at >= cutoff
    ).group_by(DataProfile.schema_id)
    
    result = await db.execute(by_schema_query)
    by_schema = {row[0]: row[1] for row in result.all()}
    
    return {
        "time_range_days": days,
        "total_profiles": total_profiles,
        "quality": {
            "average": round(row[0], 2) if row[0] else 0,
            "min": round(row[1], 2) if row[1] else 0,
            "max": round(row[2], 2) if row[2] else 0
        },
        "by_schema": by_schema
    }
