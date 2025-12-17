"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Runs Router - Run management endpoints.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_, update

from database import get_db
from models import Experiment, Run, Project
from config import settings, RUN_STATUSES
from redis_client import redis_client

router = APIRouter(prefix="/runs", tags=["Runs"])


# ================================================================
# Request/Response Schemas
# ================================================================

class RunCreate(BaseModel):
    """Run creation request."""
    experiment_id: UUID
    run_name: Optional[str] = None
    source_type: Optional[str] = None
    source_name: Optional[str] = None
    source_version: Optional[str] = None
    entry_point: Optional[str] = None
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    git_commit: Optional[str] = None
    git_branch: Optional[str] = None
    git_repo_url: Optional[str] = None
    python_version: Optional[str] = None
    platform: Optional[str] = None
    hostname: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    notes: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    parent_run_id: Optional[UUID] = None


class RunUpdate(BaseModel):
    """Run update request."""
    run_name: Optional[str] = None
    tags: Optional[List[str]] = None
    notes: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class RunEndRequest(BaseModel):
    """Run end request."""
    status: str = Field(default="completed")
    error_message: Optional[str] = None
    error_traceback: Optional[str] = None


class RunResponse(BaseModel):
    """Run response."""
    id: UUID
    experiment_id: UUID
    run_name: Optional[str]
    run_number: Optional[int]
    status: str
    start_time: Optional[datetime]
    end_time: Optional[datetime]
    duration_seconds: Optional[float]
    source_type: Optional[str]
    source_name: Optional[str]
    user_id: Optional[str]
    user_name: Optional[str]
    git_commit: Optional[str]
    git_branch: Optional[str]
    tags: List[str]
    notes: Optional[str]
    metadata: Dict[str, Any]
    error_message: Optional[str]
    parent_run_id: Optional[UUID]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class RunDetailResponse(RunResponse):
    """Detailed run response with parameters and metrics."""
    parameters: Dict[str, Any] = Field(default_factory=dict)
    metrics: Dict[str, float] = Field(default_factory=dict)
    artifact_count: int = 0


# ================================================================
# Endpoints
# ================================================================

@router.post("", response_model=RunResponse, status_code=201)
async def create_run(
    data: RunCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new run."""
    # Verify experiment exists
    exp_result = await db.execute(
        select(Experiment).where(Experiment.id == data.experiment_id)
    )
    experiment = exp_result.scalar_one_or_none()
    
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")
    
    # Check run limit
    if experiment.run_count >= settings.MAX_RUNS_PER_EXPERIMENT:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum runs ({settings.MAX_RUNS_PER_EXPERIMENT}) reached"
        )
    
    # Generate run number
    run_number = experiment.run_count + 1
    run_name = data.run_name or f"run-{run_number}"
    
    run = Run(
        id=uuid4(),
        experiment_id=data.experiment_id,
        run_name=run_name,
        run_number=run_number,
        status="scheduled",
        source_type=data.source_type,
        source_name=data.source_name,
        source_version=data.source_version,
        entry_point=data.entry_point,
        user_id=data.user_id,
        user_name=data.user_name,
        git_commit=data.git_commit,
        git_branch=data.git_branch,
        git_repo_url=data.git_repo_url,
        python_version=data.python_version,
        platform=data.platform,
        hostname=data.hostname,
        tags=data.tags,
        notes=data.notes,
        metadata=data.metadata,
        parent_run_id=data.parent_run_id,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(run)
    
    # Update experiment
    experiment.run_count = run_number
    experiment.updated_at = datetime.utcnow()
    
    # Update project
    await db.execute(
        update(Project)
        .where(Project.id == experiment.project_id)
        .values(run_count=Project.run_count + 1, updated_at=datetime.utcnow())
    )
    
    await db.commit()
    await db.refresh(run)
    
    return RunResponse(
        id=run.id,
        experiment_id=run.experiment_id,
        run_name=run.run_name,
        run_number=run.run_number,
        status=run.status,
        start_time=run.start_time,
        end_time=run.end_time,
        duration_seconds=run.duration_seconds,
        source_type=run.source_type,
        source_name=run.source_name,
        user_id=run.user_id,
        user_name=run.user_name,
        git_commit=run.git_commit,
        git_branch=run.git_branch,
        tags=run.tags or [],
        notes=run.notes,
        metadata=run.metadata or {},
        error_message=run.error_message,
        parent_run_id=run.parent_run_id,
        created_at=run.created_at,
        updated_at=run.updated_at
    )


@router.get("", response_model=List[RunResponse])
async def list_runs(
    experiment_id: Optional[UUID] = Query(None),
    status: Optional[str] = Query(None),
    user_id: Optional[str] = Query(None),
    git_commit: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    hours: Optional[int] = Query(None, ge=1, le=720),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List runs with filters."""
    query = select(Run)
    
    if experiment_id:
        query = query.where(Run.experiment_id == experiment_id)
    if status:
        query = query.where(Run.status == status)
    if user_id:
        query = query.where(Run.user_id == user_id)
    if git_commit:
        query = query.where(Run.git_commit == git_commit)
    if search:
        query = query.where(
            or_(
                Run.run_name.ilike(f"%{search}%"),
                Run.notes.ilike(f"%{search}%")
            )
        )
    if hours:
        cutoff = datetime.utcnow() - timedelta(hours=hours)
        query = query.where(Run.created_at >= cutoff)
    
    query = query.order_by(Run.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    runs = result.scalars().all()
    
    return [
        RunResponse(
            id=r.id,
            experiment_id=r.experiment_id,
            run_name=r.run_name,
            run_number=r.run_number,
            status=r.status,
            start_time=r.start_time,
            end_time=r.end_time,
            duration_seconds=r.duration_seconds,
            source_type=r.source_type,
            source_name=r.source_name,
            user_id=r.user_id,
            user_name=r.user_name,
            git_commit=r.git_commit,
            git_branch=r.git_branch,
            tags=r.tags or [],
            notes=r.notes,
            metadata=r.metadata or {},
            error_message=r.error_message,
            parent_run_id=r.parent_run_id,
            created_at=r.created_at,
            updated_at=r.updated_at
        )
        for r in runs
    ]


@router.get("/active")
async def list_active_runs(
    db: AsyncSession = Depends(get_db)
):
    """List currently active runs."""
    active_runs = await redis_client.get_active_runs()
    
    return {
        "count": len(active_runs),
        "runs": active_runs
    }


@router.get("/statuses")
async def list_run_statuses():
    """List valid run statuses."""
    return {"statuses": RUN_STATUSES}


@router.get("/{run_id}", response_model=RunDetailResponse)
async def get_run(
    run_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get run with details."""
    result = await db.execute(
        select(Run).where(Run.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    # Get parameters
    params = {p.key: p.value for p in run.parameters}
    
    # Get latest metrics
    latest_metrics = await redis_client.get_latest_metrics(run_id)
    
    # Count artifacts
    artifact_count = len(run.artifacts)
    
    return RunDetailResponse(
        id=run.id,
        experiment_id=run.experiment_id,
        run_name=run.run_name,
        run_number=run.run_number,
        status=run.status,
        start_time=run.start_time,
        end_time=run.end_time,
        duration_seconds=run.duration_seconds,
        source_type=run.source_type,
        source_name=run.source_name,
        user_id=run.user_id,
        user_name=run.user_name,
        git_commit=run.git_commit,
        git_branch=run.git_branch,
        tags=run.tags or [],
        notes=run.notes,
        metadata=run.metadata or {},
        error_message=run.error_message,
        parent_run_id=run.parent_run_id,
        created_at=run.created_at,
        updated_at=run.updated_at,
        parameters=params,
        metrics=latest_metrics,
        artifact_count=artifact_count
    )


@router.put("/{run_id}", response_model=RunResponse)
async def update_run(
    run_id: UUID = Path(...),
    data: RunUpdate = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Update run metadata."""
    result = await db.execute(
        select(Run).where(Run.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(run, key, value)
    
    run.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(run)
    
    return RunResponse(
        id=run.id,
        experiment_id=run.experiment_id,
        run_name=run.run_name,
        run_number=run.run_number,
        status=run.status,
        start_time=run.start_time,
        end_time=run.end_time,
        duration_seconds=run.duration_seconds,
        source_type=run.source_type,
        source_name=run.source_name,
        user_id=run.user_id,
        user_name=run.user_name,
        git_commit=run.git_commit,
        git_branch=run.git_branch,
        tags=run.tags or [],
        notes=run.notes,
        metadata=run.metadata or {},
        error_message=run.error_message,
        parent_run_id=run.parent_run_id,
        created_at=run.created_at,
        updated_at=run.updated_at
    )


@router.delete("/{run_id}")
async def delete_run(
    run_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Delete a run."""
    result = await db.execute(
        select(Run).where(Run.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    if run.status == "running":
        raise HTTPException(
            status_code=400,
            detail="Cannot delete running run. End it first."
        )
    
    await db.delete(run)
    await db.commit()
    
    return {"message": f"Run {run_id} deleted"}


@router.post("/{run_id}/start")
async def start_run(
    run_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Start a run."""
    result = await db.execute(
        select(Run).where(Run.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    if run.status not in ["scheduled"]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot start run in status: {run.status}"
        )
    
    run.status = "running"
    run.start_time = datetime.utcnow()
    run.updated_at = datetime.utcnow()
    
    await db.commit()
    
    # Track in Redis
    await redis_client.set_active_run(run_id, run.experiment_id)
    await redis_client.set_run_status(run_id, "running")
    
    return {"run_id": str(run_id), "status": "running", "start_time": run.start_time.isoformat()}


@router.post("/{run_id}/end")
async def end_run(
    run_id: UUID = Path(...),
    data: RunEndRequest = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """End a run."""
    result = await db.execute(
        select(Run).where(Run.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    if data.status not in ["completed", "failed", "killed", "timeout"]:
        raise HTTPException(status_code=400, detail=f"Invalid end status: {data.status}")
    
    run.status = data.status
    run.end_time = datetime.utcnow()
    
    if run.start_time:
        run.duration_seconds = (run.end_time - run.start_time).total_seconds()
    
    if data.error_message:
        run.error_message = data.error_message
    if data.error_traceback:
        run.error_traceback = data.error_traceback
    
    run.updated_at = datetime.utcnow()
    
    await db.commit()
    
    # Remove from active runs
    await redis_client.remove_active_run(run_id)
    await redis_client.set_run_status(run_id, data.status)
    
    # Update experiment completed count if successful
    if data.status == "completed":
        await db.execute(
            update(Experiment)
            .where(Experiment.id == run.experiment_id)
            .values(completed_runs=Experiment.completed_runs + 1, updated_at=datetime.utcnow())
        )
        await db.commit()
    
    return {
        "run_id": str(run_id),
        "status": data.status,
        "end_time": run.end_time.isoformat(),
        "duration_seconds": run.duration_seconds
    }


@router.post("/{run_id}/resume")
async def resume_run(
    run_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Resume a failed or killed run."""
    result = await db.execute(
        select(Run).where(Run.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    if run.status not in ["failed", "killed"]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot resume run in status: {run.status}"
        )
    
    run.status = "running"
    run.error_message = None
    run.error_traceback = None
    run.updated_at = datetime.utcnow()
    
    await db.commit()
    
    # Track in Redis
    await redis_client.set_active_run(run_id, run.experiment_id)
    await redis_client.set_run_status(run_id, "running")
    
    return {"run_id": str(run_id), "status": "running"}


@router.get("/{run_id}/status")
async def get_run_status(
    run_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get run status."""
    # Check Redis first
    status = await redis_client.get_run_status(run_id)
    if status:
        return status
    
    # Fall back to database
    result = await db.execute(
        select(Run.status, Run.start_time, Run.end_time, Run.duration_seconds)
        .where(Run.id == run_id)
    )
    row = result.one_or_none()
    
    if not row:
        raise HTTPException(status_code=404, detail="Run not found")
    
    return {
        "status": row[0],
        "start_time": row[1].isoformat() if row[1] else None,
        "end_time": row[2].isoformat() if row[2] else None,
        "duration_seconds": row[3]
    }


@router.get("/{run_id}/children", response_model=List[RunResponse])
async def get_child_runs(
    run_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get child runs of a parent run."""
    result = await db.execute(
        select(Run)
        .where(Run.parent_run_id == run_id)
        .order_by(Run.created_at)
    )
    runs = result.scalars().all()
    
    return [
        RunResponse(
            id=r.id,
            experiment_id=r.experiment_id,
            run_name=r.run_name,
            run_number=r.run_number,
            status=r.status,
            start_time=r.start_time,
            end_time=r.end_time,
            duration_seconds=r.duration_seconds,
            source_type=r.source_type,
            source_name=r.source_name,
            user_id=r.user_id,
            user_name=r.user_name,
            git_commit=r.git_commit,
            git_branch=r.git_branch,
            tags=r.tags or [],
            notes=r.notes,
            metadata=r.metadata or {},
            error_message=r.error_message,
            parent_run_id=r.parent_run_id,
            created_at=r.created_at,
            updated_at=r.updated_at
        )
        for r in runs
    ]
