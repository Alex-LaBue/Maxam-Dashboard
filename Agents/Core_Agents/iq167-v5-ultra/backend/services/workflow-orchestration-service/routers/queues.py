"""
IQ-167 V5.0 ULTRA - Workflow Orchestration Service Queues Router

Task queue management endpoints.
"""

import uuid
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_, or_, desc, update
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings, PRIORITY_LEVELS
from models import TaskQueue, TaskRun, WorkflowRun

router = APIRouter(prefix="/queues", tags=["Task Queues"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class QueueItemResponse(BaseModel):
    """Queue item response."""
    id: str
    task_run_id: str
    workflow_run_id: str
    queue_name: str
    priority: int
    status: str
    queued_at: datetime
    visible_at: datetime
    claimed_at: Optional[datetime]
    expires_at: Optional[datetime]
    claimed_by: Optional[str]
    attempt_number: int

    class Config:
        from_attributes = True


class ClaimRequest(BaseModel):
    """Request to claim tasks from queue."""
    worker_id: str
    queue_name: str = Field(default="default")
    max_tasks: int = Field(default=1, ge=1, le=10)
    visibility_timeout_seconds: int = Field(default=300, ge=30, le=3600)


class ClaimResponse(BaseModel):
    """Response for claimed tasks."""
    claimed_count: int
    tasks: List[Dict[str, Any]]


# =============================================================================
# Endpoints
# =============================================================================

@router.get("", response_model=List[QueueItemResponse])
async def list_queue_items(
    queue_name: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[int] = Query(None, ge=1, le=4),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List items in task queue."""
    query = select(TaskQueue)
    
    filters = []
    
    if queue_name:
        filters.append(TaskQueue.queue_name == queue_name)
    
    if status:
        filters.append(TaskQueue.status == status)
    
    if priority:
        filters.append(TaskQueue.priority == priority)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(TaskQueue.priority, TaskQueue.queued_at)
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    items = result.scalars().all()
    
    return [QueueItemResponse.model_validate(i) for i in items]


@router.get("/names")
async def list_queue_names(
    db: AsyncSession = Depends(get_db)
):
    """List all queue names."""
    query = select(TaskQueue.queue_name).distinct()
    result = await db.execute(query)
    names = [row[0] for row in result.all()]
    
    return {"queues": names}


@router.get("/stats")
async def get_queue_stats(
    queue_name: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """Get queue statistics."""
    base_filter = True
    if queue_name:
        base_filter = TaskQueue.queue_name == queue_name
    
    # Total items
    total_query = select(func.count(TaskQueue.id)).where(base_filter)
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # By status
    status_query = select(
        TaskQueue.status,
        func.count(TaskQueue.id)
    ).where(base_filter).group_by(TaskQueue.status)
    
    result = await db.execute(status_query)
    by_status = {row[0]: row[1] for row in result.all()}
    
    # By priority
    priority_query = select(
        TaskQueue.priority,
        func.count(TaskQueue.id)
    ).where(base_filter).group_by(TaskQueue.priority)
    
    result = await db.execute(priority_query)
    by_priority = {row[0]: row[1] for row in result.all()}
    
    # By queue (if not filtered)
    by_queue = {}
    if not queue_name:
        queue_query = select(
            TaskQueue.queue_name,
            func.count(TaskQueue.id)
        ).group_by(TaskQueue.queue_name)
        
        result = await db.execute(queue_query)
        by_queue = {row[0]: row[1] for row in result.all()}
    
    # Oldest item
    oldest_query = select(func.min(TaskQueue.queued_at)).where(
        and_(base_filter, TaskQueue.status == "pending")
    )
    result = await db.execute(oldest_query)
    oldest = result.scalar()
    
    return {
        "total_items": total,
        "by_status": by_status,
        "by_priority": by_priority,
        "by_queue": by_queue,
        "oldest_pending": oldest.isoformat() if oldest else None,
        "queue_depth": by_status.get("pending", 0)
    }


@router.get("/depth")
async def get_queue_depth(
    db: AsyncSession = Depends(get_db)
):
    """Get depth of each queue."""
    query = select(
        TaskQueue.queue_name,
        func.count(TaskQueue.id)
    ).where(TaskQueue.status == "pending").group_by(TaskQueue.queue_name)
    
    result = await db.execute(query)
    depths = {row[0]: row[1] for row in result.all()}
    
    return {"queue_depths": depths}


@router.post("/claim", response_model=ClaimResponse)
async def claim_tasks(
    request: ClaimRequest,
    db: AsyncSession = Depends(get_db)
):
    """Claim tasks from queue for processing."""
    now = datetime.utcnow()
    visibility_end = now + timedelta(seconds=request.visibility_timeout_seconds)
    
    # Select available tasks
    query = select(TaskQueue).where(
        and_(
            TaskQueue.queue_name == request.queue_name,
            TaskQueue.status == "pending",
            TaskQueue.visible_at <= now
        )
    ).order_by(
        TaskQueue.priority,
        TaskQueue.queued_at
    ).limit(request.max_tasks).with_for_update(skip_locked=True)
    
    result = await db.execute(query)
    items = result.scalars().all()
    
    claimed_tasks = []
    for item in items:
        item.status = "claimed"
        item.claimed_at = now
        item.claimed_by = request.worker_id
        item.visible_at = visibility_end
        
        # Get task details
        task_result = await db.execute(
            select(TaskRun).where(TaskRun.id == item.task_run_id)
        )
        task = task_result.scalar_one_or_none()
        
        if task:
            claimed_tasks.append({
                "queue_item_id": item.id,
                "task_run_id": task.id,
                "workflow_run_id": task.workflow_run_id,
                "task_name": task.task_name,
                "task_type": task.task_type,
                "executor_type": task.executor_type,
                "config": task.config,
                "input_data": task.input_data,
                "attempt_number": item.attempt_number
            })
    
    await db.commit()
    
    return ClaimResponse(
        claimed_count=len(claimed_tasks),
        tasks=claimed_tasks
    )


@router.post("/{item_id}/complete")
async def complete_task(
    item_id: str,
    output_data: Dict[str, Any] = None,
    metrics: Dict[str, Any] = None,
    db: AsyncSession = Depends(get_db)
):
    """Mark a claimed task as complete."""
    result = await db.execute(
        select(TaskQueue).where(TaskQueue.id == item_id)
    )
    item = result.scalar_one_or_none()
    
    if not item:
        raise HTTPException(status_code=404, detail="Queue item not found")
    
    if item.status != "claimed":
        raise HTTPException(status_code=400, detail=f"Item status is {item.status}, not claimed")
    
    now = datetime.utcnow()
    
    # Update queue item
    item.status = "completed"
    
    # Update task run
    task_result = await db.execute(
        select(TaskRun).where(TaskRun.id == item.task_run_id)
    )
    task = task_result.scalar_one_or_none()
    
    if task:
        task.status = "completed"
        task.completed_at = now
        task.duration_seconds = (now - task.started_at).total_seconds() if task.started_at else None
        task.output_data = output_data or {}
        task.metrics = metrics or {}
    
    await db.commit()
    
    return {"status": "completed", "item_id": item_id}


@router.post("/{item_id}/fail")
async def fail_task(
    item_id: str,
    error_message: str,
    error_details: Dict[str, Any] = None,
    retry: bool = True,
    db: AsyncSession = Depends(get_db)
):
    """Mark a claimed task as failed."""
    result = await db.execute(
        select(TaskQueue).where(TaskQueue.id == item_id)
    )
    item = result.scalar_one_or_none()
    
    if not item:
        raise HTTPException(status_code=404, detail="Queue item not found")
    
    if item.status != "claimed":
        raise HTTPException(status_code=400, detail=f"Item status is {item.status}, not claimed")
    
    now = datetime.utcnow()
    
    # Update task run
    task_result = await db.execute(
        select(TaskRun).where(TaskRun.id == item.task_run_id)
    )
    task = task_result.scalar_one_or_none()
    
    should_retry = retry and task and task.attempt_number < task.max_attempts
    
    if should_retry:
        # Re-queue for retry
        item.status = "pending"
        item.claimed_at = None
        item.claimed_by = None
        item.attempt_number += 1
        item.visible_at = now + timedelta(seconds=30 * item.attempt_number)  # Backoff
        
        if task:
            task.status = "retrying"
            task.attempt_number += 1
            task.error_message = error_message
            task.error_details = error_details
    else:
        # Mark as failed
        item.status = "failed"
        
        if task:
            task.status = "failed"
            task.completed_at = now
            task.duration_seconds = (now - task.started_at).total_seconds() if task.started_at else None
            task.error_message = error_message
            task.error_details = error_details
    
    await db.commit()
    
    return {
        "status": "retrying" if should_retry else "failed",
        "item_id": item_id,
        "attempt": item.attempt_number
    }


@router.post("/{item_id}/release")
async def release_task(
    item_id: str,
    delay_seconds: int = Query(0, ge=0, le=3600),
    db: AsyncSession = Depends(get_db)
):
    """Release a claimed task back to queue."""
    result = await db.execute(
        select(TaskQueue).where(TaskQueue.id == item_id)
    )
    item = result.scalar_one_or_none()
    
    if not item:
        raise HTTPException(status_code=404, detail="Queue item not found")
    
    if item.status != "claimed":
        raise HTTPException(status_code=400, detail=f"Item status is {item.status}, not claimed")
    
    now = datetime.utcnow()
    
    item.status = "pending"
    item.claimed_at = None
    item.claimed_by = None
    item.visible_at = now + timedelta(seconds=delay_seconds)
    
    # Update task run
    task_result = await db.execute(
        select(TaskRun).where(TaskRun.id == item.task_run_id)
    )
    task = task_result.scalar_one_or_none()
    
    if task:
        task.status = "pending"
    
    await db.commit()
    
    return {"status": "released", "item_id": item_id}


@router.post("/{item_id}/extend")
async def extend_visibility(
    item_id: str,
    extension_seconds: int = Query(300, ge=30, le=3600),
    db: AsyncSession = Depends(get_db)
):
    """Extend visibility timeout for a claimed task."""
    result = await db.execute(
        select(TaskQueue).where(TaskQueue.id == item_id)
    )
    item = result.scalar_one_or_none()
    
    if not item:
        raise HTTPException(status_code=404, detail="Queue item not found")
    
    if item.status != "claimed":
        raise HTTPException(status_code=400, detail=f"Item status is {item.status}, not claimed")
    
    item.visible_at = datetime.utcnow() + timedelta(seconds=extension_seconds)
    
    await db.commit()
    
    return {
        "status": "extended",
        "item_id": item_id,
        "new_visible_at": item.visible_at.isoformat()
    }


@router.delete("/{item_id}", status_code=204)
async def delete_queue_item(
    item_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a queue item."""
    result = await db.execute(
        select(TaskQueue).where(TaskQueue.id == item_id)
    )
    item = result.scalar_one_or_none()
    
    if not item:
        raise HTTPException(status_code=404, detail="Queue item not found")
    
    if item.status == "claimed":
        raise HTTPException(status_code=400, detail="Cannot delete claimed item")
    
    await db.delete(item)
    await db.commit()


@router.post("/purge")
async def purge_queue(
    queue_name: str,
    status: str = Query("completed", description="Status to purge"),
    older_than_hours: int = Query(24, ge=1, le=720),
    db: AsyncSession = Depends(get_db)
):
    """Purge old items from a queue."""
    cutoff = datetime.utcnow() - timedelta(hours=older_than_hours)
    
    result = await db.execute(
        select(func.count(TaskQueue.id)).where(
            and_(
                TaskQueue.queue_name == queue_name,
                TaskQueue.status == status,
                TaskQueue.queued_at < cutoff
            )
        )
    )
    count = result.scalar() or 0
    
    if count > 0:
        await db.execute(
            TaskQueue.__table__.delete().where(
                and_(
                    TaskQueue.queue_name == queue_name,
                    TaskQueue.status == status,
                    TaskQueue.queued_at < cutoff
                )
            )
        )
        await db.commit()
    
    return {
        "purged_count": count,
        "queue_name": queue_name,
        "status": status
    }


@router.post("/requeue-stale")
async def requeue_stale_tasks(
    stale_minutes: int = Query(30, ge=5, le=120),
    db: AsyncSession = Depends(get_db)
):
    """Requeue tasks that have been claimed but not completed."""
    cutoff = datetime.utcnow() - timedelta(minutes=stale_minutes)
    
    result = await db.execute(
        select(TaskQueue).where(
            and_(
                TaskQueue.status == "claimed",
                TaskQueue.claimed_at < cutoff
            )
        )
    )
    stale_items = result.scalars().all()
    
    requeued = 0
    for item in stale_items:
        item.status = "pending"
        item.claimed_at = None
        item.claimed_by = None
        item.visible_at = datetime.utcnow()
        requeued += 1
    
    await db.commit()
    
    return {
        "requeued_count": requeued,
        "stale_threshold_minutes": stale_minutes
    }
