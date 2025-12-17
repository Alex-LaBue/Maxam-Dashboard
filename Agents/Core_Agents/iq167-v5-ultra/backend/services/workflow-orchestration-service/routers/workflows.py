"""
IQ-167 V5.0 ULTRA - Workflow Orchestration Service Workflows Router

Workflow definition management endpoints.
"""

import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy import select, func, and_, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings, WORKFLOW_TYPES, CONCURRENCY_POLICIES, RETRY_STRATEGIES
from models import WorkflowDefinition, TaskDefinition, WorkflowRun

router = APIRouter(prefix="/workflows", tags=["Workflows"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class TaskDefCreate(BaseModel):
    """Task definition in workflow."""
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


class WorkflowCreate(BaseModel):
    """Create a workflow definition."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    version: str = Field(default="1.0.0")
    workflow_type: str
    category: Optional[str] = None
    dag_definition: Dict[str, Any]
    tasks: List[TaskDefCreate] = Field(default_factory=list)
    default_params: Dict[str, Any] = Field(default_factory=dict)
    default_timeout_seconds: int = Field(default=3600, ge=60)
    default_priority: str = Field(default="medium")
    concurrency_policy: str = Field(default="allow")
    max_concurrent_runs: int = Field(default=10, ge=1, le=100)
    retry_strategy: str = Field(default="exponential")
    max_retries: int = Field(default=3, ge=0, le=10)
    retry_delay_seconds: int = Field(default=30, ge=0)
    owner: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    labels: Dict[str, str] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class WorkflowUpdate(BaseModel):
    """Update a workflow definition."""
    description: Optional[str] = None
    version: Optional[str] = None
    category: Optional[str] = None
    dag_definition: Optional[Dict[str, Any]] = None
    default_params: Optional[Dict[str, Any]] = None
    default_timeout_seconds: Optional[int] = Field(None, ge=60)
    default_priority: Optional[str] = None
    concurrency_policy: Optional[str] = None
    max_concurrent_runs: Optional[int] = Field(None, ge=1, le=100)
    retry_strategy: Optional[str] = None
    max_retries: Optional[int] = Field(None, ge=0, le=10)
    retry_delay_seconds: Optional[int] = Field(None, ge=0)
    owner: Optional[str] = None
    tags: Optional[List[str]] = None
    labels: Optional[Dict[str, str]] = None
    metadata: Optional[Dict[str, Any]] = None


class TaskDefResponse(BaseModel):
    """Task definition response."""
    id: str
    name: str
    description: Optional[str]
    task_type: str
    executor_type: str
    config: Dict[str, Any]
    dependencies: List[str]
    timeout_seconds: int
    retry_count: int

    class Config:
        from_attributes = True


class WorkflowResponse(BaseModel):
    """Workflow definition response."""
    id: str
    name: str
    description: Optional[str]
    version: str
    workflow_type: str
    category: Optional[str]
    dag_definition: Dict[str, Any]
    default_params: Dict[str, Any]
    default_timeout_seconds: int
    default_priority: str
    concurrency_policy: str
    max_concurrent_runs: int
    retry_strategy: str
    max_retries: int
    retry_delay_seconds: int
    is_active: bool
    is_published: bool
    owner: Optional[str]
    tags: List[str]
    labels: Dict[str, str]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    published_at: Optional[datetime]

    class Config:
        from_attributes = True


# =============================================================================
# Helper Functions
# =============================================================================

def validate_dag(dag_definition: Dict[str, Any], tasks: List[TaskDefCreate]) -> bool:
    """Validate DAG structure for cycles and dependencies."""
    task_names = {t.name for t in tasks}
    
    # Check all dependencies exist
    for task in tasks:
        for dep in task.dependencies:
            if dep not in task_names:
                raise HTTPException(
                    status_code=400,
                    detail=f"Task '{task.name}' has unknown dependency '{dep}'"
                )
    
    # Check for cycles using DFS
    visited = set()
    rec_stack = set()
    
    def has_cycle(task_name: str) -> bool:
        visited.add(task_name)
        rec_stack.add(task_name)
        
        task = next((t for t in tasks if t.name == task_name), None)
        if task:
            for dep in task.dependencies:
                if dep not in visited:
                    if has_cycle(dep):
                        return True
                elif dep in rec_stack:
                    return True
        
        rec_stack.remove(task_name)
        return False
    
    for task in tasks:
        if task.name not in visited:
            if has_cycle(task.name):
                raise HTTPException(
                    status_code=400,
                    detail="DAG contains a cycle"
                )
    
    return True


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=WorkflowResponse, status_code=201)
async def create_workflow(
    workflow: WorkflowCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new workflow definition."""
    # Validate workflow type
    if workflow.workflow_type not in WORKFLOW_TYPES:
        raise HTTPException(status_code=400, detail=f"Invalid workflow type: {workflow.workflow_type}")
    
    # Validate concurrency policy
    if workflow.concurrency_policy not in CONCURRENCY_POLICIES:
        raise HTTPException(status_code=400, detail=f"Invalid concurrency policy")
    
    # Validate retry strategy
    if workflow.retry_strategy not in RETRY_STRATEGIES:
        raise HTTPException(status_code=400, detail=f"Invalid retry strategy")
    
    # Validate DAG if tasks provided
    if workflow.tasks:
        validate_dag(workflow.dag_definition, workflow.tasks)
    
    # Check for duplicate name
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.name == workflow.name)
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Workflow with this name already exists")
    
    # Create workflow
    db_workflow = WorkflowDefinition(
        id=str(uuid.uuid4()),
        name=workflow.name,
        description=workflow.description,
        version=workflow.version,
        workflow_type=workflow.workflow_type,
        category=workflow.category or WORKFLOW_TYPES[workflow.workflow_type].get("category"),
        dag_definition=workflow.dag_definition,
        default_params=workflow.default_params,
        default_timeout_seconds=workflow.default_timeout_seconds,
        default_priority=workflow.default_priority,
        concurrency_policy=workflow.concurrency_policy,
        max_concurrent_runs=workflow.max_concurrent_runs,
        retry_strategy=workflow.retry_strategy,
        max_retries=workflow.max_retries,
        retry_delay_seconds=workflow.retry_delay_seconds,
        owner=workflow.owner,
        tags=workflow.tags,
        labels=workflow.labels,
        metadata=workflow.metadata
    )
    
    db.add(db_workflow)
    
    # Create task definitions
    for task in workflow.tasks:
        db_task = TaskDefinition(
            id=str(uuid.uuid4()),
            workflow_id=db_workflow.id,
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
            skip_on_failure=task.skip_on_failure
        )
        db.add(db_task)
    
    await db.commit()
    await db.refresh(db_workflow)
    
    return WorkflowResponse.model_validate(db_workflow)


@router.get("", response_model=List[WorkflowResponse])
async def list_workflows(
    workflow_type: Optional[str] = None,
    category: Optional[str] = None,
    is_active: Optional[bool] = None,
    is_published: Optional[bool] = None,
    owner: Optional[str] = None,
    search: Optional[str] = None,
    tags: Optional[str] = Query(None, description="Comma-separated tags"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List workflow definitions."""
    query = select(WorkflowDefinition)
    
    filters = []
    
    if workflow_type:
        filters.append(WorkflowDefinition.workflow_type == workflow_type)
    
    if category:
        filters.append(WorkflowDefinition.category == category)
    
    if is_active is not None:
        filters.append(WorkflowDefinition.is_active == is_active)
    
    if is_published is not None:
        filters.append(WorkflowDefinition.is_published == is_published)
    
    if owner:
        filters.append(WorkflowDefinition.owner == owner)
    
    if search:
        filters.append(
            or_(
                WorkflowDefinition.name.ilike(f"%{search}%"),
                WorkflowDefinition.description.ilike(f"%{search}%")
            )
        )
    
    if tags:
        tag_list = [t.strip() for t in tags.split(",")]
        filters.append(WorkflowDefinition.tags.overlap(tag_list))
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(WorkflowDefinition.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    workflows = result.scalars().all()
    
    return [WorkflowResponse.model_validate(w) for w in workflows]


@router.get("/types")
async def list_workflow_types():
    """List available workflow types."""
    return WORKFLOW_TYPES


@router.get("/policies")
async def list_policies():
    """List concurrency policies and retry strategies."""
    return {
        "concurrency_policies": CONCURRENCY_POLICIES,
        "retry_strategies": RETRY_STRATEGIES
    }


@router.get("/stats")
async def get_workflow_stats(
    db: AsyncSession = Depends(get_db)
):
    """Get workflow statistics."""
    # Total workflows
    total_query = select(func.count(WorkflowDefinition.id))
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # By type
    type_query = select(
        WorkflowDefinition.workflow_type,
        func.count(WorkflowDefinition.id)
    ).group_by(WorkflowDefinition.workflow_type)
    
    result = await db.execute(type_query)
    by_type = {row[0]: row[1] for row in result.all()}
    
    # Active vs inactive
    active_query = select(func.count(WorkflowDefinition.id)).where(
        WorkflowDefinition.is_active == True
    )
    result = await db.execute(active_query)
    active = result.scalar() or 0
    
    # Published
    published_query = select(func.count(WorkflowDefinition.id)).where(
        WorkflowDefinition.is_published == True
    )
    result = await db.execute(published_query)
    published = result.scalar() or 0
    
    return {
        "total_workflows": total,
        "active": active,
        "inactive": total - active,
        "published": published,
        "by_type": by_type
    }


@router.get("/{workflow_id}", response_model=WorkflowResponse)
async def get_workflow(
    workflow_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a workflow definition."""
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.id == workflow_id)
    )
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    return WorkflowResponse.model_validate(workflow)


@router.get("/{workflow_id}/tasks", response_model=List[TaskDefResponse])
async def get_workflow_tasks(
    workflow_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get tasks for a workflow."""
    # Verify workflow exists
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.id == workflow_id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    result = await db.execute(
        select(TaskDefinition).where(TaskDefinition.workflow_id == workflow_id)
    )
    tasks = result.scalars().all()
    
    return [TaskDefResponse.model_validate(t) for t in tasks]


@router.put("/{workflow_id}", response_model=WorkflowResponse)
async def update_workflow(
    workflow_id: str,
    update: WorkflowUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a workflow definition."""
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.id == workflow_id)
    )
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    # Validate policies if changed
    if update.concurrency_policy and update.concurrency_policy not in CONCURRENCY_POLICIES:
        raise HTTPException(status_code=400, detail="Invalid concurrency policy")
    
    if update.retry_strategy and update.retry_strategy not in RETRY_STRATEGIES:
        raise HTTPException(status_code=400, detail="Invalid retry strategy")
    
    update_data = update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(workflow, field, value)
    
    workflow.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(workflow)
    
    return WorkflowResponse.model_validate(workflow)


@router.delete("/{workflow_id}", status_code=204)
async def delete_workflow(
    workflow_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a workflow definition."""
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.id == workflow_id)
    )
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    await db.delete(workflow)
    await db.commit()


@router.post("/{workflow_id}/activate", response_model=WorkflowResponse)
async def activate_workflow(
    workflow_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Activate a workflow."""
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.id == workflow_id)
    )
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    workflow.is_active = True
    workflow.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(workflow)
    
    return WorkflowResponse.model_validate(workflow)


@router.post("/{workflow_id}/deactivate", response_model=WorkflowResponse)
async def deactivate_workflow(
    workflow_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Deactivate a workflow."""
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.id == workflow_id)
    )
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    workflow.is_active = False
    workflow.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(workflow)
    
    return WorkflowResponse.model_validate(workflow)


@router.post("/{workflow_id}/publish", response_model=WorkflowResponse)
async def publish_workflow(
    workflow_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Publish a workflow."""
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.id == workflow_id)
    )
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    workflow.is_published = True
    workflow.published_at = datetime.utcnow()
    workflow.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(workflow)
    
    return WorkflowResponse.model_validate(workflow)


@router.post("/{workflow_id}/clone", response_model=WorkflowResponse)
async def clone_workflow(
    workflow_id: str,
    new_name: str = Query(..., min_length=1, max_length=255),
    db: AsyncSession = Depends(get_db)
):
    """Clone a workflow definition."""
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.id == workflow_id)
    )
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    # Check new name doesn't exist
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.name == new_name)
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Workflow with this name already exists")
    
    # Create clone
    new_workflow = WorkflowDefinition(
        id=str(uuid.uuid4()),
        name=new_name,
        description=f"Clone of {workflow.name}",
        version="1.0.0",
        workflow_type=workflow.workflow_type,
        category=workflow.category,
        dag_definition=workflow.dag_definition,
        default_params=workflow.default_params,
        default_timeout_seconds=workflow.default_timeout_seconds,
        default_priority=workflow.default_priority,
        concurrency_policy=workflow.concurrency_policy,
        max_concurrent_runs=workflow.max_concurrent_runs,
        retry_strategy=workflow.retry_strategy,
        max_retries=workflow.max_retries,
        retry_delay_seconds=workflow.retry_delay_seconds,
        owner=workflow.owner,
        tags=workflow.tags,
        labels=workflow.labels,
        metadata={"cloned_from": workflow_id}
    )
    
    db.add(new_workflow)
    
    # Clone tasks
    result = await db.execute(
        select(TaskDefinition).where(TaskDefinition.workflow_id == workflow_id)
    )
    tasks = result.scalars().all()
    
    for task in tasks:
        new_task = TaskDefinition(
            id=str(uuid.uuid4()),
            workflow_id=new_workflow.id,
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
            skip_on_failure=task.skip_on_failure
        )
        db.add(new_task)
    
    await db.commit()
    await db.refresh(new_workflow)
    
    return WorkflowResponse.model_validate(new_workflow)


@router.get("/{workflow_id}/dag")
async def get_workflow_dag(
    workflow_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get DAG visualization data for a workflow."""
    result = await db.execute(
        select(WorkflowDefinition).where(WorkflowDefinition.id == workflow_id)
    )
    workflow = result.scalar_one_or_none()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    # Get tasks
    result = await db.execute(
        select(TaskDefinition).where(TaskDefinition.workflow_id == workflow_id)
    )
    tasks = result.scalars().all()
    
    # Build nodes and edges
    nodes = []
    edges = []
    
    for task in tasks:
        nodes.append({
            "id": task.id,
            "name": task.name,
            "type": task.task_type,
            "executor": task.executor_type,
            "position": {"x": task.position_x, "y": task.position_y}
        })
        
        for dep in task.dependencies or []:
            dep_task = next((t for t in tasks if t.name == dep), None)
            if dep_task:
                edges.append({
                    "source": dep_task.id,
                    "target": task.id
                })
    
    return {
        "workflow_id": workflow_id,
        "workflow_name": workflow.name,
        "nodes": nodes,
        "edges": edges,
        "dag_definition": workflow.dag_definition
    }
