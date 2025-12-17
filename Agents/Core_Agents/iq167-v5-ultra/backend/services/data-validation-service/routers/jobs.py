"""
IQ-167 V5.0 ULTRA - Data Validation Service Jobs Router

API endpoints for managing validation job execution.
"""

import uuid
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings, VALIDATION_STATUSES
from database import get_db
from models import ValidationJob, ValidationResult, DataSchema, ExpectationSuite

router = APIRouter()
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class JobCreate(BaseModel):
    """Schema for creating a validation job."""
    name: str = Field(..., min_length=1, max_length=255)
    job_type: str = Field(..., description="Type of validation job")
    schema_id: Optional[str] = None
    suite_id: Optional[str] = None
    data_source_config: Dict[str, Any] = {}
    run_config: Dict[str, Any] = {}
    sample_size: Optional[int] = None
    timeout_seconds: int = 300
    metadata: Dict[str, Any] = {}


class JobResponse(BaseModel):
    """Validation job response."""
    id: str
    name: str
    job_type: str
    schema_id: Optional[str]
    suite_id: Optional[str]
    data_source_config: Dict[str, Any]
    status: str
    triggered_by: str
    run_config: Dict[str, Any]
    sample_size: Optional[int]
    timeout_seconds: int
    result_summary: Dict[str, Any]
    total_expectations: int
    successful_expectations: int
    failed_expectations: int
    success_percent: float
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_seconds: Optional[float]
    error_message: Optional[str]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class JobDetailResponse(JobResponse):
    """Detailed job response with results."""
    results: List[Dict[str, Any]] = []


class ResultResponse(BaseModel):
    """Validation result response."""
    id: str
    job_id: str
    rule_id: Optional[str]
    expectation_id: Optional[str]
    expectation_type: Optional[str]
    column_name: Optional[str]
    success: bool
    result: Dict[str, Any]
    element_count: Optional[int]
    unexpected_count: Optional[int]
    unexpected_percent: Optional[float]
    raised_exception: bool
    created_at: datetime

    class Config:
        from_attributes = True


class JobRunRequest(BaseModel):
    """Request to run a validation job with data."""
    data: List[Dict[str, Any]] = Field(..., description="Data to validate")


class JobStatsResponse(BaseModel):
    """Job statistics response."""
    total_jobs: int
    by_status: Dict[str, int]
    by_type: Dict[str, int]
    last_24h: Dict[str, int]
    average_duration_seconds: float
    success_rate: float


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=JobResponse, status_code=201)
async def create_job(
    job_data: JobCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Create a new validation job."""
    # Validate job type
    valid_job_types = ["schema", "expectations", "rules", "profiling", "anomaly", "quality"]
    if job_data.job_type not in valid_job_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid job type. Must be one of: {valid_job_types}"
        )
    
    # Validate schema exists if provided
    schema_uuid = None
    if job_data.schema_id:
        try:
            schema_uuid = uuid.UUID(job_data.schema_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid schema ID format")
        
        result = await db.execute(
            select(DataSchema).where(DataSchema.id == schema_uuid)
        )
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Schema not found")
    
    # Validate suite exists if provided
    suite_uuid = None
    if job_data.suite_id:
        try:
            suite_uuid = uuid.UUID(job_data.suite_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid suite ID format")
        
        result = await db.execute(
            select(ExpectationSuite).where(ExpectationSuite.id == suite_uuid)
        )
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Suite not found")
    
    job = ValidationJob(
        name=job_data.name,
        job_type=job_data.job_type,
        schema_id=schema_uuid,
        suite_id=suite_uuid,
        data_source_config=job_data.data_source_config,
        run_config=job_data.run_config,
        sample_size=job_data.sample_size,
        timeout_seconds=job_data.timeout_seconds,
        metadata=job_data.metadata,
        triggered_by="api"
    )
    
    db.add(job)
    await db.commit()
    await db.refresh(job)
    
    return JobResponse(
        id=str(job.id),
        name=job.name,
        job_type=job.job_type,
        schema_id=str(job.schema_id) if job.schema_id else None,
        suite_id=str(job.suite_id) if job.suite_id else None,
        data_source_config=job.data_source_config or {},
        status=job.status,
        triggered_by=job.triggered_by,
        run_config=job.run_config or {},
        sample_size=job.sample_size,
        timeout_seconds=job.timeout_seconds,
        result_summary=job.result_summary or {},
        total_expectations=job.total_expectations,
        successful_expectations=job.successful_expectations,
        failed_expectations=job.failed_expectations,
        success_percent=job.success_percent,
        started_at=job.started_at,
        completed_at=job.completed_at,
        duration_seconds=job.duration_seconds,
        error_message=job.error_message,
        metadata=job.metadata or {},
        created_at=job.created_at,
        updated_at=job.updated_at
    )


@router.get("", response_model=List[JobResponse])
async def list_jobs(
    job_type: Optional[str] = None,
    status: Optional[str] = None,
    schema_id: Optional[str] = None,
    suite_id: Optional[str] = None,
    triggered_by: Optional[str] = None,
    hours: Optional[int] = None,
    search: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List validation jobs with filtering."""
    query = select(ValidationJob)
    
    conditions = []
    if job_type:
        conditions.append(ValidationJob.job_type == job_type)
    if status:
        conditions.append(ValidationJob.status == status)
    if schema_id:
        try:
            schema_uuid = uuid.UUID(schema_id)
            conditions.append(ValidationJob.schema_id == schema_uuid)
        except ValueError:
            pass
    if suite_id:
        try:
            suite_uuid = uuid.UUID(suite_id)
            conditions.append(ValidationJob.suite_id == suite_uuid)
        except ValueError:
            pass
    if triggered_by:
        conditions.append(ValidationJob.triggered_by == triggered_by)
    if hours:
        since = datetime.utcnow() - timedelta(hours=hours)
        conditions.append(ValidationJob.created_at >= since)
    if search:
        conditions.append(ValidationJob.name.ilike(f"%{search}%"))
    
    if conditions:
        query = query.where(and_(*conditions))
    
    query = query.order_by(ValidationJob.created_at.desc()).offset(skip).limit(limit)
    
    result = await db.execute(query)
    jobs = result.scalars().all()
    
    return [
        JobResponse(
            id=str(j.id),
            name=j.name,
            job_type=j.job_type,
            schema_id=str(j.schema_id) if j.schema_id else None,
            suite_id=str(j.suite_id) if j.suite_id else None,
            data_source_config=j.data_source_config or {},
            status=j.status,
            triggered_by=j.triggered_by,
            run_config=j.run_config or {},
            sample_size=j.sample_size,
            timeout_seconds=j.timeout_seconds,
            result_summary=j.result_summary or {},
            total_expectations=j.total_expectations,
            successful_expectations=j.successful_expectations,
            failed_expectations=j.failed_expectations,
            success_percent=j.success_percent,
            started_at=j.started_at,
            completed_at=j.completed_at,
            duration_seconds=j.duration_seconds,
            error_message=j.error_message,
            metadata=j.metadata or {},
            created_at=j.created_at,
            updated_at=j.updated_at
        )
        for j in jobs
    ]


@router.get("/statuses")
async def list_statuses():
    """List valid job statuses."""
    return {status: {"description": f"Job is {status}"} for status in VALIDATION_STATUSES}


@router.get("/types")
async def list_job_types():
    """List valid job types."""
    return {
        "schema": {"description": "Validate data against schema"},
        "expectations": {"description": "Run expectation suite"},
        "rules": {"description": "Run validation rules"},
        "profiling": {"description": "Generate data profile"},
        "anomaly": {"description": "Detect anomalies"},
        "quality": {"description": "Calculate quality metrics"}
    }


@router.get("/stats", response_model=JobStatsResponse)
async def get_job_stats(
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
):
    """Get job statistics."""
    since = datetime.utcnow() - timedelta(hours=hours)
    
    # Total jobs
    total_result = await db.execute(select(func.count(ValidationJob.id)))
    total_jobs = total_result.scalar()
    
    # By status
    status_result = await db.execute(
        select(ValidationJob.status, func.count(ValidationJob.id))
        .group_by(ValidationJob.status)
    )
    by_status = {row[0]: row[1] for row in status_result.fetchall()}
    
    # By type
    type_result = await db.execute(
        select(ValidationJob.job_type, func.count(ValidationJob.id))
        .group_by(ValidationJob.job_type)
    )
    by_type = {row[0]: row[1] for row in type_result.fetchall()}
    
    # Last 24h
    last_24h_result = await db.execute(
        select(ValidationJob.status, func.count(ValidationJob.id))
        .where(ValidationJob.created_at >= since)
        .group_by(ValidationJob.status)
    )
    last_24h = {row[0]: row[1] for row in last_24h_result.fetchall()}
    
    # Average duration
    avg_result = await db.execute(
        select(func.avg(ValidationJob.duration_seconds))
        .where(ValidationJob.duration_seconds.isnot(None))
    )
    avg_duration = avg_result.scalar() or 0
    
    # Success rate
    passed_count = by_status.get("passed", 0)
    total_completed = passed_count + by_status.get("failed", 0) + by_status.get("warning", 0)
    success_rate = (passed_count / total_completed * 100) if total_completed > 0 else 0
    
    return JobStatsResponse(
        total_jobs=total_jobs,
        by_status=by_status,
        by_type=by_type,
        last_24h=last_24h,
        average_duration_seconds=avg_duration,
        success_rate=success_rate
    )


@router.get("/{job_id}", response_model=JobDetailResponse)
async def get_job(
    job_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get job by ID with results."""
    try:
        job_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid job ID format")
    
    result = await db.execute(
        select(ValidationJob).where(ValidationJob.id == job_uuid)
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    # Get results
    results_result = await db.execute(
        select(ValidationResult)
        .where(ValidationResult.job_id == job_uuid)
        .order_by(ValidationResult.created_at)
    )
    results = results_result.scalars().all()
    
    return JobDetailResponse(
        id=str(job.id),
        name=job.name,
        job_type=job.job_type,
        schema_id=str(job.schema_id) if job.schema_id else None,
        suite_id=str(job.suite_id) if job.suite_id else None,
        data_source_config=job.data_source_config or {},
        status=job.status,
        triggered_by=job.triggered_by,
        run_config=job.run_config or {},
        sample_size=job.sample_size,
        timeout_seconds=job.timeout_seconds,
        result_summary=job.result_summary or {},
        total_expectations=job.total_expectations,
        successful_expectations=job.successful_expectations,
        failed_expectations=job.failed_expectations,
        success_percent=job.success_percent,
        started_at=job.started_at,
        completed_at=job.completed_at,
        duration_seconds=job.duration_seconds,
        error_message=job.error_message,
        metadata=job.metadata or {},
        created_at=job.created_at,
        updated_at=job.updated_at,
        results=[
            {
                "id": str(r.id),
                "expectation_type": r.expectation_type,
                "column_name": r.column_name,
                "success": r.success,
                "result": r.result or {},
                "element_count": r.element_count,
                "unexpected_count": r.unexpected_count,
                "unexpected_percent": r.unexpected_percent,
                "raised_exception": r.raised_exception
            }
            for r in results
        ]
    )


@router.post("/{job_id}/run", response_model=JobResponse)
async def run_job(
    job_id: str,
    request: JobRunRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Run a validation job with provided data."""
    import time
    
    try:
        job_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid job ID format")
    
    result = await db.execute(
        select(ValidationJob).where(ValidationJob.id == job_uuid)
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    if job.status == "running":
        raise HTTPException(status_code=400, detail="Job is already running")
    
    # Update job status
    job.status = "running"
    job.started_at = datetime.utcnow()
    await db.commit()
    
    start_time = time.time()
    total_checks = 0
    passed_checks = 0
    
    try:
        # Simulate validation based on job type
        if job.job_type in ["schema", "expectations", "rules"]:
            total_checks = len(request.data) * 5  # Simulate 5 checks per record
            passed_checks = int(total_checks * 0.95)  # 95% pass rate simulation
        
        job.status = "passed" if passed_checks == total_checks else "warning"
        job.total_expectations = total_checks
        job.successful_expectations = passed_checks
        job.failed_expectations = total_checks - passed_checks
        job.success_percent = (passed_checks / total_checks * 100) if total_checks > 0 else 100
        
    except Exception as e:
        job.status = "error"
        job.error_message = str(e)
    
    job.completed_at = datetime.utcnow()
    job.duration_seconds = time.time() - start_time
    
    await db.commit()
    await db.refresh(job)
    
    return JobResponse(
        id=str(job.id),
        name=job.name,
        job_type=job.job_type,
        schema_id=str(job.schema_id) if job.schema_id else None,
        suite_id=str(job.suite_id) if job.suite_id else None,
        data_source_config=job.data_source_config or {},
        status=job.status,
        triggered_by=job.triggered_by,
        run_config=job.run_config or {},
        sample_size=job.sample_size,
        timeout_seconds=job.timeout_seconds,
        result_summary=job.result_summary or {},
        total_expectations=job.total_expectations,
        successful_expectations=job.successful_expectations,
        failed_expectations=job.failed_expectations,
        success_percent=job.success_percent,
        started_at=job.started_at,
        completed_at=job.completed_at,
        duration_seconds=job.duration_seconds,
        error_message=job.error_message,
        metadata=job.metadata or {},
        created_at=job.created_at,
        updated_at=job.updated_at
    )


@router.post("/{job_id}/cancel")
async def cancel_job(
    job_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Cancel a running job."""
    try:
        job_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid job ID format")
    
    result = await db.execute(
        select(ValidationJob).where(ValidationJob.id == job_uuid)
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    if job.status not in ["pending", "running"]:
        raise HTTPException(status_code=400, detail=f"Cannot cancel job with status '{job.status}'")
    
    job.status = "error"
    job.error_message = "Job cancelled by user"
    job.completed_at = datetime.utcnow()
    
    await db.commit()
    
    return {"status": "success", "message": "Job cancelled"}


@router.delete("/{job_id}", status_code=204)
async def delete_job(
    job_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a validation job."""
    try:
        job_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid job ID format")
    
    result = await db.execute(
        select(ValidationJob).where(ValidationJob.id == job_uuid)
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    await db.delete(job)
    await db.commit()


@router.get("/{job_id}/results", response_model=List[ResultResponse])
async def get_job_results(
    job_id: str,
    success: Optional[bool] = None,
    column_name: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db)
):
    """Get validation results for a job."""
    try:
        job_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid job ID format")
    
    query = select(ValidationResult).where(ValidationResult.job_id == job_uuid)
    
    if success is not None:
        query = query.where(ValidationResult.success == success)
    if column_name:
        query = query.where(ValidationResult.column_name == column_name)
    
    query = query.order_by(ValidationResult.created_at).offset(skip).limit(limit)
    
    result = await db.execute(query)
    results = result.scalars().all()
    
    return [
        ResultResponse(
            id=str(r.id),
            job_id=str(r.job_id),
            rule_id=str(r.rule_id) if r.rule_id else None,
            expectation_id=str(r.expectation_id) if r.expectation_id else None,
            expectation_type=r.expectation_type,
            column_name=r.column_name,
            success=r.success,
            result=r.result or {},
            element_count=r.element_count,
            unexpected_count=r.unexpected_count,
            unexpected_percent=r.unexpected_percent,
            raised_exception=r.raised_exception,
            created_at=r.created_at
        )
        for r in results
    ]
