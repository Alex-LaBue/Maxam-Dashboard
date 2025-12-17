"""
IQ-167 V5.0 ULTRA - ML Training Service
Hyperparameters Router - Hyperparameter optimization and tuning
"""

import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, Field, validator
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services.hyperparameter_service import hyperparameter_service

logger = logging.getLogger(__name__)
router = APIRouter()


# ============================================================
# Schemas
# ============================================================

class HyperparameterSpace(BaseModel):
    """Definition of a hyperparameter search space."""
    name: str = Field(..., description="Parameter name")
    param_type: str = Field(..., description="Type: float, int, categorical, loguniform")
    low: Optional[float] = Field(None, description="Lower bound for numeric")
    high: Optional[float] = Field(None, description="Upper bound for numeric")
    choices: Optional[List[Any]] = Field(None, description="Choices for categorical")
    log_scale: bool = Field(default=False, description="Use log scale for sampling")
    step: Optional[float] = Field(None, description="Step size for discrete values")
    default: Optional[Any] = Field(None, description="Default value")
    
    @validator("param_type")
    def validate_param_type(cls, v):
        valid_types = ["float", "int", "categorical", "loguniform", "choice"]
        if v not in valid_types:
            raise ValueError(f"param_type must be one of {valid_types}")
        return v


class HPOStudyCreate(BaseModel):
    """Create a hyperparameter optimization study."""
    name: str = Field(..., min_length=1, max_length=255, description="Study name")
    description: Optional[str] = Field(None)
    agent_type: str = Field(..., description="Agent type to optimize")
    model_type: str = Field(..., description="Model architecture")
    objective_metric: str = Field(default="validation_loss", description="Metric to optimize")
    direction: str = Field(default="minimize", description="minimize or maximize")
    search_space: List[HyperparameterSpace] = Field(..., min_items=1, description="Parameter search space")
    search_algorithm: str = Field(default="tpe", description="Algorithm: tpe, random, grid, cmaes, nsgaii")
    n_trials: int = Field(default=100, ge=1, le=10000, description="Number of trials")
    timeout_hours: Optional[float] = Field(None, ge=0.1, le=720, description="Max runtime in hours")
    early_stopping_patience: int = Field(default=20, ge=0, description="Trials without improvement before stop")
    pruning_enabled: bool = Field(default=True, description="Enable Optuna pruning")
    sampler_config: Dict[str, Any] = Field(default_factory=dict, description="Sampler configuration")
    resources_per_trial: Dict[str, Any] = Field(
        default_factory=lambda: {"cpu": 2, "memory_gb": 8, "gpu": 0},
        description="Resources per trial"
    )
    
    @validator("direction")
    def validate_direction(cls, v):
        if v not in ["minimize", "maximize"]:
            raise ValueError("direction must be 'minimize' or 'maximize'")
        return v


class HPOStudyUpdate(BaseModel):
    """Update study."""
    description: Optional[str] = None
    n_trials: Optional[int] = Field(None, ge=1)
    timeout_hours: Optional[float] = Field(None, ge=0.1)
    early_stopping_patience: Optional[int] = Field(None, ge=0)
    pruning_enabled: Optional[bool] = None


class TrialResult(BaseModel):
    """Trial result for manual submission."""
    trial_id: UUID
    params: Dict[str, Any]
    metrics: Dict[str, float]
    status: str = Field(default="completed", description="completed, failed, pruned")
    duration_seconds: Optional[float] = None


class HPOStudyResponse(BaseModel):
    """HPO study response."""
    id: UUID
    name: str
    description: Optional[str]
    agent_type: str
    model_type: str
    objective_metric: str
    direction: str
    search_space: List[Dict[str, Any]]
    search_algorithm: str
    n_trials: int
    completed_trials: int
    best_trial_id: Optional[UUID]
    best_value: Optional[float]
    best_params: Optional[Dict[str, Any]]
    status: str
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    elapsed_hours: Optional[float]
    created_at: datetime


class TrialResponse(BaseModel):
    """Trial response."""
    id: UUID
    study_id: UUID
    trial_number: int
    params: Dict[str, Any]
    value: Optional[float]
    intermediate_values: List[float]
    status: str
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_seconds: Optional[float]
    user_attrs: Dict[str, Any]


class OptimizationResult(BaseModel):
    """Optimization result summary."""
    study_id: UUID
    best_trial_id: UUID
    best_value: float
    best_params: Dict[str, Any]
    improvement_over_default: Optional[float]
    total_trials: int
    successful_trials: int
    pareto_front: Optional[List[Dict[str, Any]]]
    parameter_importance: Dict[str, float]


# ============================================================
# Study CRUD Endpoints
# ============================================================

@router.post("/studies", response_model=HPOStudyResponse, status_code=201)
async def create_study(
    study: HPOStudyCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new HPO study."""
    try:
        result = await hyperparameter_service.create_study(
            db=db,
            name=study.name,
            description=study.description,
            agent_type=study.agent_type,
            model_type=study.model_type,
            objective_metric=study.objective_metric,
            direction=study.direction,
            search_space=[s.dict() for s in study.search_space],
            search_algorithm=study.search_algorithm,
            n_trials=study.n_trials,
            timeout_hours=study.timeout_hours,
            early_stopping_patience=study.early_stopping_patience,
            pruning_enabled=study.pruning_enabled,
            sampler_config=study.sampler_config,
            resources_per_trial=study.resources_per_trial
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to create study: {e}")
        raise HTTPException(status_code=500, detail="Failed to create study")


@router.get("/studies", response_model=List[HPOStudyResponse])
async def list_studies(
    agent_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List HPO studies."""
    studies = await hyperparameter_service.list_studies(
        db=db,
        agent_type=agent_type,
        status=status,
        skip=skip,
        limit=limit
    )
    return studies


@router.get("/studies/{study_id}", response_model=HPOStudyResponse)
async def get_study(
    study_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get study by ID."""
    study = await hyperparameter_service.get_study(db, study_id)
    if not study:
        raise HTTPException(status_code=404, detail="Study not found")
    return study


@router.put("/studies/{study_id}", response_model=HPOStudyResponse)
async def update_study(
    study_id: UUID,
    update: HPOStudyUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a study."""
    try:
        result = await hyperparameter_service.update_study(
            db=db,
            study_id=study_id,
            **update.dict(exclude_unset=True)
        )
        if not result:
            raise HTTPException(status_code=404, detail="Study not found")
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/studies/{study_id}", status_code=204)
async def delete_study(
    study_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Delete a study."""
    success = await hyperparameter_service.delete_study(db, study_id)
    if not success:
        raise HTTPException(status_code=404, detail="Study not found")


# ============================================================
# Study Execution Endpoints
# ============================================================

@router.post("/studies/{study_id}/start", response_model=HPOStudyResponse)
async def start_study(
    study_id: UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Start optimization for a study."""
    try:
        study = await hyperparameter_service.get_study(db, study_id)
        if not study:
            raise HTTPException(status_code=404, detail="Study not found")
        
        if study["status"] == "running":
            raise HTTPException(status_code=400, detail="Study is already running")
        
        # Start optimization in background
        background_tasks.add_task(
            hyperparameter_service.run_optimization,
            db,
            study_id
        )
        
        # Update status
        result = await hyperparameter_service.update_study(
            db, study_id, status="running"
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/studies/{study_id}/pause")
async def pause_study(
    study_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Pause a running study."""
    result = await hyperparameter_service.pause_study(db, study_id)
    if not result:
        raise HTTPException(status_code=404, detail="Study not found")
    return {"success": True, "message": "Study paused"}


@router.post("/studies/{study_id}/resume")
async def resume_study(
    study_id: UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Resume a paused study."""
    try:
        result = await hyperparameter_service.resume_study(db, study_id)
        if not result:
            raise HTTPException(status_code=404, detail="Study not found")
        
        background_tasks.add_task(
            hyperparameter_service.run_optimization,
            db,
            study_id
        )
        
        return {"success": True, "message": "Study resumed"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/studies/{study_id}/stop")
async def stop_study(
    study_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Stop a study."""
    result = await hyperparameter_service.stop_study(db, study_id)
    if not result:
        raise HTTPException(status_code=404, detail="Study not found")
    return {"success": True, "message": "Study stopped"}


# ============================================================
# Trial Endpoints
# ============================================================

@router.get("/studies/{study_id}/trials", response_model=List[TrialResponse])
async def list_trials(
    study_id: UUID,
    status: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db)
):
    """List trials for a study."""
    trials = await hyperparameter_service.list_trials(
        db=db,
        study_id=study_id,
        status=status,
        skip=skip,
        limit=limit
    )
    return trials


@router.get("/studies/{study_id}/trials/{trial_id}", response_model=TrialResponse)
async def get_trial(
    study_id: UUID,
    trial_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get trial by ID."""
    trial = await hyperparameter_service.get_trial(db, study_id, trial_id)
    if not trial:
        raise HTTPException(status_code=404, detail="Trial not found")
    return trial


@router.post("/studies/{study_id}/trials", response_model=TrialResponse, status_code=201)
async def submit_trial_result(
    study_id: UUID,
    result: TrialResult,
    db: AsyncSession = Depends(get_db)
):
    """Submit a trial result (for external optimization)."""
    try:
        trial = await hyperparameter_service.submit_trial(
            db=db,
            study_id=study_id,
            trial_id=result.trial_id,
            params=result.params,
            metrics=result.metrics,
            status=result.status,
            duration_seconds=result.duration_seconds
        )
        return trial
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/studies/{study_id}/best-trial", response_model=TrialResponse)
async def get_best_trial(
    study_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get the best trial from a study."""
    trial = await hyperparameter_service.get_best_trial(db, study_id)
    if not trial:
        raise HTTPException(status_code=404, detail="No completed trials found")
    return trial


@router.post("/trials/{trial_id}/prune")
async def prune_trial(
    trial_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Mark a trial for pruning."""
    result = await hyperparameter_service.prune_trial(db, trial_id)
    if not result:
        raise HTTPException(status_code=404, detail="Trial not found")
    return {"success": True, "message": "Trial pruned"}


# ============================================================
# Analysis Endpoints
# ============================================================

@router.get("/studies/{study_id}/importance")
async def get_parameter_importance(
    study_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get parameter importance analysis."""
    importance = await hyperparameter_service.get_parameter_importance(db, study_id)
    if not importance:
        raise HTTPException(status_code=404, detail="Study not found or no completed trials")
    return importance


@router.get("/studies/{study_id}/optimization-history")
async def get_optimization_history(
    study_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get optimization history for visualization."""
    history = await hyperparameter_service.get_optimization_history(db, study_id)
    if not history:
        raise HTTPException(status_code=404, detail="Study not found")
    return history


@router.get("/studies/{study_id}/parallel-coordinate")
async def get_parallel_coordinate_data(
    study_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get data for parallel coordinate plot."""
    data = await hyperparameter_service.get_parallel_coordinate_data(db, study_id)
    if not data:
        raise HTTPException(status_code=404, detail="Study not found")
    return data


@router.get("/studies/{study_id}/contour")
async def get_contour_plot_data(
    study_id: UUID,
    param_x: str = Query(..., description="X-axis parameter"),
    param_y: str = Query(..., description="Y-axis parameter"),
    db: AsyncSession = Depends(get_db)
):
    """Get data for contour plot."""
    data = await hyperparameter_service.get_contour_data(
        db, study_id, param_x, param_y
    )
    if not data:
        raise HTTPException(status_code=404, detail="Study not found or invalid parameters")
    return data


@router.get("/studies/{study_id}/slice")
async def get_slice_plot_data(
    study_id: UUID,
    param_name: str = Query(..., description="Parameter to slice"),
    db: AsyncSession = Depends(get_db)
):
    """Get data for slice plot."""
    data = await hyperparameter_service.get_slice_data(db, study_id, param_name)
    if not data:
        raise HTTPException(status_code=404, detail="Study not found or invalid parameter")
    return data


# ============================================================
# Results & Export
# ============================================================

@router.get("/studies/{study_id}/results", response_model=OptimizationResult)
async def get_study_results(
    study_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get comprehensive optimization results."""
    results = await hyperparameter_service.get_results(db, study_id)
    if not results:
        raise HTTPException(status_code=404, detail="Study not found or not completed")
    return results


@router.post("/studies/{study_id}/apply-best")
async def apply_best_params(
    study_id: UUID,
    create_model_version: bool = Query(True, description="Create new model version"),
    db: AsyncSession = Depends(get_db)
):
    """Apply best parameters to create a new model."""
    try:
        result = await hyperparameter_service.apply_best_params(
            db=db,
            study_id=study_id,
            create_model_version=create_model_version
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/studies/{study_id}/export")
async def export_study(
    study_id: UUID,
    format: str = Query("json", description="Export format: json, csv, yaml"),
    db: AsyncSession = Depends(get_db)
):
    """Export study data."""
    data = await hyperparameter_service.export_study(db, study_id, format)
    if not data:
        raise HTTPException(status_code=404, detail="Study not found")
    return data


# ============================================================
# Search Space Templates
# ============================================================

@router.get("/templates")
async def list_search_space_templates():
    """List available search space templates for different model types."""
    templates = {
        "transformer": [
            {"name": "learning_rate", "param_type": "loguniform", "low": 1e-6, "high": 1e-3},
            {"name": "num_layers", "param_type": "int", "low": 2, "high": 12},
            {"name": "hidden_size", "param_type": "categorical", "choices": [128, 256, 512, 768, 1024]},
            {"name": "num_attention_heads", "param_type": "categorical", "choices": [4, 8, 12, 16]},
            {"name": "dropout", "param_type": "float", "low": 0.0, "high": 0.5},
            {"name": "batch_size", "param_type": "categorical", "choices": [16, 32, 64, 128]},
            {"name": "warmup_steps", "param_type": "int", "low": 100, "high": 2000},
        ],
        "lstm": [
            {"name": "learning_rate", "param_type": "loguniform", "low": 1e-5, "high": 1e-2},
            {"name": "hidden_size", "param_type": "categorical", "choices": [64, 128, 256, 512]},
            {"name": "num_layers", "param_type": "int", "low": 1, "high": 4},
            {"name": "dropout", "param_type": "float", "low": 0.0, "high": 0.5},
            {"name": "bidirectional", "param_type": "categorical", "choices": [True, False]},
            {"name": "batch_size", "param_type": "categorical", "choices": [32, 64, 128, 256]},
        ],
        "gradient_boosting": [
            {"name": "n_estimators", "param_type": "int", "low": 100, "high": 2000},
            {"name": "max_depth", "param_type": "int", "low": 3, "high": 15},
            {"name": "learning_rate", "param_type": "loguniform", "low": 0.01, "high": 0.3},
            {"name": "subsample", "param_type": "float", "low": 0.5, "high": 1.0},
            {"name": "colsample_bytree", "param_type": "float", "low": 0.5, "high": 1.0},
            {"name": "min_child_weight", "param_type": "int", "low": 1, "high": 10},
            {"name": "reg_alpha", "param_type": "loguniform", "low": 1e-8, "high": 10.0},
            {"name": "reg_lambda", "param_type": "loguniform", "low": 1e-8, "high": 10.0},
        ],
        "random_forest": [
            {"name": "n_estimators", "param_type": "int", "low": 100, "high": 1000},
            {"name": "max_depth", "param_type": "int", "low": 5, "high": 50},
            {"name": "min_samples_split", "param_type": "int", "low": 2, "high": 20},
            {"name": "min_samples_leaf", "param_type": "int", "low": 1, "high": 10},
            {"name": "max_features", "param_type": "categorical", "choices": ["sqrt", "log2", 0.5, 0.7, 0.9]},
        ],
        "cnn": [
            {"name": "learning_rate", "param_type": "loguniform", "low": 1e-5, "high": 1e-2},
            {"name": "num_conv_layers", "param_type": "int", "low": 2, "high": 6},
            {"name": "filters_base", "param_type": "categorical", "choices": [16, 32, 64]},
            {"name": "kernel_size", "param_type": "categorical", "choices": [3, 5, 7]},
            {"name": "dropout", "param_type": "float", "low": 0.0, "high": 0.5},
            {"name": "batch_norm", "param_type": "categorical", "choices": [True, False]},
            {"name": "batch_size", "param_type": "categorical", "choices": [16, 32, 64, 128]},
        ]
    }
    return templates


@router.get("/algorithms")
async def list_search_algorithms():
    """List available search algorithms."""
    algorithms = {
        "tpe": {
            "name": "Tree-structured Parzen Estimator",
            "description": "Bayesian optimization using TPE. Good default choice.",
            "best_for": "General hyperparameter optimization",
            "pros": ["Efficient", "Handles conditional parameters", "Good for mixed types"],
            "cons": ["May converge slowly with many parameters"]
        },
        "random": {
            "name": "Random Search",
            "description": "Random sampling from search space.",
            "best_for": "Initial exploration, baseline comparison",
            "pros": ["Simple", "Parallelizable", "No prior assumptions"],
            "cons": ["Less efficient than guided search"]
        },
        "grid": {
            "name": "Grid Search",
            "description": "Exhaustive search over parameter grid.",
            "best_for": "Small discrete search spaces",
            "pros": ["Complete coverage", "Reproducible"],
            "cons": ["Exponential scaling", "Not for continuous params"]
        },
        "cmaes": {
            "name": "CMA-ES",
            "description": "Covariance Matrix Adaptation Evolution Strategy.",
            "best_for": "Continuous parameters, neural network tuning",
            "pros": ["Good for continuous spaces", "Handles correlations"],
            "cons": ["Requires many evaluations", "Only continuous params"]
        },
        "nsgaii": {
            "name": "NSGA-II",
            "description": "Multi-objective optimization using genetic algorithm.",
            "best_for": "Multiple competing objectives",
            "pros": ["Pareto front", "Multiple objectives"],
            "cons": ["Requires more evaluations", "Complex interpretation"]
        }
    }
    return algorithms
