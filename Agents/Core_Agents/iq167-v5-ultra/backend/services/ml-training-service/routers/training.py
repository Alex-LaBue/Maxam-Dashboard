"""
IQ-167 V5.0 ULTRA - ML Training Service Training Router
API endpoints for training job management.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db_session
from models import JobStatus, JobType, ModelFramework
from services.training_service import get_training_service

router = APIRouter()


# ============================================================
# Request/Response Models
# ============================================================

class TrainingJobCreate(BaseModel):
    """Request to create a training job."""
    job_name: str = Field(..., min_length=1, max_length=200)
    framework: ModelFramework
    entry_point: str = Field(..., min_length=1, max_length=500)
    run_id: Optional[UUID] = None
    job_type: JobType = JobType.TRAINING
    arguments: Dict[str, Any] = Field(default_factory=dict)
    environment: Dict[str, str] = Field(default_factory=dict)
    cpu_limit: Optional[float] = Field(None, ge=0.1, le=32.0)
    memory_limit_gb: Optional[float] = Field(None, ge=0.5, le=128.0)
    gpu_count: int = Field(0, ge=0, le=8)
    gpu_type: Optional[str] = None
    timeout_seconds: Optional[int] = Field(None, ge=60, le=604800)
    is_distributed: bool = False
    num_workers: int = Field(1, ge=1, le=32)
    hpo_config: Optional[Dict[str, Any]] = None


class TrainingJobResponse(BaseModel):
    """Training job response."""
    id: UUID
    job_name: str
    job_type: str
    status: str
    framework: str
    entry_point: str
    run_id: Optional[UUID]
    progress: float
    current_epoch: Optional[int]
    total_epochs: Optional[int]
    current_step: Optional[int]
    total_steps: Optional[int]
    cpu_limit: float
    memory_limit_gb: float
    gpu_count: int
    error_message: Optional[str]
    created_at: datetime
    started_at: Optional[datetime]
    ended_at: Optional[datetime]
    
    class Config:
        from_attributes = True


class TrainingJobProgress(BaseModel):
    """Progress update for training job."""
    progress: float = Field(..., ge=0, le=100)
    current_epoch: Optional[int] = None
    total_epochs: Optional[int] = None
    current_step: Optional[int] = None
    total_steps: Optional[int] = None
    metrics: Optional[Dict[str, float]] = None


class JobListResponse(BaseModel):
    """Paginated job list response."""
    jobs: List[TrainingJobResponse]
    total: int
    limit: int
    offset: int


# ============================================================
# Endpoints
# ============================================================

@router.post("", response_model=TrainingJobResponse)
async def create_training_job(
    request: TrainingJobCreate,
    db: AsyncSession = Depends(get_db_session)
):
    """Create a new training job."""
    service = get_training_service(db)
    
    try:
        job = await service.create_training_job(
            job_name=request.job_name,
            framework=request.framework,
            entry_point=request.entry_point,
            run_id=request.run_id,
            job_type=request.job_type,
            arguments=request.arguments,
            environment=request.environment,
            cpu_limit=request.cpu_limit,
            memory_limit_gb=request.memory_limit_gb,
            gpu_count=request.gpu_count,
            gpu_type=request.gpu_type,
            timeout_seconds=request.timeout_seconds,
            is_distributed=request.is_distributed,
            num_workers=request.num_workers,
            hpo_config=request.hpo_config
        )
        
        return TrainingJobResponse(
            id=job.id,
            job_name=job.job_name,
            job_type=job.job_type.value,
            status=job.status.value,
            framework=job.framework.value,
            entry_point=job.entry_point,
            run_id=job.run_id,
            progress=job.progress or 0,
            current_epoch=job.current_epoch,
            total_epochs=job.total_epochs,
            current_step=job.current_step,
            total_steps=job.total_steps,
            cpu_limit=job.cpu_limit,
            memory_limit_gb=job.memory_limit_gb,
            gpu_count=job.gpu_count,
            error_message=job.error_message,
            created_at=job.created_at,
            started_at=job.started_at,
            ended_at=job.ended_at
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("", response_model=JobListResponse)
async def list_training_jobs(
    status: Optional[JobStatus] = None,
    job_type: Optional[JobType] = None,
    run_id: Optional[UUID] = None,
    framework: Optional[ModelFramework] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session)
):
    """List training jobs with filters."""
    service = get_training_service(db)
    
    jobs, total = await service.list_jobs(
        status=status,
        job_type=job_type,
        run_id=run_id,
        framework=framework,
        limit=limit,
        offset=offset
    )
    
    return JobListResponse(
        jobs=[
            TrainingJobResponse(
                id=job.id,
                job_name=job.job_name,
                job_type=job.job_type.value,
                status=job.status.value,
                framework=job.framework.value if job.framework else "unknown",
                entry_point=job.entry_point,
                run_id=job.run_id,
                progress=job.progress or 0,
                current_epoch=job.current_epoch,
                total_epochs=job.total_epochs,
                current_step=job.current_step,
                total_steps=job.total_steps,
                cpu_limit=job.cpu_limit,
                memory_limit_gb=job.memory_limit_gb,
                gpu_count=job.gpu_count,
                error_message=job.error_message,
                created_at=job.created_at,
                started_at=job.started_at,
                ended_at=job.ended_at
            )
            for job in jobs
        ],
        total=total,
        limit=limit,
        offset=offset
    )


@router.get("/{job_id}", response_model=TrainingJobResponse)
async def get_training_job(
    job_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get training job by ID."""
    service = get_training_service(db)
    job = await service.get_job(job_id)
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return TrainingJobResponse(
        id=job.id,
        job_name=job.job_name,
        job_type=job.job_type.value,
        status=job.status.value,
        framework=job.framework.value if job.framework else "unknown",
        entry_point=job.entry_point,
        run_id=job.run_id,
        progress=job.progress or 0,
        current_epoch=job.current_epoch,
        total_epochs=job.total_epochs,
        current_step=job.current_step,
        total_steps=job.total_steps,
        cpu_limit=job.cpu_limit,
        memory_limit_gb=job.memory_limit_gb,
        gpu_count=job.gpu_count,
        error_message=job.error_message,
        created_at=job.created_at,
        started_at=job.started_at,
        ended_at=job.ended_at
    )


@router.post("/{job_id}/start", response_model=TrainingJobResponse)
async def start_training_job(
    job_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Start a pending training job."""
    service = get_training_service(db)
    
    try:
        job = await service.start_job(job_id)
        return TrainingJobResponse(
            id=job.id,
            job_name=job.job_name,
            job_type=job.job_type.value,
            status=job.status.value,
            framework=job.framework.value if job.framework else "unknown",
            entry_point=job.entry_point,
            run_id=job.run_id,
            progress=job.progress or 0,
            current_epoch=job.current_epoch,
            total_epochs=job.total_epochs,
            current_step=job.current_step,
            total_steps=job.total_steps,
            cpu_limit=job.cpu_limit,
            memory_limit_gb=job.memory_limit_gb,
            gpu_count=job.gpu_count,
            error_message=job.error_message,
            created_at=job.created_at,
            started_at=job.started_at,
            ended_at=job.ended_at
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{job_id}/progress")
async def update_job_progress(
    job_id: UUID,
    progress: TrainingJobProgress,
    db: AsyncSession = Depends(get_db_session)
):
    """Update training job progress."""
    service = get_training_service(db)
    
    try:
        await service.update_job_progress(
            job_id=job_id,
            progress=progress.progress,
            current_epoch=progress.current_epoch,
            total_epochs=progress.total_epochs,
            current_step=progress.current_step,
            total_steps=progress.total_steps,
            metrics=progress.metrics
        )
        return {"status": "updated"}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/{job_id}/progress")
async def get_job_progress(
    job_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get training job progress."""
    service = get_training_service(db)
    progress = await service.get_job_progress(job_id)
    
    if not progress:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return progress


@router.post("/{job_id}/cancel")
async def cancel_training_job(
    job_id: UUID,
    reason: Optional[str] = None,
    db: AsyncSession = Depends(get_db_session)
):
    """Cancel a running training job."""
    service = get_training_service(db)
    
    try:
        job = await service.cancel_job(job_id, reason)
        return {"status": "cancelled", "job_id": str(job.id)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{job_id}/resources")
async def get_job_resources(
    job_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get resource usage for a job."""
    service = get_training_service(db)
    resources = await service.get_resource_usage(job_id)
    
    if not resources:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return resources


@router.get("/{job_id}/estimated-completion")
async def get_estimated_completion(
    job_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get estimated completion time for a job."""
    service = get_training_service(db)
    estimated = await service.estimate_completion_time(job_id)
    
    if not estimated:
        return {"estimated_completion": None, "message": "Cannot estimate"}
    
    return {"estimated_completion": estimated.isoformat()}


@router.get("/stats/active")
async def get_active_jobs_count(
    db: AsyncSession = Depends(get_db_session)
):
    """Get count of active training jobs."""
    service = get_training_service(db)
    count = await service.get_active_job_count()
    return {"active_jobs": count}
