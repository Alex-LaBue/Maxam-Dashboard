"""
IQ-167 V5.0 ULTRA - Workflow Orchestration Service Runs Router

Workflow execution (run) management endpoints.
"""

import uuid
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy import select, func, and_, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings, WORKFLOW_STATUSES, TASK_STATUSES, PRIORITY_LEVELS
from models import WorkflowDefinition, WorkflowRun, TaskRun, TaskDefinition

router = APIRouter(prefix="/runs", tags=["Workflow Runs"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class WorkflowRunCreate(BaseModel):
    """Create a workflow run."""
    workflow_id: str
    params: Dict[str, Any] = Field(default_factory=dict)
    priority: str = Field(default="medium")
    trigger_type: str = Field(default="api")
    triggered_by: Optional[str] = None
    run_key: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    context: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class WorkflowRunResponse(BaseModel):
    """Workflow run response."""
    id: str
    definition_id: Optional[str]
    run_number: int
    run_key: Optional[str]
    workflow_name: str
    workflow_version: Optional[str]
    status: str
    trigger_type: str
    triggered_by: Optional[str]
    params: Dict[str, Any]
    priority: str
    scheduled_at: Optional[datetime]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_seconds: Optional[float]
    total_tasks: int
    completed_tasks: int
    failed_tasks: int
    skipped_tasks: int
    error_message: Optional[str]
    attempt_number: int
    max_attempts: int
    tags: List[str]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class TaskRunResponse(BaseModel):
    """Task run response."""
    id: str
    workflow_run_id: str
    task_name: str
    task_type: str
    executor_type: str
    status: str
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_seconds: Optional[float]
    attempt_number: int
    error_message: Optional[str]
    metrics: Dict[str, Any]

    class Config:
        from_attributes = True


# =============================================================================
# Helper Functions
# =============================================================================

async def get_next_run_number(db: AsyncSession, workflow_id: str) -> int:
    """Get the next run number for a workflow."""
    result = await db.execute(
        select(func.max(WorkflowRun.run_number)).where(
            WorkflowRun.definition_id == workflow_id
        )
    )
    max_num = result.scalar()
    return (max_num or 0) + 1


async def create_task_runs(
    db: AsyncSession,
    workflow_run_id: str,
    workflow_id: str
) -> int:
    """Create task runs for all tasks in workflow."""
    result = await db.execute(
        select(TaskDefinition).where(TaskDefinition.workflow_id == workflow_id)
    )
    tasks = result.scalars().all()
    
    for task in tasks:
        task_run = TaskRun(
            id=str(uuid.uuid4()),
            workflow_run_id=workflow_run_id,
            task_definition_id=task.id,
            task_name=task.name,
            task_type=task.task_type,
            executor_type=task.executor_type,
            status="pending",
            config=task.config,
            max_attempts=task.retry_count + 1
        )
        db.add(task_run)
    
    return len(tasks)


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=WorkflowRunResponse, status_code=201)
async def create_run(
    run: WorkflowRunCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Create and optionally start a workflow run."""
    # Get workflow definition
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.id == run.workflow_id)
    )
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    if not workflow.is_active:
        raise HTTPException(status_code=400, detail="Workflow is not active")
    
    # Validate priority
    if run.priority not in PRIORITY_LEVELS:
        raise HTTPException(status_code=400, detail=f"Invalid priority: {run.priority}")
    
    # Check concurrency limits
    if workflow.concurrency_policy == "forbid":
        result = await db.execute(
            select(func.count(WorkflowRun.id)).where(
                and_(
                    WorkflowRun.definition_id == workflow.id,
                    WorkflowRun.status.in_(["pending", "running"])
                )
            )
        )
        active_count = result.scalar() or 0
        
        if active_count > 0:
            raise HTTPException(
                status_code=409,
                detail="Workflow already has an active run (concurrency_policy=forbid)"
            )
    
    # Get next run number
    run_number = await get_next_run_number(db, workflow.id)
    
    # Merge params with defaults
    merged_params = {**workflow.default_params, **run.params}
    
    # Create workflow run
    db_run = WorkflowRun(
        id=str(uuid.uuid4()),
        definition_id=workflow.id,
        run_number=run_number,
        run_key=run.run_key,
        workflow_name=workflow.name,
        workflow_version=workflow.version,
        dag_snapshot=workflow.dag_definition,
        status="pending",
        trigger_type=run.trigger_type,
        triggered_by=run.triggered_by,
        trigger_params={"params": run.params},
        params=merged_params,
        priority=run.priority,
        scheduled_at=run.scheduled_at,
        context=run.context,
        max_attempts=workflow.max_retries + 1,
        tags=run.tags,
        metadata=run.metadata
    )
    
    db.add(db_run)
    await db.flush()
    
    # Create task runs
    task_count = await create_task_runs(db, db_run.id, workflow.id)
    db_run.total_tasks = task_count
    
    await db.commit()
    await db.refresh(db_run)
    
    return WorkflowRunResponse.model_validate(db_run)


@router.get("", response_model=List[WorkflowRunResponse])
async def list_runs(
    workflow_id: Optional[str] = None,
    workflow_name: Optional[str] = None,
    status: Optional[str] = None,
    trigger_type: Optional[str] = None,
    priority: Optional[str] = None,
    days: int = Query(7, ge=1, le=90),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List workflow runs."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    query = select(WorkflowRun).where(WorkflowRun.created_at >= cutoff)
    
    filters = []
    
    if workflow_id:
        filters.append(WorkflowRun.definition_id == workflow_id)
    
    if workflow_name:
        filters.append(WorkflowRun.workflow_name.ilike(f"%{workflow_name}%"))
    
    if status:
        filters.append(WorkflowRun.status == status)
    
    if trigger_type:
        filters.append(WorkflowRun.trigger_type == trigger_type)
    
    if priority:
        filters.append(WorkflowRun.priority == priority)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(WorkflowRun.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    runs = result.scalars().all()
    
    return [WorkflowRunResponse.model_validate(r) for r in runs]


@router.get("/statuses")
async def list_run_statuses():
    """List workflow run statuses."""
    return WORKFLOW_STATUSES


@router.get("/task-statuses")
async def list_task_statuses():
    """List task run statuses."""
    return TASK_STATUSES


@router.get("/priorities")
async def list_priorities():
    """List priority levels."""
    return PRIORITY_LEVELS


@router.get("/stats")
async def get_run_stats(
    workflow_id: Optional[str] = None,
    days: int = Query(7, ge=1, le=90),
    db: AsyncSession = Depends(get_db)
):
    """Get workflow run statistics."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    base_filter = WorkflowRun.created_at >= cutoff
    if workflow_id:
        base_filter = and_(base_filter, WorkflowRun.definition_id == workflow_id)
    
    # Total runs
    total_query = select(func.count(WorkflowRun.id)).where(base_filter)
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # By status
    status_query = select(
        WorkflowRun.status,
        func.count(WorkflowRun.id)
    ).where(base_filter).group_by(WorkflowRun.status)
    
    result = await db.execute(status_query)
    by_status = {row[0]: row[1] for row in result.all()}
    
    # Success rate
    completed = by_status.get("completed", 0)
    failed = by_status.get("failed", 0)
    success_rate = round(completed / (completed + failed) * 100, 2) if (completed + failed) > 0 else 0
    
    # Average duration
    duration_query = select(func.avg(WorkflowRun.duration_seconds)).where(
        and_(
            base_filter,
            WorkflowRun.status == "completed"
        )
    )
    result = await db.execute(duration_query)
    avg_duration = result.scalar() or 0
    
    # By trigger type
    trigger_query = select(
        WorkflowRun.trigger_type,
        func.count(WorkflowRun.id)
    ).where(base_filter).group_by(WorkflowRun.trigger_type)
    
    result = await db.execute(trigger_query)
    by_trigger = {row[0]: row[1] for row in result.all()}
    
    return {
        "period_days": days,
        "total_runs": total,
        "by_status": by_status,
        "success_rate": success_rate,
        "average_duration_seconds": round(avg_duration, 2),
        "by_trigger_type": by_trigger
    }


@router.get("/active")
async def get_active_runs(
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """Get currently active workflow runs."""
    query = select(WorkflowRun).where(
        WorkflowRun.status.in_(["pending", "running", "paused"])
    ).order_by(desc(WorkflowRun.created_at)).limit(limit)
    
    result = await db.execute(query)
    runs = result.scalars().all()
    
    return [WorkflowRunResponse.model_validate(r) for r in runs]


@router.get("/{run_id}", response_model=WorkflowRunResponse)
async def get_run(
    run_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a workflow run."""
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    return WorkflowRunResponse.model_validate(run)


@router.get("/{run_id}/tasks", response_model=List[TaskRunResponse])
async def get_run_tasks(
    run_id: str,
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """Get tasks for a workflow run."""
    # Verify run exists
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Run not found")
    
    query = select(TaskRun).where(TaskRun.workflow_run_id == run_id)
    
    if status:
        query = query.where(TaskRun.status == status)
    
    result = await db.execute(query)
    tasks = result.scalars().all()
    
    return [TaskRunResponse.model_validate(t) for t in tasks]


@router.get("/{run_id}/dag")
async def get_run_dag(
    run_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get DAG with execution status for a run."""
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    # Get task runs
    result = await db.execute(
        select(TaskRun).where(TaskRun.workflow_run_id == run_id)
    )
    task_runs = result.scalars().all()
    
    # Build nodes with status
    nodes = []
    for task in task_runs:
        nodes.append({
            "id": task.id,
            "name": task.task_name,
            "type": task.task_type,
            "status": task.status,
            "started_at": task.started_at.isoformat() if task.started_at else None,
            "completed_at": task.completed_at.isoformat() if task.completed_at else None,
            "duration_seconds": task.duration_seconds,
            "attempt": task.attempt_number,
            "error": task.error_message
        })
    
    return {
        "run_id": run_id,
        "workflow_name": run.workflow_name,
        "status": run.status,
        "dag_snapshot": run.dag_snapshot,
        "nodes": nodes,
        "progress": {
            "total": run.total_tasks,
            "completed": run.completed_tasks,
            "failed": run.failed_tasks,
            "skipped": run.skipped_tasks,
            "pending": run.total_tasks - run.completed_tasks - run.failed_tasks - run.skipped_tasks
        }
    }


@router.post("/{run_id}/start")
async def start_run(
    run_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Start a pending workflow run."""
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    if run.status != "pending":
        raise HTTPException(status_code=400, detail=f"Cannot start run with status: {run.status}")
    
    run.status = "running"
    run.started_at = datetime.utcnow()
    run.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"status": "started", "run_id": run_id}


@router.post("/{run_id}/pause")
async def pause_run(
    run_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Pause a running workflow."""
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    if run.status != "running":
        raise HTTPException(status_code=400, detail=f"Cannot pause run with status: {run.status}")
    
    run.status = "paused"
    run.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"status": "paused", "run_id": run_id}


@router.post("/{run_id}/resume")
async def resume_run(
    run_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Resume a paused workflow."""
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    if run.status != "paused":
        raise HTTPException(status_code=400, detail=f"Cannot resume run with status: {run.status}")
    
    run.status = "running"
    run.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"status": "running", "run_id": run_id}


@router.post("/{run_id}/cancel")
async def cancel_run(
    run_id: str,
    reason: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """Cancel a workflow run."""
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    if run.status in ["completed", "failed", "cancelled"]:
        raise HTTPException(status_code=400, detail=f"Cannot cancel run with status: {run.status}")
    
    run.status = "cancelled"
    run.completed_at = datetime.utcnow()
    run.error_message = reason or "Cancelled by user"
    run.updated_at = datetime.utcnow()
    
    # Cancel pending tasks
    await db.execute(
        select(TaskRun).where(
            and_(
                TaskRun.workflow_run_id == run_id,
                TaskRun.status.in_(["pending", "queued"])
            )
        )
    )
    
    await db.commit()
    
    return {"status": "cancelled", "run_id": run_id}


@router.post("/{run_id}/retry", response_model=WorkflowRunResponse)
async def retry_run(
    run_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Retry a failed workflow run."""
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    if run.status not in ["failed", "cancelled", "timed_out"]:
        raise HTTPException(status_code=400, detail=f"Cannot retry run with status: {run.status}")
    
    if run.attempt_number >= run.max_attempts:
        raise HTTPException(status_code=400, detail="Maximum retry attempts reached")
    
    # Create new run as retry
    new_run = WorkflowRun(
        id=str(uuid.uuid4()),
        definition_id=run.definition_id,
        run_number=run.run_number,
        run_key=run.run_key,
        workflow_name=run.workflow_name,
        workflow_version=run.workflow_version,
        dag_snapshot=run.dag_snapshot,
        status="pending",
        trigger_type=run.trigger_type,
        triggered_by="retry",
        trigger_params=run.trigger_params,
        params=run.params,
        priority=run.priority,
        context=run.context,
        attempt_number=run.attempt_number + 1,
        max_attempts=run.max_attempts,
        parent_run_id=run_id,
        tags=run.tags,
        metadata={**run.metadata, "retry_of": run_id}
    )
    
    db.add(new_run)
    await db.flush()
    
    # Create task runs
    if run.definition_id:
        task_count = await create_task_runs(db, new_run.id, run.definition_id)
        new_run.total_tasks = task_count
    
    await db.commit()
    await db.refresh(new_run)
    
    return WorkflowRunResponse.model_validate(new_run)


@router.delete("/{run_id}", status_code=204)
async def delete_run(
    run_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a workflow run."""
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id)
    )
    run = result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    if run.status in ["pending", "running"]:
        raise HTTPException(status_code=400, detail="Cannot delete active run")
    
    await db.delete(run)
    await db.commit()
