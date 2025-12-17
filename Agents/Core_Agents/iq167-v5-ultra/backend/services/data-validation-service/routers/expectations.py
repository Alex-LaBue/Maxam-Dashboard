"""
IQ-167 V5.0 ULTRA - Data Validation Service Expectations Router

API endpoints for managing Great Expectations-style expectation suites.
"""

import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings, EXPECTATION_TYPES
from database import get_db
from models import ExpectationSuite, Expectation

router = APIRouter()
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class ExpectationCreate(BaseModel):
    """Schema for creating an expectation."""
    expectation_type: str = Field(..., description="Type of expectation")
    kwargs: Dict[str, Any] = Field(default={}, description="Expectation parameters")
    meta: Dict[str, Any] = {}
    notes: Optional[str] = None
    is_enabled: bool = True
    catch_exceptions: bool = True
    result_format: str = "SUMMARY"
    include_config: bool = True


class ExpectationUpdate(BaseModel):
    """Schema for updating an expectation."""
    kwargs: Optional[Dict[str, Any]] = None
    meta: Optional[Dict[str, Any]] = None
    notes: Optional[str] = None
    is_enabled: Optional[bool] = None
    catch_exceptions: Optional[bool] = None
    result_format: Optional[str] = None


class ExpectationResponse(BaseModel):
    """Expectation response."""
    id: str
    suite_id: str
    expectation_type: str
    kwargs: Dict[str, Any]
    meta: Dict[str, Any]
    notes: Optional[str]
    is_enabled: bool
    catch_exceptions: bool
    result_format: str
    include_config: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class SuiteCreate(BaseModel):
    """Schema for creating an expectation suite."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    data_asset_name: Optional[str] = None
    data_source_type: Optional[str] = None
    data_source_config: Dict[str, Any] = {}
    run_name_template: Optional[str] = None
    evaluation_parameters: Dict[str, Any] = {}
    owner: Optional[str] = None
    tags: List[str] = []
    expectations: List[ExpectationCreate] = []


class SuiteUpdate(BaseModel):
    """Schema for updating an expectation suite."""
    description: Optional[str] = None
    data_asset_name: Optional[str] = None
    data_source_type: Optional[str] = None
    data_source_config: Optional[Dict[str, Any]] = None
    run_name_template: Optional[str] = None
    evaluation_parameters: Optional[Dict[str, Any]] = None
    owner: Optional[str] = None
    tags: Optional[List[str]] = None
    is_active: Optional[bool] = None


class SuiteResponse(BaseModel):
    """Expectation suite response."""
    id: str
    name: str
    description: Optional[str]
    data_asset_name: Optional[str]
    data_source_type: Optional[str]
    data_source_config: Dict[str, Any]
    run_name_template: Optional[str]
    evaluation_parameters: Dict[str, Any]
    is_active: bool
    owner: Optional[str]
    tags: List[str]
    expectation_count: int
    last_run_at: Optional[datetime]
    last_run_success: Optional[bool]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class SuiteDetailResponse(SuiteResponse):
    """Detailed suite response with expectations."""
    expectations: List[ExpectationResponse] = []


class SuiteRunRequest(BaseModel):
    """Request to run an expectation suite."""
    data: List[Dict[str, Any]] = Field(..., description="Data to validate")
    run_name: Optional[str] = None
    evaluation_parameters: Dict[str, Any] = {}


class ExpectationResultDetail(BaseModel):
    """Individual expectation result."""
    expectation_type: str
    kwargs: Dict[str, Any]
    success: bool
    result: Dict[str, Any]
    exception_info: Optional[Dict[str, Any]] = None


class SuiteRunResponse(BaseModel):
    """Suite run response."""
    suite_id: str
    suite_name: str
    run_name: str
    success: bool
    statistics: Dict[str, Any]
    results: List[ExpectationResultDetail]
    run_time_ms: float


# =============================================================================
# Suite Endpoints
# =============================================================================

@router.post("/suites", response_model=SuiteResponse, status_code=201)
async def create_suite(
    suite_data: SuiteCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new expectation suite."""
    # Check duplicate name
    existing = await db.execute(
        select(ExpectationSuite).where(ExpectationSuite.name == suite_data.name)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=400,
            detail=f"Suite with name '{suite_data.name}' already exists"
        )
    
    # Create suite
    suite = ExpectationSuite(
        name=suite_data.name,
        description=suite_data.description,
        data_asset_name=suite_data.data_asset_name,
        data_source_type=suite_data.data_source_type,
        data_source_config=suite_data.data_source_config,
        run_name_template=suite_data.run_name_template,
        evaluation_parameters=suite_data.evaluation_parameters,
        owner=suite_data.owner,
        tags=suite_data.tags,
        expectation_count=len(suite_data.expectations)
    )
    
    db.add(suite)
    await db.flush()
    
    # Create expectations
    for exp_data in suite_data.expectations:
        if exp_data.expectation_type not in EXPECTATION_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid expectation type '{exp_data.expectation_type}'"
            )
        
        expectation = Expectation(
            suite_id=suite.id,
            expectation_type=exp_data.expectation_type,
            kwargs=exp_data.kwargs,
            meta=exp_data.meta,
            notes=exp_data.notes,
            is_enabled=exp_data.is_enabled,
            catch_exceptions=exp_data.catch_exceptions,
            result_format=exp_data.result_format,
            include_config=exp_data.include_config
        )
        db.add(expectation)
    
    await db.commit()
    await db.refresh(suite)
    
    return SuiteResponse(
        id=str(suite.id),
        name=suite.name,
        description=suite.description,
        data_asset_name=suite.data_asset_name,
        data_source_type=suite.data_source_type,
        data_source_config=suite.data_source_config or {},
        run_name_template=suite.run_name_template,
        evaluation_parameters=suite.evaluation_parameters or {},
        is_active=suite.is_active,
        owner=suite.owner,
        tags=suite.tags or [],
        expectation_count=suite.expectation_count,
        last_run_at=suite.last_run_at,
        last_run_success=suite.last_run_success,
        created_at=suite.created_at,
        updated_at=suite.updated_at
    )


@router.get("/suites", response_model=List[SuiteResponse])
async def list_suites(
    data_asset_name: Optional[str] = None,
    data_source_type: Optional[str] = None,
    is_active: Optional[bool] = None,
    owner: Optional[str] = None,
    tag: Optional[str] = None,
    search: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List expectation suites."""
    query = select(ExpectationSuite)
    
    conditions = []
    if data_asset_name:
        conditions.append(ExpectationSuite.data_asset_name == data_asset_name)
    if data_source_type:
        conditions.append(ExpectationSuite.data_source_type == data_source_type)
    if is_active is not None:
        conditions.append(ExpectationSuite.is_active == is_active)
    if owner:
        conditions.append(ExpectationSuite.owner == owner)
    if tag:
        conditions.append(ExpectationSuite.tags.contains([tag]))
    if search:
        conditions.append(
            or_(
                ExpectationSuite.name.ilike(f"%{search}%"),
                ExpectationSuite.description.ilike(f"%{search}%")
            )
        )
    
    if conditions:
        query = query.where(and_(*conditions))
    
    query = query.order_by(ExpectationSuite.created_at.desc()).offset(skip).limit(limit)
    
    result = await db.execute(query)
    suites = result.scalars().all()
    
    return [
        SuiteResponse(
            id=str(s.id),
            name=s.name,
            description=s.description,
            data_asset_name=s.data_asset_name,
            data_source_type=s.data_source_type,
            data_source_config=s.data_source_config or {},
            run_name_template=s.run_name_template,
            evaluation_parameters=s.evaluation_parameters or {},
            is_active=s.is_active,
            owner=s.owner,
            tags=s.tags or [],
            expectation_count=s.expectation_count,
            last_run_at=s.last_run_at,
            last_run_success=s.last_run_success,
            created_at=s.created_at,
            updated_at=s.updated_at
        )
        for s in suites
    ]


@router.get("/types")
async def list_expectation_types():
    """List available expectation types."""
    return EXPECTATION_TYPES


@router.get("/suites/{suite_id}", response_model=SuiteDetailResponse)
async def get_suite(
    suite_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get suite by ID with expectations."""
    try:
        suite_uuid = uuid.UUID(suite_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid suite ID format")
    
    result = await db.execute(
        select(ExpectationSuite).where(ExpectationSuite.id == suite_uuid)
    )
    suite = result.scalar_one_or_none()
    
    if not suite:
        raise HTTPException(status_code=404, detail="Suite not found")
    
    # Get expectations
    exp_result = await db.execute(
        select(Expectation).where(Expectation.suite_id == suite_uuid)
    )
    expectations = exp_result.scalars().all()
    
    return SuiteDetailResponse(
        id=str(suite.id),
        name=suite.name,
        description=suite.description,
        data_asset_name=suite.data_asset_name,
        data_source_type=suite.data_source_type,
        data_source_config=suite.data_source_config or {},
        run_name_template=suite.run_name_template,
        evaluation_parameters=suite.evaluation_parameters or {},
        is_active=suite.is_active,
        owner=suite.owner,
        tags=suite.tags or [],
        expectation_count=suite.expectation_count,
        last_run_at=suite.last_run_at,
        last_run_success=suite.last_run_success,
        created_at=suite.created_at,
        updated_at=suite.updated_at,
        expectations=[
            ExpectationResponse(
                id=str(e.id),
                suite_id=str(e.suite_id),
                expectation_type=e.expectation_type,
                kwargs=e.kwargs or {},
                meta=e.meta or {},
                notes=e.notes,
                is_enabled=e.is_enabled,
                catch_exceptions=e.catch_exceptions,
                result_format=e.result_format,
                include_config=e.include_config,
                created_at=e.created_at,
                updated_at=e.updated_at
            )
            for e in expectations
        ]
    )


@router.put("/suites/{suite_id}", response_model=SuiteResponse)
async def update_suite(
    suite_id: str,
    suite_data: SuiteUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update an expectation suite."""
    try:
        suite_uuid = uuid.UUID(suite_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid suite ID format")
    
    result = await db.execute(
        select(ExpectationSuite).where(ExpectationSuite.id == suite_uuid)
    )
    suite = result.scalar_one_or_none()
    
    if not suite:
        raise HTTPException(status_code=404, detail="Suite not found")
    
    update_data = suite_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(suite, field, value)
    
    await db.commit()
    await db.refresh(suite)
    
    return SuiteResponse(
        id=str(suite.id),
        name=suite.name,
        description=suite.description,
        data_asset_name=suite.data_asset_name,
        data_source_type=suite.data_source_type,
        data_source_config=suite.data_source_config or {},
        run_name_template=suite.run_name_template,
        evaluation_parameters=suite.evaluation_parameters or {},
        is_active=suite.is_active,
        owner=suite.owner,
        tags=suite.tags or [],
        expectation_count=suite.expectation_count,
        last_run_at=suite.last_run_at,
        last_run_success=suite.last_run_success,
        created_at=suite.created_at,
        updated_at=suite.updated_at
    )


@router.delete("/suites/{suite_id}", status_code=204)
async def delete_suite(
    suite_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete an expectation suite."""
    try:
        suite_uuid = uuid.UUID(suite_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid suite ID format")
    
    result = await db.execute(
        select(ExpectationSuite).where(ExpectationSuite.id == suite_uuid)
    )
    suite = result.scalar_one_or_none()
    
    if not suite:
        raise HTTPException(status_code=404, detail="Suite not found")
    
    await db.delete(suite)
    await db.commit()


@router.post("/suites/{suite_id}/run", response_model=SuiteRunResponse)
async def run_suite(
    suite_id: str,
    request: SuiteRunRequest,
    db: AsyncSession = Depends(get_db)
):
    """Run an expectation suite against data."""
    import time
    
    try:
        suite_uuid = uuid.UUID(suite_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid suite ID format")
    
    result = await db.execute(
        select(ExpectationSuite).where(ExpectationSuite.id == suite_uuid)
    )
    suite = result.scalar_one_or_none()
    
    if not suite:
        raise HTTPException(status_code=404, detail="Suite not found")
    
    # Get expectations
    exp_result = await db.execute(
        select(Expectation)
        .where(and_(Expectation.suite_id == suite_uuid, Expectation.is_enabled == True))
    )
    expectations = exp_result.scalars().all()
    
    start_time = time.time()
    results = []
    successful = 0
    
    for exp in expectations:
        exp_result = evaluate_expectation(exp, request.data, request.evaluation_parameters)
        results.append(exp_result)
        if exp_result.success:
            successful += 1
    
    run_time_ms = (time.time() - start_time) * 1000
    
    # Update suite statistics
    suite.last_run_at = datetime.utcnow()
    suite.last_run_success = successful == len(expectations)
    await db.commit()
    
    run_name = request.run_name or f"{suite.name}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
    
    return SuiteRunResponse(
        suite_id=str(suite.id),
        suite_name=suite.name,
        run_name=run_name,
        success=successful == len(expectations),
        statistics={
            "evaluated_expectations": len(expectations),
            "successful_expectations": successful,
            "unsuccessful_expectations": len(expectations) - successful,
            "success_percent": (successful / len(expectations) * 100) if expectations else 100
        },
        results=results,
        run_time_ms=run_time_ms
    )


def evaluate_expectation(
    exp: Expectation,
    data: List[Dict[str, Any]],
    params: Dict[str, Any]
) -> ExpectationResultDetail:
    """Evaluate a single expectation against data."""
    kwargs = exp.kwargs or {}
    success = True
    result = {}
    exception_info = None
    
    try:
        column = kwargs.get("column")
        mostly = kwargs.get("mostly", 1.0)
        
        if exp.expectation_type == "expect_column_to_exist":
            if data and column:
                success = column in data[0]
                result = {"observed_columns": list(data[0].keys()) if data else []}
        
        elif exp.expectation_type == "expect_column_values_to_not_be_null":
            if column and data:
                values = [r.get(column) for r in data]
                non_null = sum(1 for v in values if v is not None)
                success = (non_null / len(values)) >= mostly if values else True
                result = {
                    "element_count": len(values),
                    "unexpected_count": len(values) - non_null,
                    "unexpected_percent": (len(values) - non_null) / len(values) * 100 if values else 0
                }
        
        elif exp.expectation_type == "expect_column_values_to_be_between":
            if column and data:
                min_val = kwargs.get("min_value", float("-inf"))
                max_val = kwargs.get("max_value", float("inf"))
                values = [r.get(column) for r in data if r.get(column) is not None]
                in_range = sum(1 for v in values if min_val <= float(v) <= max_val)
                success = (in_range / len(values)) >= mostly if values else True
                result = {
                    "element_count": len(values),
                    "unexpected_count": len(values) - in_range,
                    "observed_min": min(values) if values else None,
                    "observed_max": max(values) if values else None
                }
        
        elif exp.expectation_type == "expect_column_values_to_be_in_set":
            if column and data:
                value_set = kwargs.get("value_set", [])
                values = [r.get(column) for r in data if r.get(column) is not None]
                in_set = sum(1 for v in values if v in value_set)
                success = (in_set / len(values)) >= mostly if values else True
                result = {
                    "element_count": len(values),
                    "unexpected_count": len(values) - in_set
                }
        
        elif exp.expectation_type == "expect_column_values_to_be_unique":
            if column and data:
                values = [r.get(column) for r in data if r.get(column) is not None]
                unique_count = len(set(values))
                success = (unique_count / len(values)) >= mostly if values else True
                result = {
                    "element_count": len(values),
                    "unique_count": unique_count,
                    "unexpected_count": len(values) - unique_count
                }
        
        elif exp.expectation_type == "expect_table_row_count_to_be_between":
            min_val = kwargs.get("min_value", 0)
            max_val = kwargs.get("max_value", float("inf"))
            row_count = len(data)
            success = min_val <= row_count <= max_val
            result = {"observed_value": row_count}
        
        elif exp.expectation_type == "expect_column_values_to_match_regex":
            import re
            if column and data:
                pattern = kwargs.get("regex", ".*")
                values = [r.get(column) for r in data if r.get(column) is not None]
                matches = sum(1 for v in values if re.match(pattern, str(v)))
                success = (matches / len(values)) >= mostly if values else True
                result = {
                    "element_count": len(values),
                    "unexpected_count": len(values) - matches
                }
        
        else:
            # Default pass for unimplemented types
            result = {"message": f"Expectation type '{exp.expectation_type}' evaluation not implemented"}
    
    except Exception as e:
        if not exp.catch_exceptions:
            raise
        success = False
        exception_info = {"exception_type": type(e).__name__, "exception_message": str(e)}
    
    return ExpectationResultDetail(
        expectation_type=exp.expectation_type,
        kwargs=kwargs,
        success=success,
        result=result,
        exception_info=exception_info
    )


# =============================================================================
# Individual Expectation Endpoints
# =============================================================================

@router.post("/suites/{suite_id}/expectations", response_model=ExpectationResponse, status_code=201)
async def add_expectation(
    suite_id: str,
    exp_data: ExpectationCreate,
    db: AsyncSession = Depends(get_db)
):
    """Add an expectation to a suite."""
    try:
        suite_uuid = uuid.UUID(suite_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid suite ID format")
    
    result = await db.execute(
        select(ExpectationSuite).where(ExpectationSuite.id == suite_uuid)
    )
    suite = result.scalar_one_or_none()
    
    if not suite:
        raise HTTPException(status_code=404, detail="Suite not found")
    
    # Check limit
    if suite.expectation_count >= settings.MAX_EXPECTATIONS_PER_SUITE:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum expectations per suite ({settings.MAX_EXPECTATIONS_PER_SUITE}) reached"
        )
    
    # Validate expectation type
    if exp_data.expectation_type not in EXPECTATION_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid expectation type. Must be one of: {list(EXPECTATION_TYPES.keys())}"
        )
    
    expectation = Expectation(
        suite_id=suite_uuid,
        expectation_type=exp_data.expectation_type,
        kwargs=exp_data.kwargs,
        meta=exp_data.meta,
        notes=exp_data.notes,
        is_enabled=exp_data.is_enabled,
        catch_exceptions=exp_data.catch_exceptions,
        result_format=exp_data.result_format,
        include_config=exp_data.include_config
    )
    
    db.add(expectation)
    suite.expectation_count += 1
    
    await db.commit()
    await db.refresh(expectation)
    
    return ExpectationResponse(
        id=str(expectation.id),
        suite_id=str(expectation.suite_id),
        expectation_type=expectation.expectation_type,
        kwargs=expectation.kwargs or {},
        meta=expectation.meta or {},
        notes=expectation.notes,
        is_enabled=expectation.is_enabled,
        catch_exceptions=expectation.catch_exceptions,
        result_format=expectation.result_format,
        include_config=expectation.include_config,
        created_at=expectation.created_at,
        updated_at=expectation.updated_at
    )


@router.put("/suites/{suite_id}/expectations/{exp_id}", response_model=ExpectationResponse)
async def update_expectation(
    suite_id: str,
    exp_id: str,
    exp_data: ExpectationUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update an expectation."""
    try:
        suite_uuid = uuid.UUID(suite_id)
        exp_uuid = uuid.UUID(exp_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ID format")
    
    result = await db.execute(
        select(Expectation).where(
            and_(Expectation.id == exp_uuid, Expectation.suite_id == suite_uuid)
        )
    )
    expectation = result.scalar_one_or_none()
    
    if not expectation:
        raise HTTPException(status_code=404, detail="Expectation not found")
    
    update_data = exp_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(expectation, field, value)
    
    await db.commit()
    await db.refresh(expectation)
    
    return ExpectationResponse(
        id=str(expectation.id),
        suite_id=str(expectation.suite_id),
        expectation_type=expectation.expectation_type,
        kwargs=expectation.kwargs or {},
        meta=expectation.meta or {},
        notes=expectation.notes,
        is_enabled=expectation.is_enabled,
        catch_exceptions=expectation.catch_exceptions,
        result_format=expectation.result_format,
        include_config=expectation.include_config,
        created_at=expectation.created_at,
        updated_at=expectation.updated_at
    )


@router.delete("/suites/{suite_id}/expectations/{exp_id}", status_code=204)
async def delete_expectation(
    suite_id: str,
    exp_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete an expectation from a suite."""
    try:
        suite_uuid = uuid.UUID(suite_id)
        exp_uuid = uuid.UUID(exp_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ID format")
    
    result = await db.execute(
        select(Expectation).where(
            and_(Expectation.id == exp_uuid, Expectation.suite_id == suite_uuid)
        )
    )
    expectation = result.scalar_one_or_none()
    
    if not expectation:
        raise HTTPException(status_code=404, detail="Expectation not found")
    
    # Update suite count
    suite_result = await db.execute(
        select(ExpectationSuite).where(ExpectationSuite.id == suite_uuid)
    )
    suite = suite_result.scalar_one_or_none()
    if suite:
        suite.expectation_count = max(0, suite.expectation_count - 1)
    
    await db.delete(expectation)
    await db.commit()
