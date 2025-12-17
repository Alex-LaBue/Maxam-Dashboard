"""
IQ-167 V5.0 ULTRA - Workflow Orchestration Service Tasks Router

Task definition and management endpoints.
"""

import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings, TASK_TYPES, EXECUTOR_TYPES
from models import TaskDefinition, WorkflowDefinition, TaskRun

router = APIRouter(prefix="/tasks", tags=["Tasks"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class TaskCreate(BaseModel):
    """Create a task definition."""
    workflow_id: str
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    task_type: str
    executor_type: str
    config: Dict[str, Any] = Field(default_factory=dict)
    input_schema: Dict[str, Any] = Field(default_factory=dict)
    output_schema: Dict[str, Any] = Field(default_factory=dict)
    dependencies: List[str] = Field(default_factory=list)
    timeout_seconds: int = Field(default=300, ge=1)
    retry_count: int = Field(default=3, ge=0, le=10)
    retry_delay_seconds: int = Field(default=30, ge=0)
    run_condition: Optional[str] = None
    skip_on_failure: bool = Field(default=False)
    position_x: int = Field(default=0)
    position_y: int = Field(default=0)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TaskUpdate(BaseModel):
    """Update a task definition."""
    description: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    input_schema: Optional[Dict[str, Any]] = None
    output_schema: Optional[Dict[str, Any]] = None
    dependencies: Optional[List[str]] = None
    timeout_seconds: Optional[int] = Field(None, ge=1)
    retry_count: Optional[int] = Field(None, ge=0, le=10)
    retry_delay_seconds: Optional[int] = Field(None, ge=0)
    run_condition: Optional[str] = None
    skip_on_failure: Optional[bool] = None
    position_x: Optional[int] = None
    position_y: Optional[int] = None
    metadata: Optional[Dict[str, Any]] = None


class TaskResponse(BaseModel):
    """Task definition response."""
    id: str
    workflow_id: str
    name: str
    description: Optional[str]
    task_type: str
    executor_type: str
    config: Dict[str, Any]
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]
    dependencies: List[str]
    timeout_seconds: int
    retry_count: int
    retry_delay_seconds: int
    run_condition: Optional[str]
    skip_on_failure: bool
    position_x: int
    position_y: int
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=TaskResponse, status_code=201)
async def create_task(
    task: TaskCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new task definition."""
    # Verify workflow exists
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.id == task.workflow_id)
    )
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    # Validate task type
    if task.task_type not in TASK_TYPES:
        raise HTTPException(status_code=400, detail=f"Invalid task type: {task.task_type}")
    
    # Validate executor type
    if task.executor_type not in EXECUTOR_TYPES:
        raise HTTPException(status_code=400, detail=f"Invalid executor type: {task.executor_type}")
    
    # Check for duplicate task name in workflow
    result = await db.execute(
        select(TaskDefinition).where(
            and_(
                TaskDefinition.workflow_id == task.workflow_id,
                TaskDefinition.name == task.name
            )
        )
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Task with this name already exists in workflow")
    
    # Validate dependencies exist
    if task.dependencies:
        result = await db.execute(
            select(TaskDefinition.name).where(
                and_(
                    TaskDefinition.workflow_id == task.workflow_id,
                    TaskDefinition.name.in_(task.dependencies)
                )
            )
        )
        existing_deps = {row[0] for row in result.all()}
        missing_deps = set(task.dependencies) - existing_deps
        
        if missing_deps:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown dependencies: {missing_deps}"
            )
    
    db_task = TaskDefinition(
        id=str(uuid.uuid4()),
        workflow_id=task.workflow_id,
        name=task.name,
        description=task.description,
        task_type=task.task_type,
        executor_type=task.executor_type,
        config=task.config,
        input_schema=task.input_schema,
        output_schema=task.output_schema,
        dependencies=task.dependencies,
        timeout_seconds=task.timeout_seconds,
        retry_count=task.retry_count,
        retry_delay_seconds=task.retry_delay_seconds,
        run_condition=task.run_condition,
        skip_on_failure=task.skip_on_failure,
        position_x=task.position_x,
        position_y=task.position_y,
        metadata=task.metadata
    )
    
    db.add(db_task)
    await db.commit()
    await db.refresh(db_task)
    
    return TaskResponse.model_validate(db_task)


@router.get("", response_model=List[TaskResponse])
async def list_tasks(
    workflow_id: Optional[str] = None,
    task_type: Optional[str] = None,
    executor_type: Optional[str] = None,
    search: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List task definitions."""
    query = select(TaskDefinition)
    
    filters = []
    
    if workflow_id:
        filters.append(TaskDefinition.workflow_id == workflow_id)
    
    if task_type:
        filters.append(TaskDefinition.task_type == task_type)
    
    if executor_type:
        filters.append(TaskDefinition.executor_type == executor_type)
    
    if search:
        filters.append(
            or_(
                TaskDefinition.name.ilike(f"%{search}%"),
                TaskDefinition.description.ilike(f"%{search}%")
            )
        )
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(TaskDefinition.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    tasks = result.scalars().all()
    
    return [TaskResponse.model_validate(t) for t in tasks]


@router.get("/types")
async def list_task_types():
    """List available task types."""
    return TASK_TYPES


@router.get("/executors")
async def list_executor_types():
    """List available executor types."""
    return EXECUTOR_TYPES


@router.get("/stats")
async def get_task_stats(
    db: AsyncSession = Depends(get_db)
):
    """Get task statistics."""
    # Total tasks
    total_query = select(func.count(TaskDefinition.id))
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # By type
    type_query = select(
        TaskDefinition.task_type,
        func.count(TaskDefinition.id)
    ).group_by(TaskDefinition.task_type)
    
    result = await db.execute(type_query)
    by_type = {row[0]: row[1] for row in result.all()}
    
    # By executor
    executor_query = select(
        TaskDefinition.executor_type,
        func.count(TaskDefinition.id)
    ).group_by(TaskDefinition.executor_type)
    
    result = await db.execute(executor_query)
    by_executor = {row[0]: row[1] for row in result.all()}
    
    return {
        "total_tasks": total,
        "by_type": by_type,
        "by_executor": by_executor
    }


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a task definition."""
    result = await db.execute(
        select(TaskDefinition).where(TaskDefinition.id == task_id)
    )
    task = result.scalar_one_or_none()
    
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    return TaskResponse.model_validate(task)


@router.put("/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: str,
    update: TaskUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a task definition."""
    result = await db.execute(
        select(TaskDefinition).where(TaskDefinition.id == task_id)
    )
    task = result.scalar_one_or_none()
    
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Validate dependencies if being updated
    if update.dependencies is not None:
        result = await db.execute(
            select(TaskDefinition.name).where(
                and_(
                    TaskDefinition.workflow_id == task.workflow_id,
                    TaskDefinition.name.in_(update.dependencies),
                    TaskDefinition.id != task_id
                )
            )
        )
        existing_deps = {row[0] for row in result.all()}
        missing_deps = set(update.dependencies) - existing_deps
        
        if missing_deps:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown dependencies: {missing_deps}"
            )
    
    update_data = update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(task, field, value)
    
    task.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(task)
    
    return TaskResponse.model_validate(task)


@router.delete("/{task_id}", status_code=204)
async def delete_task(
    task_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a task definition."""
    result = await db.execute(
        select(TaskDefinition).where(TaskDefinition.id == task_id)
    )
    task = result.scalar_one_or_none()
    
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Check if other tasks depend on this one
    result = await db.execute(
        select(TaskDefinition).where(
            and_(
                TaskDefinition.workflow_id == task.workflow_id,
                TaskDefinition.dependencies.contains([task.name])
            )
        )
    )
    dependents = result.scalars().all()
    
    if dependents:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot delete: {len(dependents)} tasks depend on this task"
        )
    
    await db.delete(task)
    await db.commit()


@router.get("/{task_id}/dependents")
async def get_task_dependents(
    task_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get tasks that depend on this task."""
    result = await db.execute(
        select(TaskDefinition).where(TaskDefinition.id == task_id)
    )
    task = result.scalar_one_or_none()
    
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Find tasks that have this task in dependencies
    result = await db.execute(
        select(TaskDefinition).where(
            and_(
                TaskDefinition.workflow_id == task.workflow_id,
                TaskDefinition.dependencies.contains([task.name])
            )
        )
    )
    dependents = result.scalars().all()
    
    return [
        {"id": t.id, "name": t.name, "task_type": t.task_type}
        for t in dependents
    ]


@router.get("/{task_id}/runs")
async def get_task_runs(
    task_id: str,
    status: Optional[str] = None,
    days: int = Query(7, ge=1, le=90),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """Get recent runs for a task."""
    result = await db.execute(
        select(TaskDefinition).where(TaskDefinition.id == task_id)
    )
    task = result.scalar_one_or_none()
    
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    query = select(TaskRun).where(TaskRun.task_definition_id == task_id)
    
    if status:
        query = query.where(TaskRun.status == status)
    
    query = query.order_by(desc(TaskRun.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    runs = result.scalars().all()
    
    return [
        {
            "id": r.id,
            "workflow_run_id": r.workflow_run_id,
            "status": r.status,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            "duration_seconds": r.duration_seconds,
            "attempt_number": r.attempt_number
        }
        for r in runs
    ]
