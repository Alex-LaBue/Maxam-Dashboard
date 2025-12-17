"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Trials Router - Hyperparameter optimization trials.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update, and_

from database import get_db
from models import HyperparameterStudy, Trial, Run
from config import settings
from redis_client import redis_client

router = APIRouter(prefix="/trials", tags=["Trials"])


# ================================================================
# Schemas
# ================================================================

class TrialCreate(BaseModel):
    """Trial creation request."""
    study_id: UUID
    params: Dict[str, Any]


class TrialUpdate(BaseModel):
    """Trial update request."""
    objective_value: Optional[float] = None
    user_attrs: Optional[Dict[str, Any]] = None


class IntermediateValueLog(BaseModel):
    """Log intermediate value."""
    step: int
    value: float


class TrialResponse(BaseModel):
    """Trial response."""
    id: UUID
    study_id: UUID
    run_id: Optional[UUID]
    trial_number: int
    params: Dict[str, Any]
    status: str
    objective_value: Optional[float]
    intermediate_values: List[Dict[str, Any]]
    user_attrs: Dict[str, Any]
    is_pruned: bool
    pruned_step: Optional[int]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_seconds: Optional[float]
    error_message: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


# ================================================================
# Endpoints
# ================================================================

@router.post("", response_model=TrialResponse, status_code=201)
async def create_trial(
    data: TrialCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new trial."""
    # Verify study exists and is running
    study_result = await db.execute(
        select(HyperparameterStudy).where(HyperparameterStudy.id == data.study_id)
    )
    study = study_result.scalar_one_or_none()
    
    if not study:
        raise HTTPException(status_code=404, detail="Study not found")
    
    if study.status not in ["running", "created"]:
        raise HTTPException(status_code=400, detail=f"Study not accepting trials: {study.status}")
    
    # Check trial limit
    if study.trial_count >= study.max_trials:
        raise HTTPException(status_code=400, detail=f"Maximum trials ({study.max_trials}) reached")
    
    trial_number = study.trial_count + 1
    
    trial = Trial(
        id=uuid4(),
        study_id=data.study_id,
        trial_number=trial_number,
        params=data.params,
        status="waiting",
        intermediate_values=[],
        user_attrs={},
        system_attrs={},
        is_pruned=False,
        created_at=datetime.utcnow()
    )
    
    db.add(trial)
    
    # Update study
    study.trial_count = trial_number
    study.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(trial)
    
    # Add to pending queue
    await redis_client.add_pending_trial(data.study_id, trial.id)
    
    return TrialResponse(
        id=trial.id,
        study_id=trial.study_id,
        run_id=trial.run_id,
        trial_number=trial.trial_number,
        params=trial.params or {},
        status=trial.status,
        objective_value=trial.objective_value,
        intermediate_values=trial.intermediate_values or [],
        user_attrs=trial.user_attrs or {},
        is_pruned=trial.is_pruned,
        pruned_step=trial.pruned_step,
        started_at=trial.started_at,
        completed_at=trial.completed_at,
        duration_seconds=trial.duration_seconds,
        error_message=trial.error_message,
        created_at=trial.created_at
    )


@router.get("", response_model=List[TrialResponse])
async def list_trials(
    study_id: Optional[UUID] = Query(None),
    status: Optional[str] = Query(None),
    is_pruned: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List trials."""
    query = select(Trial)
    
    if study_id:
        query = query.where(Trial.study_id == study_id)
    if status:
        query = query.where(Trial.status == status)
    if is_pruned is not None:
        query = query.where(Trial.is_pruned == is_pruned)
    
    query = query.order_by(Trial.trial_number)
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    trials = result.scalars().all()
    
    return [
        TrialResponse(
            id=t.id,
            study_id=t.study_id,
            run_id=t.run_id,
            trial_number=t.trial_number,
            params=t.params or {},
            status=t.status,
            objective_value=t.objective_value,
            intermediate_values=t.intermediate_values or [],
            user_attrs=t.user_attrs or {},
            is_pruned=t.is_pruned,
            pruned_step=t.pruned_step,
            started_at=t.started_at,
            completed_at=t.completed_at,
            duration_seconds=t.duration_seconds,
            error_message=t.error_message,
            created_at=t.created_at
        )
        for t in trials
    ]


@router.get("/next/{study_id}")
async def get_next_trial(
    study_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get next trial to run."""
    # Pop from pending queue
    trial_id = await redis_client.pop_pending_trial(study_id)
    
    if not trial_id:
        # Check database
        result = await db.execute(
            select(Trial)
            .where(and_(Trial.study_id == study_id, Trial.status == "waiting"))
            .order_by(Trial.trial_number)
            .limit(1)
        )
        trial = result.scalar_one_or_none()
        
        if not trial:
            return {"trial": None, "message": "No pending trials"}
        
        trial_id = str(trial.id)
    
    # Get trial details
    result = await db.execute(
        select(Trial).where(Trial.id == UUID(trial_id))
    )
    trial = result.scalar_one_or_none()
    
    if trial:
        return {
            "trial_id": str(trial.id),
            "trial_number": trial.trial_number,
            "params": trial.params
        }
    
    return {"trial": None}


@router.get("/{trial_id}", response_model=TrialResponse)
async def get_trial(
    trial_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get trial by ID."""
    result = await db.execute(
        select(Trial).where(Trial.id == trial_id)
    )
    trial = result.scalar_one_or_none()
    
    if not trial:
        raise HTTPException(status_code=404, detail="Trial not found")
    
    return TrialResponse(
        id=trial.id,
        study_id=trial.study_id,
        run_id=trial.run_id,
        trial_number=trial.trial_number,
        params=trial.params or {},
        status=trial.status,
        objective_value=trial.objective_value,
        intermediate_values=trial.intermediate_values or [],
        user_attrs=trial.user_attrs or {},
        is_pruned=trial.is_pruned,
        pruned_step=trial.pruned_step,
        started_at=trial.started_at,
        completed_at=trial.completed_at,
        duration_seconds=trial.duration_seconds,
        error_message=trial.error_message,
        created_at=trial.created_at
    )


@router.post("/{trial_id}/start")
async def start_trial(
    trial_id: UUID = Path(...),
    run_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Start a trial."""
    result = await db.execute(
        select(Trial).where(Trial.id == trial_id)
    )
    trial = result.scalar_one_or_none()
    
    if not trial:
        raise HTTPException(status_code=404, detail="Trial not found")
    
    if trial.status != "waiting":
        raise HTTPException(status_code=400, detail=f"Trial not in waiting status: {trial.status}")
    
    trial.status = "running"
    trial.started_at = datetime.utcnow()
    if run_id:
        trial.run_id = run_id
    
    await db.commit()
    
    await redis_client.set_trial_status(trial_id, "running")
    
    return {"trial_id": str(trial_id), "status": "running"}


@router.post("/{trial_id}/complete")
async def complete_trial(
    trial_id: UUID = Path(...),
    objective_value: float = Query(...),
    db: AsyncSession = Depends(get_db)
):
    """Complete a trial with objective value."""
    result = await db.execute(
        select(Trial).where(Trial.id == trial_id)
    )
    trial = result.scalar_one_or_none()
    
    if not trial:
        raise HTTPException(status_code=404, detail="Trial not found")
    
    trial.status = "completed"
    trial.objective_value = objective_value
    trial.completed_at = datetime.utcnow()
    
    if trial.started_at:
        trial.duration_seconds = (trial.completed_at - trial.started_at).total_seconds()
    
    await db.commit()
    
    # Update study best if applicable
    study_result = await db.execute(
        select(HyperparameterStudy).where(HyperparameterStudy.id == trial.study_id)
    )
    study = study_result.scalar_one_or_none()
    
    if study:
        update_best = False
        if study.best_value is None:
            update_best = True
        elif study.direction == "minimize" and objective_value < study.best_value:
            update_best = True
        elif study.direction == "maximize" and objective_value > study.best_value:
            update_best = True
        
        if update_best:
            study.best_trial_id = trial_id
            study.best_value = objective_value
            study.best_params = trial.params
            study.updated_at = datetime.utcnow()
        
        study.completed_trials += 1
        await db.commit()
        
        await redis_client.set_study_status(
            study.id, study.status, study.best_value, study.best_params
        )
    
    await redis_client.set_trial_status(trial_id, "completed", objective_value)
    
    return {
        "trial_id": str(trial_id),
        "status": "completed",
        "objective_value": objective_value
    }


@router.post("/{trial_id}/fail")
async def fail_trial(
    trial_id: UUID = Path(...),
    error_message: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Mark trial as failed."""
    result = await db.execute(
        select(Trial).where(Trial.id == trial_id)
    )
    trial = result.scalar_one_or_none()
    
    if not trial:
        raise HTTPException(status_code=404, detail="Trial not found")
    
    trial.status = "failed"
    trial.error_message = error_message
    trial.completed_at = datetime.utcnow()
    
    if trial.started_at:
        trial.duration_seconds = (trial.completed_at - trial.started_at).total_seconds()
    
    await db.commit()
    
    await redis_client.set_trial_status(trial_id, "failed")
    
    return {"trial_id": str(trial_id), "status": "failed"}


@router.post("/{trial_id}/prune")
async def prune_trial(
    trial_id: UUID = Path(...),
    step: int = Query(...),
    db: AsyncSession = Depends(get_db)
):
    """Prune a trial."""
    result = await db.execute(
        select(Trial).where(Trial.id == trial_id)
    )
    trial = result.scalar_one_or_none()
    
    if not trial:
        raise HTTPException(status_code=404, detail="Trial not found")
    
    trial.status = "pruned"
    trial.is_pruned = True
    trial.pruned_step = step
    trial.completed_at = datetime.utcnow()
    
    if trial.started_at:
        trial.duration_seconds = (trial.completed_at - trial.started_at).total_seconds()
    
    await db.commit()
    
    await redis_client.set_trial_status(trial_id, "pruned")
    
    return {"trial_id": str(trial_id), "status": "pruned", "pruned_step": step}


@router.post("/{trial_id}/intermediate")
async def log_intermediate_value(
    trial_id: UUID = Path(...),
    data: IntermediateValueLog = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Log intermediate value for pruning decisions."""
    result = await db.execute(
        select(Trial).where(Trial.id == trial_id)
    )
    trial = result.scalar_one_or_none()
    
    if not trial:
        raise HTTPException(status_code=404, detail="Trial not found")
    
    if trial.status != "running":
        raise HTTPException(status_code=400, detail="Trial not running")
    
    intermediate = trial.intermediate_values or []
    intermediate.append({
        "step": data.step,
        "value": data.value,
        "timestamp": datetime.utcnow().isoformat()
    })
    trial.intermediate_values = intermediate
    
    await db.commit()
    
    return {"trial_id": str(trial_id), "step": data.step, "value": data.value}


@router.get("/{trial_id}/should-prune")
async def should_prune_trial(
    trial_id: UUID = Path(...),
    step: int = Query(...),
    db: AsyncSession = Depends(get_db)
):
    """Check if trial should be pruned."""
    result = await db.execute(
        select(Trial).where(Trial.id == trial_id)
    )
    trial = result.scalar_one_or_none()
    
    if not trial:
        raise HTTPException(status_code=404, detail="Trial not found")
    
    # Get study
    study_result = await db.execute(
        select(HyperparameterStudy).where(HyperparameterStudy.id == trial.study_id)
    )
    study = study_result.scalar_one_or_none()
    
    if not study or not study.pruning_enabled:
        return {"should_prune": False}
    
    # Check warmup
    if step < study.pruning_warmup_steps:
        return {"should_prune": False}
    
    # Get current intermediate value
    current_value = None
    for iv in (trial.intermediate_values or []):
        if iv.get("step") == step:
            current_value = iv.get("value")
            break
    
    if current_value is None:
        return {"should_prune": False}
    
    # Get completed trials' values at this step (simplified median pruning)
    completed_result = await db.execute(
        select(Trial)
        .where(and_(
            Trial.study_id == trial.study_id,
            Trial.status == "completed"
        ))
    )
    completed_trials = completed_result.scalars().all()
    
    values_at_step = []
    for ct in completed_trials:
        for iv in (ct.intermediate_values or []):
            if iv.get("step") == step:
                values_at_step.append(iv.get("value"))
                break
    
    if len(values_at_step) < 3:
        return {"should_prune": False}
    
    # Calculate median
    sorted_values = sorted(values_at_step)
    median = sorted_values[len(sorted_values) // 2]
    
    # Check if should prune
    should_prune = False
    if study.direction == "minimize" and current_value > median:
        should_prune = True
    elif study.direction == "maximize" and current_value < median:
        should_prune = True
    
    return {
        "should_prune": should_prune,
        "current_value": current_value,
        "median": median,
        "step": step
    }


@router.put("/{trial_id}/attrs")
async def update_trial_attrs(
    trial_id: UUID = Path(...),
    attrs: Dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Update trial user attributes."""
    result = await db.execute(
        select(Trial).where(Trial.id == trial_id)
    )
    trial = result.scalar_one_or_none()
    
    if not trial:
        raise HTTPException(status_code=404, detail="Trial not found")
    
    user_attrs = trial.user_attrs or {}
    user_attrs.update(attrs)
    trial.user_attrs = user_attrs
    
    await db.commit()
    
    return {"trial_id": str(trial_id), "user_attrs": user_attrs}


@router.get("/study/{study_id}/best")
async def get_best_trial(
    study_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get best trial for a study."""
    study_result = await db.execute(
        select(HyperparameterStudy).where(HyperparameterStudy.id == study_id)
    )
    study = study_result.scalar_one_or_none()
    
    if not study:
        raise HTTPException(status_code=404, detail="Study not found")
    
    if not study.best_trial_id:
        return {"best_trial": None}
    
    trial_result = await db.execute(
        select(Trial).where(Trial.id == study.best_trial_id)
    )
    trial = trial_result.scalar_one_or_none()
    
    if not trial:
        return {"best_trial": None}
    
    return {
        "best_trial": {
            "trial_id": str(trial.id),
            "trial_number": trial.trial_number,
            "params": trial.params,
            "objective_value": trial.objective_value
        }
    }
