"""
IQ-167 V5.0 ULTRA - ML Training Service
Pipelines Router - Training pipeline management and orchestration
"""

import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services.pipeline_service import pipeline_service

logger = logging.getLogger(__name__)
router = APIRouter()


# ============================================================
# Schemas
# ============================================================

class PipelineStageConfig(BaseModel):
    """Configuration for a pipeline stage."""
    name: str = Field(..., description="Stage name")
    stage_type: str = Field(..., description="Type: data_prep, feature_eng, training, evaluation, deployment")
    config: Dict[str, Any] = Field(default_factory=dict, description="Stage-specific configuration")
    dependencies: List[str] = Field(default_factory=list, description="Dependent stage names")
    timeout_seconds: int = Field(default=3600, description="Stage timeout")
    retry_count: int = Field(default=3, description="Retry attempts on failure")
    resources: Optional[Dict[str, Any]] = Field(None, description="Resource requirements")


class PipelineCreate(BaseModel):
    """Create a new training pipeline."""
    name: str = Field(..., min_length=1, max_length=255, description="Pipeline name")
    description: Optional[str] = Field(None, description="Pipeline description")
    agent_type: str = Field(..., description="Agent type: sentiment, fundamental, technical, liquidity, portfolio, risk, master")
    stages: List[PipelineStageConfig] = Field(..., min_items=1, description="Pipeline stages")
    schedule: Optional[str] = Field(None, description="Cron schedule for automatic runs")
    config: Dict[str, Any] = Field(default_factory=dict, description="Global pipeline configuration")
    notifications: Optional[Dict[str, Any]] = Field(None, description="Notification settings")


class PipelineUpdate(BaseModel):
    """Update pipeline."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    stages: Optional[List[PipelineStageConfig]] = None
    schedule: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    notifications: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class PipelineRunCreate(BaseModel):
    """Create a pipeline run."""
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Run parameters")
    trigger_type: str = Field(default="manual", description="Trigger: manual, scheduled, api")
    priority: int = Field(default=5, ge=1, le=10, description="Run priority (1=highest)")


class PipelineResponse(BaseModel):
    """Pipeline response."""
    id: UUID
    name: str
    description: Optional[str]
    agent_type: str
    stages: List[Dict[str, Any]]
    schedule: Optional[str]
    config: Dict[str, Any]
    is_active: bool
    version: int
    total_runs: int
    successful_runs: int
    avg_duration_seconds: Optional[float]
    last_run_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class PipelineRunResponse(BaseModel):
    """Pipeline run response."""
    id: UUID
    pipeline_id: UUID
    pipeline_name: str
    status: str
    trigger_type: str
    parameters: Dict[str, Any]
    stages_completed: int
    total_stages: int
    current_stage: Optional[str]
    progress_percent: float
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_seconds: Optional[float]
    error_message: Optional[str]
    metrics: Dict[str, Any]
    artifacts: List[Dict[str, Any]]
    created_at: datetime


class StageRunResponse(BaseModel):
    """Stage run response."""
    id: UUID
    stage_name: str
    stage_type: str
    status: str
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_seconds: Optional[float]
    input_artifacts: List[str]
    output_artifacts: List[str]
    metrics: Dict[str, Any]
    logs_url: Optional[str]
    error_message: Optional[str]


# ============================================================
# Pipeline CRUD Endpoints
# ============================================================

@router.post("", response_model=PipelineResponse, status_code=201)
async def create_pipeline(
    pipeline: PipelineCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new training pipeline."""
    try:
        result = await pipeline_service.create_pipeline(
            db=db,
            name=pipeline.name,
            description=pipeline.description,
            agent_type=pipeline.agent_type,
            stages=[s.dict() for s in pipeline.stages],
            schedule=pipeline.schedule,
            config=pipeline.config,
            notifications=pipeline.notifications
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to create pipeline: {e}")
        raise HTTPException(status_code=500, detail="Failed to create pipeline")


@router.get("", response_model=List[PipelineResponse])
async def list_pipelines(
    agent_type: Optional[str] = Query(None, description="Filter by agent type"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List all pipelines."""
    try:
        pipelines = await pipeline_service.list_pipelines(
            db=db,
            agent_type=agent_type,
            is_active=is_active,
            skip=skip,
            limit=limit
        )
        return pipelines
    except Exception as e:
        logger.error(f"Failed to list pipelines: {e}")
        raise HTTPException(status_code=500, detail="Failed to list pipelines")


@router.get("/{pipeline_id}", response_model=PipelineResponse)
async def get_pipeline(
    pipeline_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get pipeline by ID."""
    pipeline = await pipeline_service.get_pipeline(db, pipeline_id)
    if not pipeline:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    return pipeline


@router.put("/{pipeline_id}", response_model=PipelineResponse)
async def update_pipeline(
    pipeline_id: UUID,
    update: PipelineUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a pipeline."""
    try:
        result = await pipeline_service.update_pipeline(
            db=db,
            pipeline_id=pipeline_id,
            **update.dict(exclude_unset=True)
        )
        if not result:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{pipeline_id}", status_code=204)
async def delete_pipeline(
    pipeline_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Delete a pipeline."""
    success = await pipeline_service.delete_pipeline(db, pipeline_id)
    if not success:
        raise HTTPException(status_code=404, detail="Pipeline not found")


# ============================================================
# Pipeline Run Endpoints
# ============================================================

@router.post("/{pipeline_id}/runs", response_model=PipelineRunResponse, status_code=201)
async def trigger_pipeline_run(
    pipeline_id: UUID,
    run_config: PipelineRunCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Trigger a new pipeline run."""
    try:
        # Create the run
        run = await pipeline_service.create_run(
            db=db,
            pipeline_id=pipeline_id,
            parameters=run_config.parameters,
            trigger_type=run_config.trigger_type,
            priority=run_config.priority
        )
        
        # Execute asynchronously
        background_tasks.add_task(
            pipeline_service.execute_run,
            db,
            run["id"]
        )
        
        return run
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to trigger pipeline run: {e}")
        raise HTTPException(status_code=500, detail="Failed to trigger pipeline run")


@router.get("/{pipeline_id}/runs", response_model=List[PipelineRunResponse])
async def list_pipeline_runs(
    pipeline_id: UUID,
    status: Optional[str] = Query(None, description="Filter by status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List runs for a pipeline."""
    try:
        runs = await pipeline_service.list_runs(
            db=db,
            pipeline_id=pipeline_id,
            status=status,
            skip=skip,
            limit=limit
        )
        return runs
    except Exception as e:
        logger.error(f"Failed to list pipeline runs: {e}")
        raise HTTPException(status_code=500, detail="Failed to list pipeline runs")


@router.get("/runs/{run_id}", response_model=PipelineRunResponse)
async def get_pipeline_run(
    run_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get pipeline run by ID."""
    run = await pipeline_service.get_run(db, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Pipeline run not found")
    return run


@router.get("/runs/{run_id}/stages", response_model=List[StageRunResponse])
async def get_run_stages(
    run_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get stages for a pipeline run."""
    stages = await pipeline_service.get_run_stages(db, run_id)
    return stages


@router.post("/runs/{run_id}/cancel", response_model=PipelineRunResponse)
async def cancel_pipeline_run(
    run_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Cancel a running pipeline."""
    try:
        result = await pipeline_service.cancel_run(db, run_id)
        if not result:
            raise HTTPException(status_code=404, detail="Pipeline run not found")
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/runs/{run_id}/retry", response_model=PipelineRunResponse)
async def retry_pipeline_run(
    run_id: UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Retry a failed pipeline run."""
    try:
        run = await pipeline_service.retry_run(db, run_id)
        if not run:
            raise HTTPException(status_code=404, detail="Pipeline run not found")
        
        background_tasks.add_task(
            pipeline_service.execute_run,
            db,
            run["id"]
        )
        
        return run
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ============================================================
# Pipeline Templates
# ============================================================

@router.get("/templates", response_model=List[Dict[str, Any]])
async def list_pipeline_templates():
    """List available pipeline templates for different agent types."""
    templates = [
        {
            "name": "sentiment_agent_pipeline",
            "agent_type": "sentiment",
            "description": "Standard training pipeline for Sentiment Agent",
            "stages": [
                {"name": "data_collection", "stage_type": "data_prep", "config": {"sources": ["twitter", "reddit", "news"]}},
                {"name": "text_preprocessing", "stage_type": "data_prep", "config": {"tokenizer": "roberta"}},
                {"name": "feature_extraction", "stage_type": "feature_eng", "config": {"embeddings": "sentence-transformers"}},
                {"name": "model_training", "stage_type": "training", "config": {"model": "finbert", "epochs": 10}},
                {"name": "evaluation", "stage_type": "evaluation", "config": {"metrics": ["accuracy", "f1", "auc"]}},
                {"name": "deployment", "stage_type": "deployment", "config": {"canary": True}}
            ]
        },
        {
            "name": "technical_agent_pipeline",
            "agent_type": "technical",
            "description": "Standard training pipeline for Technical Agent",
            "stages": [
                {"name": "ohlcv_collection", "stage_type": "data_prep", "config": {"timeframes": ["1m", "5m", "15m", "1h", "4h", "1d"]}},
                {"name": "indicator_calculation", "stage_type": "feature_eng", "config": {"indicators": 50}},
                {"name": "pattern_detection", "stage_type": "feature_eng", "config": {"patterns": ["head_shoulders", "double_top"]}},
                {"name": "model_training", "stage_type": "training", "config": {"model": "lstm_attention", "sequence_length": 100}},
                {"name": "backtesting", "stage_type": "evaluation", "config": {"period": "1Y"}},
                {"name": "deployment", "stage_type": "deployment", "config": {"ab_test": True}}
            ]
        },
        {
            "name": "fundamental_agent_pipeline",
            "agent_type": "fundamental",
            "description": "Standard training pipeline for Fundamental Agent",
            "stages": [
                {"name": "onchain_data", "stage_type": "data_prep", "config": {"chains": ["solana", "ethereum"]}},
                {"name": "protocol_metrics", "stage_type": "data_prep", "config": {"metrics": ["tvl", "revenue", "users"]}},
                {"name": "valuation_features", "stage_type": "feature_eng", "config": {"models": ["nvt", "mvrv"]}},
                {"name": "model_training", "stage_type": "training", "config": {"model": "gradient_boost"}},
                {"name": "evaluation", "stage_type": "evaluation", "config": {"metrics": ["mae", "mse", "r2"]}},
                {"name": "deployment", "stage_type": "deployment", "config": {}}
            ]
        },
        {
            "name": "risk_agent_pipeline",
            "agent_type": "risk",
            "description": "Standard training pipeline for Risk Agent",
            "stages": [
                {"name": "risk_data", "stage_type": "data_prep", "config": {"types": ["var", "volatility", "correlation"]}},
                {"name": "risk_features", "stage_type": "feature_eng", "config": {"lookback": 252}},
                {"name": "model_training", "stage_type": "training", "config": {"model": "garch", "var_method": "historical"}},
                {"name": "stress_testing", "stage_type": "evaluation", "config": {"scenarios": ["2008", "2020", "black_swan"]}},
                {"name": "deployment", "stage_type": "deployment", "config": {"critical": True}}
            ]
        },
        {
            "name": "portfolio_agent_pipeline",
            "agent_type": "portfolio",
            "description": "Standard training pipeline for Portfolio Agent",
            "stages": [
                {"name": "returns_data", "stage_type": "data_prep", "config": {"assets": 50}},
                {"name": "covariance_estimation", "stage_type": "feature_eng", "config": {"method": "ledoit_wolf"}},
                {"name": "optimization_training", "stage_type": "training", "config": {"method": "mean_variance", "constraints": True}},
                {"name": "backtesting", "stage_type": "evaluation", "config": {"benchmark": "spy"}},
                {"name": "deployment", "stage_type": "deployment", "config": {}}
            ]
        },
        {
            "name": "liquidity_agent_pipeline",
            "agent_type": "liquidity",
            "description": "Standard training pipeline for Liquidity Agent",
            "stages": [
                {"name": "orderbook_data", "stage_type": "data_prep", "config": {"depth": 100, "venues": 10}},
                {"name": "liquidity_features", "stage_type": "feature_eng", "config": {"metrics": ["spread", "depth", "impact"]}},
                {"name": "model_training", "stage_type": "training", "config": {"model": "random_forest"}},
                {"name": "simulation", "stage_type": "evaluation", "config": {"order_sizes": [1000, 10000, 100000]}},
                {"name": "deployment", "stage_type": "deployment", "config": {}}
            ]
        },
        {
            "name": "master_agent_pipeline",
            "agent_type": "master",
            "description": "Standard training pipeline for Master Integration Agent",
            "stages": [
                {"name": "signal_aggregation", "stage_type": "data_prep", "config": {"agents": 6}},
                {"name": "conflict_features", "stage_type": "feature_eng", "config": {}},
                {"name": "ensemble_training", "stage_type": "training", "config": {"model": "meta_learner"}},
                {"name": "simulation", "stage_type": "evaluation", "config": {"mode": "paper_trade"}},
                {"name": "deployment", "stage_type": "deployment", "config": {"requires_approval": True}}
            ]
        }
    ]
    return templates


@router.post("/from-template/{template_name}", response_model=PipelineResponse, status_code=201)
async def create_pipeline_from_template(
    template_name: str,
    name: str = Query(..., description="Pipeline name"),
    description: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Create a pipeline from a template."""
    try:
        result = await pipeline_service.create_from_template(
            db=db,
            template_name=template_name,
            name=name,
            description=description
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ============================================================
# Pipeline Analytics
# ============================================================

@router.get("/{pipeline_id}/analytics")
async def get_pipeline_analytics(
    pipeline_id: UUID,
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db)
):
    """Get analytics for a pipeline."""
    analytics = await pipeline_service.get_analytics(db, pipeline_id, days)
    if not analytics:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    return analytics


@router.get("/analytics/overview")
async def get_pipelines_overview(
    db: AsyncSession = Depends(get_db)
):
    """Get overview analytics for all pipelines."""
    return await pipeline_service.get_overview_analytics(db)
