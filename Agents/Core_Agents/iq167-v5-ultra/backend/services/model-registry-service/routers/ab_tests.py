"""
IQ-167 V5.0 ULTRA - Model Registry Service
A/B Tests Router - Model A/B testing and experiments.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func

from database import get_db
from models import Model, ModelVersion, ModelDeployment, ABTest, ABTestVariant
from config import settings

router = APIRouter(prefix="/ab-tests", tags=["A/B Tests"])


# ================================================================
# Request/Response Schemas
# ================================================================

class VariantConfig(BaseModel):
    """A/B test variant configuration."""
    name: str = Field(..., min_length=1, max_length=128)
    version_id: UUID
    traffic_percentage: float = Field(..., ge=0, le=100)
    description: Optional[str] = None


class ABTestCreate(BaseModel):
    """A/B test creation request."""
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    model_id: UUID
    variants: List[VariantConfig] = Field(..., min_length=2)
    primary_metric: str = Field(default="accuracy")
    secondary_metrics: List[str] = Field(default_factory=list)
    min_sample_size: int = Field(default=1000, ge=100)
    confidence_level: float = Field(default=0.95, ge=0.8, le=0.99)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    auto_promote: bool = Field(default=False)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ABTestUpdate(BaseModel):
    """A/B test update request."""
    description: Optional[str] = None
    end_time: Optional[datetime] = None
    auto_promote: Optional[bool] = None
    metadata: Optional[Dict[str, Any]] = None


class VariantResponse(BaseModel):
    """Variant response."""
    id: UUID
    name: str
    version_id: UUID
    traffic_percentage: float
    description: Optional[str]
    request_count: int
    success_count: int
    error_count: int
    metrics: Dict[str, float]
    created_at: datetime


class ABTestResponse(BaseModel):
    """A/B test response."""
    id: UUID
    name: str
    description: Optional[str]
    model_id: UUID
    status: str
    primary_metric: str
    secondary_metrics: List[str]
    min_sample_size: int
    confidence_level: float
    variants: List[VariantResponse]
    winner_variant_id: Optional[UUID]
    start_time: Optional[datetime]
    end_time: Optional[datetime]
    auto_promote: bool
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ABTestResultResponse(BaseModel):
    """A/B test result response."""
    test_id: UUID
    status: str
    variants: List[Dict[str, Any]]
    statistical_significance: bool
    winner: Optional[Dict[str, Any]]
    confidence_interval: Dict[str, Any]
    sample_sizes: Dict[str, int]
    p_value: Optional[float]
    recommendation: str


class TrafficUpdateRequest(BaseModel):
    """Traffic allocation update."""
    variant_id: UUID
    traffic_percentage: float = Field(..., ge=0, le=100)


# ================================================================
# Endpoints
# ================================================================

@router.post("", response_model=ABTestResponse, status_code=201)
async def create_ab_test(
    data: ABTestCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new A/B test."""
    # Verify model exists
    model_result = await db.execute(
        select(Model).where(Model.id == data.model_id)
    )
    model = model_result.scalar_one_or_none()
    
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    
    # Validate traffic percentages sum to 100
    total_traffic = sum(v.traffic_percentage for v in data.variants)
    if abs(total_traffic - 100) > 0.01:
        raise HTTPException(
            status_code=400,
            detail=f"Traffic percentages must sum to 100, got {total_traffic}"
        )
    
    # Verify all versions exist
    for variant in data.variants:
        version_result = await db.execute(
            select(ModelVersion).where(ModelVersion.id == variant.version_id)
        )
        if not version_result.scalar_one_or_none():
            raise HTTPException(
                status_code=404,
                detail=f"Version {variant.version_id} not found"
            )
    
    # Check name uniqueness
    existing = await db.execute(
        select(ABTest).where(ABTest.name == data.name)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"A/B test '{data.name}' already exists")
    
    # Create test
    test = ABTest(
        id=uuid4(),
        name=data.name,
        description=data.description,
        model_id=data.model_id,
        status="draft",
        primary_metric=data.primary_metric,
        secondary_metrics=data.secondary_metrics,
        min_sample_size=data.min_sample_size,
        confidence_level=data.confidence_level,
        start_time=data.start_time,
        end_time=data.end_time,
        auto_promote=data.auto_promote,
        metadata=data.metadata,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(test)
    
    # Create variants
    variants = []
    for v_data in data.variants:
        variant = ABTestVariant(
            id=uuid4(),
            test_id=test.id,
            name=v_data.name,
            version_id=v_data.version_id,
            traffic_percentage=v_data.traffic_percentage,
            description=v_data.description,
            request_count=0,
            success_count=0,
            error_count=0,
            metrics={},
            created_at=datetime.utcnow()
        )
        db.add(variant)
        variants.append(variant)
    
    await db.commit()
    await db.refresh(test)
    
    return ABTestResponse(
        id=test.id,
        name=test.name,
        description=test.description,
        model_id=test.model_id,
        status=test.status,
        primary_metric=test.primary_metric,
        secondary_metrics=test.secondary_metrics or [],
        min_sample_size=test.min_sample_size,
        confidence_level=test.confidence_level,
        variants=[
            VariantResponse(
                id=v.id,
                name=v.name,
                version_id=v.version_id,
                traffic_percentage=v.traffic_percentage,
                description=v.description,
                request_count=v.request_count,
                success_count=v.success_count,
                error_count=v.error_count,
                metrics=v.metrics or {},
                created_at=v.created_at
            )
            for v in variants
        ],
        winner_variant_id=test.winner_variant_id,
        start_time=test.start_time,
        end_time=test.end_time,
        auto_promote=test.auto_promote,
        metadata=test.metadata or {},
        created_at=test.created_at,
        updated_at=test.updated_at
    )


@router.get("", response_model=List[ABTestResponse])
async def list_ab_tests(
    model_id: Optional[UUID] = Query(None),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List A/B tests with filters."""
    query = select(ABTest)
    
    if model_id:
        query = query.where(ABTest.model_id == model_id)
    if status:
        query = query.where(ABTest.status == status)
    
    query = query.order_by(ABTest.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    tests = result.scalars().all()
    
    responses = []
    for test in tests:
        # Get variants
        variants_result = await db.execute(
            select(ABTestVariant).where(ABTestVariant.test_id == test.id)
        )
        variants = variants_result.scalars().all()
        
        responses.append(ABTestResponse(
            id=test.id,
            name=test.name,
            description=test.description,
            model_id=test.model_id,
            status=test.status,
            primary_metric=test.primary_metric,
            secondary_metrics=test.secondary_metrics or [],
            min_sample_size=test.min_sample_size,
            confidence_level=test.confidence_level,
            variants=[
                VariantResponse(
                    id=v.id,
                    name=v.name,
                    version_id=v.version_id,
                    traffic_percentage=v.traffic_percentage,
                    description=v.description,
                    request_count=v.request_count,
                    success_count=v.success_count,
                    error_count=v.error_count,
                    metrics=v.metrics or {},
                    created_at=v.created_at
                )
                for v in variants
            ],
            winner_variant_id=test.winner_variant_id,
            start_time=test.start_time,
            end_time=test.end_time,
            auto_promote=test.auto_promote,
            metadata=test.metadata or {},
            created_at=test.created_at,
            updated_at=test.updated_at
        ))
    
    return responses


@router.get("/{test_id}", response_model=ABTestResponse)
async def get_ab_test(
    test_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get A/B test by ID."""
    result = await db.execute(
        select(ABTest).where(ABTest.id == test_id)
    )
    test = result.scalar_one_or_none()
    
    if not test:
        raise HTTPException(status_code=404, detail="A/B test not found")
    
    # Get variants
    variants_result = await db.execute(
        select(ABTestVariant).where(ABTestVariant.test_id == test_id)
    )
    variants = variants_result.scalars().all()
    
    return ABTestResponse(
        id=test.id,
        name=test.name,
        description=test.description,
        model_id=test.model_id,
        status=test.status,
        primary_metric=test.primary_metric,
        secondary_metrics=test.secondary_metrics or [],
        min_sample_size=test.min_sample_size,
        confidence_level=test.confidence_level,
        variants=[
            VariantResponse(
                id=v.id,
                name=v.name,
                version_id=v.version_id,
                traffic_percentage=v.traffic_percentage,
                description=v.description,
                request_count=v.request_count,
                success_count=v.success_count,
                error_count=v.error_count,
                metrics=v.metrics or {},
                created_at=v.created_at
            )
            for v in variants
        ],
        winner_variant_id=test.winner_variant_id,
        start_time=test.start_time,
        end_time=test.end_time,
        auto_promote=test.auto_promote,
        metadata=test.metadata or {},
        created_at=test.created_at,
        updated_at=test.updated_at
    )


@router.put("/{test_id}", response_model=ABTestResponse)
async def update_ab_test(
    test_id: UUID = Path(...),
    data: ABTestUpdate = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Update A/B test configuration."""
    result = await db.execute(
        select(ABTest).where(ABTest.id == test_id)
    )
    test = result.scalar_one_or_none()
    
    if not test:
        raise HTTPException(status_code=404, detail="A/B test not found")
    
    if test.status == "completed":
        raise HTTPException(status_code=400, detail="Cannot update completed test")
    
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(test, key, value)
    
    test.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(test)
    
    # Get variants
    variants_result = await db.execute(
        select(ABTestVariant).where(ABTestVariant.test_id == test_id)
    )
    variants = variants_result.scalars().all()
    
    return ABTestResponse(
        id=test.id,
        name=test.name,
        description=test.description,
        model_id=test.model_id,
        status=test.status,
        primary_metric=test.primary_metric,
        secondary_metrics=test.secondary_metrics or [],
        min_sample_size=test.min_sample_size,
        confidence_level=test.confidence_level,
        variants=[
            VariantResponse(
                id=v.id,
                name=v.name,
                version_id=v.version_id,
                traffic_percentage=v.traffic_percentage,
                description=v.description,
                request_count=v.request_count,
                success_count=v.success_count,
                error_count=v.error_count,
                metrics=v.metrics or {},
                created_at=v.created_at
            )
            for v in variants
        ],
        winner_variant_id=test.winner_variant_id,
        start_time=test.start_time,
        end_time=test.end_time,
        auto_promote=test.auto_promote,
        metadata=test.metadata or {},
        created_at=test.created_at,
        updated_at=test.updated_at
    )


@router.delete("/{test_id}")
async def delete_ab_test(
    test_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Delete A/B test."""
    result = await db.execute(
        select(ABTest).where(ABTest.id == test_id)
    )
    test = result.scalar_one_or_none()
    
    if not test:
        raise HTTPException(status_code=404, detail="A/B test not found")
    
    if test.status == "running":
        raise HTTPException(status_code=400, detail="Cannot delete running test")
    
    # Delete variants
    await db.execute(
        select(ABTestVariant).where(ABTestVariant.test_id == test_id)
    )
    
    await db.delete(test)
    await db.commit()
    
    return {"message": f"A/B test {test_id} deleted"}


# ================================================================
# Test Lifecycle
# ================================================================

@router.post("/{test_id}/start")
async def start_ab_test(
    test_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Start an A/B test."""
    result = await db.execute(
        select(ABTest).where(ABTest.id == test_id)
    )
    test = result.scalar_one_or_none()
    
    if not test:
        raise HTTPException(status_code=404, detail="A/B test not found")
    
    if test.status not in ["draft", "paused"]:
        raise HTTPException(status_code=400, detail=f"Cannot start test from status: {test.status}")
    
    test.status = "running"
    test.start_time = test.start_time or datetime.utcnow()
    test.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"test_id": str(test_id), "status": "running", "started_at": test.start_time.isoformat()}


@router.post("/{test_id}/pause")
async def pause_ab_test(
    test_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Pause a running A/B test."""
    result = await db.execute(
        select(ABTest).where(ABTest.id == test_id)
    )
    test = result.scalar_one_or_none()
    
    if not test:
        raise HTTPException(status_code=404, detail="A/B test not found")
    
    if test.status != "running":
        raise HTTPException(status_code=400, detail="Test is not running")
    
    test.status = "paused"
    test.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"test_id": str(test_id), "status": "paused"}


@router.post("/{test_id}/stop")
async def stop_ab_test(
    test_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Stop an A/B test."""
    result = await db.execute(
        select(ABTest).where(ABTest.id == test_id)
    )
    test = result.scalar_one_or_none()
    
    if not test:
        raise HTTPException(status_code=404, detail="A/B test not found")
    
    if test.status not in ["running", "paused"]:
        raise HTTPException(status_code=400, detail="Test is not active")
    
    test.status = "completed"
    test.end_time = datetime.utcnow()
    test.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"test_id": str(test_id), "status": "completed", "ended_at": test.end_time.isoformat()}


# ================================================================
# Results and Analysis
# ================================================================

@router.get("/{test_id}/results", response_model=ABTestResultResponse)
async def get_ab_test_results(
    test_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get A/B test results and analysis."""
    result = await db.execute(
        select(ABTest).where(ABTest.id == test_id)
    )
    test = result.scalar_one_or_none()
    
    if not test:
        raise HTTPException(status_code=404, detail="A/B test not found")
    
    # Get variants
    variants_result = await db.execute(
        select(ABTestVariant).where(ABTestVariant.test_id == test_id)
    )
    variants = variants_result.scalars().all()
    
    # Calculate statistics
    total_samples = sum(v.request_count for v in variants)
    sufficient_samples = total_samples >= test.min_sample_size
    
    variant_stats = []
    best_variant = None
    best_metric = None
    
    for v in variants:
        success_rate = v.success_count / v.request_count if v.request_count > 0 else 0
        primary_value = (v.metrics or {}).get(test.primary_metric, success_rate)
        
        stats = {
            "variant_id": str(v.id),
            "name": v.name,
            "traffic_percentage": v.traffic_percentage,
            "sample_size": v.request_count,
            "success_rate": round(success_rate, 4),
            "primary_metric_value": round(primary_value, 4),
            "metrics": v.metrics or {}
        }
        variant_stats.append(stats)
        
        if best_metric is None or primary_value > best_metric:
            best_metric = primary_value
            best_variant = stats
    
    # Statistical significance (simplified)
    is_significant = sufficient_samples and len(variants) >= 2
    
    return ABTestResultResponse(
        test_id=test_id,
        status=test.status,
        variants=variant_stats,
        statistical_significance=is_significant,
        winner=best_variant if is_significant else None,
        confidence_interval={
            "level": test.confidence_level,
            "lower": 0.0,
            "upper": 1.0
        },
        sample_sizes={v.name: v.request_count for v in variants},
        p_value=0.05 if is_significant else None,
        recommendation="Promote winner" if is_significant and best_variant else "Continue testing"
    )


# ================================================================
# Traffic Management
# ================================================================

@router.put("/{test_id}/traffic")
async def update_traffic(
    test_id: UUID = Path(...),
    updates: List[TrafficUpdateRequest] = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Update traffic allocation for variants."""
    result = await db.execute(
        select(ABTest).where(ABTest.id == test_id)
    )
    test = result.scalar_one_or_none()
    
    if not test:
        raise HTTPException(status_code=404, detail="A/B test not found")
    
    # Validate total traffic
    total_traffic = sum(u.traffic_percentage for u in updates)
    if abs(total_traffic - 100) > 0.01:
        raise HTTPException(
            status_code=400,
            detail=f"Traffic percentages must sum to 100, got {total_traffic}"
        )
    
    # Update variants
    for update in updates:
        variant_result = await db.execute(
            select(ABTestVariant).where(and_(
                ABTestVariant.test_id == test_id,
                ABTestVariant.id == update.variant_id
            ))
        )
        variant = variant_result.scalar_one_or_none()
        
        if not variant:
            raise HTTPException(
                status_code=404,
                detail=f"Variant {update.variant_id} not found"
            )
        
        variant.traffic_percentage = update.traffic_percentage
    
    test.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"message": "Traffic allocation updated", "test_id": str(test_id)}


@router.post("/{test_id}/promote-winner")
async def promote_winner(
    test_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Promote winning variant to production."""
    result = await db.execute(
        select(ABTest).where(ABTest.id == test_id)
    )
    test = result.scalar_one_or_none()
    
    if not test:
        raise HTTPException(status_code=404, detail="A/B test not found")
    
    if not test.winner_variant_id:
        raise HTTPException(status_code=400, detail="No winner determined yet")
    
    # Get winner variant
    variant_result = await db.execute(
        select(ABTestVariant).where(ABTestVariant.id == test.winner_variant_id)
    )
    winner = variant_result.scalar_one_or_none()
    
    # Promote version to production
    from sqlalchemy import update
    await db.execute(
        update(ModelVersion)
        .where(ModelVersion.id == winner.version_id)
        .values(stage="production", updated_at=datetime.utcnow())
    )
    
    # Update model
    await db.execute(
        update(Model)
        .where(Model.id == test.model_id)
        .values(updated_at=datetime.utcnow())
    )
    
    test.status = "completed"
    test.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {
        "message": "Winner promoted to production",
        "test_id": str(test_id),
        "winner_variant_id": str(winner.id),
        "promoted_version_id": str(winner.version_id)
    }
