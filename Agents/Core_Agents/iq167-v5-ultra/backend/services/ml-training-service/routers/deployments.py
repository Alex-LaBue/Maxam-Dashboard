"""
IQ-167 V5.0 ULTRA - ML Training Service
Deployments Router - Model deployment and serving management
"""

import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services.deployment_service import deployment_service

logger = logging.getLogger(__name__)
router = APIRouter()


# ============================================================
# Schemas
# ============================================================

class ResourceConfig(BaseModel):
    """Resource configuration for deployment."""
    cpu_cores: float = Field(default=2.0, ge=0.5, le=32, description="CPU cores")
    memory_gb: float = Field(default=4.0, ge=1.0, le=128, description="Memory in GB")
    gpu_count: int = Field(default=0, ge=0, le=8, description="Number of GPUs")
    gpu_type: Optional[str] = Field(None, description="GPU type: t4, v100, a100")
    replicas: int = Field(default=1, ge=1, le=100, description="Number of replicas")
    min_replicas: int = Field(default=1, ge=0, le=100, description="Min replicas for autoscaling")
    max_replicas: int = Field(default=10, ge=1, le=100, description="Max replicas for autoscaling")


class ServingConfig(BaseModel):
    """Serving configuration."""
    batch_size: int = Field(default=1, ge=1, le=1024, description="Inference batch size")
    max_batch_latency_ms: int = Field(default=100, ge=1, le=5000, description="Max batch latency")
    timeout_seconds: int = Field(default=30, ge=1, le=300, description="Request timeout")
    max_concurrent_requests: int = Field(default=100, ge=1, le=10000, description="Max concurrent requests")
    enable_caching: bool = Field(default=True, description="Enable response caching")
    cache_ttl_seconds: int = Field(default=60, ge=0, le=3600, description="Cache TTL")


class DeploymentCreate(BaseModel):
    """Create a new deployment."""
    model_version_id: UUID = Field(..., description="Model version to deploy")
    name: str = Field(..., min_length=1, max_length=255, description="Deployment name")
    stage: str = Field(default="staging", description="Stage: staging, canary, production, shadow")
    resources: ResourceConfig = Field(default_factory=ResourceConfig)
    serving_config: ServingConfig = Field(default_factory=ServingConfig)
    traffic_percent: int = Field(default=100, ge=0, le=100, description="Traffic percentage")
    auto_rollback: bool = Field(default=True, description="Auto rollback on errors")
    health_check_path: str = Field(default="/health", description="Health check endpoint")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")


class DeploymentUpdate(BaseModel):
    """Update deployment."""
    resources: Optional[ResourceConfig] = None
    serving_config: Optional[ServingConfig] = None
    traffic_percent: Optional[int] = Field(None, ge=0, le=100)
    auto_rollback: Optional[bool] = None
    metadata: Optional[Dict[str, Any]] = None


class CanaryConfig(BaseModel):
    """Canary deployment configuration."""
    initial_traffic_percent: int = Field(default=5, ge=1, le=50)
    increment_percent: int = Field(default=10, ge=1, le=50)
    increment_interval_minutes: int = Field(default=30, ge=5, le=1440)
    success_threshold: float = Field(default=0.99, ge=0.9, le=1.0)
    error_threshold: float = Field(default=0.01, ge=0.0, le=0.1)
    latency_threshold_ms: int = Field(default=500, ge=10, le=10000)
    min_samples: int = Field(default=100, ge=10, le=10000)


class ABTestConfig(BaseModel):
    """A/B test configuration."""
    variant_name: str = Field(..., description="Variant name")
    traffic_percent: int = Field(default=50, ge=1, le=99)
    duration_hours: int = Field(default=168, ge=1, le=720)
    primary_metric: str = Field(default="accuracy", description="Primary metric to compare")
    success_threshold: float = Field(default=0.05, ge=0.01, le=0.5, description="Min improvement %")


class DeploymentResponse(BaseModel):
    """Deployment response."""
    id: UUID
    name: str
    model_version_id: UUID
    model_name: str
    model_version: str
    agent_type: str
    stage: str
    status: str
    resources: Dict[str, Any]
    serving_config: Dict[str, Any]
    traffic_percent: int
    endpoint_url: Optional[str]
    health_status: str
    replicas_ready: int
    replicas_total: int
    avg_latency_ms: Optional[float]
    requests_per_second: Optional[float]
    error_rate: Optional[float]
    created_at: datetime
    updated_at: datetime
    deployed_at: Optional[datetime]


class DeploymentMetricsResponse(BaseModel):
    """Deployment metrics."""
    deployment_id: UUID
    time_range: str
    total_requests: int
    successful_requests: int
    error_count: int
    avg_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    requests_per_second: float
    error_rate: float
    cpu_utilization: float
    memory_utilization: float
    gpu_utilization: Optional[float]


class RollbackResponse(BaseModel):
    """Rollback response."""
    success: bool
    previous_version_id: UUID
    new_version_id: UUID
    message: str


# ============================================================
# Deployment CRUD Endpoints
# ============================================================

@router.post("", response_model=DeploymentResponse, status_code=201)
async def create_deployment(
    deployment: DeploymentCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Create a new model deployment."""
    try:
        result = await deployment_service.create_deployment(
            db=db,
            model_version_id=deployment.model_version_id,
            name=deployment.name,
            stage=deployment.stage,
            resources=deployment.resources.dict(),
            serving_config=deployment.serving_config.dict(),
            traffic_percent=deployment.traffic_percent,
            auto_rollback=deployment.auto_rollback,
            health_check_path=deployment.health_check_path,
            metadata=deployment.metadata
        )
        
        # Start deployment process in background
        background_tasks.add_task(
            deployment_service.deploy_model,
            db,
            result["id"]
        )
        
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to create deployment: {e}")
        raise HTTPException(status_code=500, detail="Failed to create deployment")


@router.get("", response_model=List[DeploymentResponse])
async def list_deployments(
    stage: Optional[str] = Query(None, description="Filter by stage"),
    status: Optional[str] = Query(None, description="Filter by status"),
    agent_type: Optional[str] = Query(None, description="Filter by agent type"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List all deployments."""
    try:
        deployments = await deployment_service.list_deployments(
            db=db,
            stage=stage,
            status=status,
            agent_type=agent_type,
            skip=skip,
            limit=limit
        )
        return deployments
    except Exception as e:
        logger.error(f"Failed to list deployments: {e}")
        raise HTTPException(status_code=500, detail="Failed to list deployments")


@router.get("/{deployment_id}", response_model=DeploymentResponse)
async def get_deployment(
    deployment_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get deployment by ID."""
    deployment = await deployment_service.get_deployment(db, deployment_id)
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    return deployment


@router.put("/{deployment_id}", response_model=DeploymentResponse)
async def update_deployment(
    deployment_id: UUID,
    update: DeploymentUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a deployment."""
    try:
        result = await deployment_service.update_deployment(
            db=db,
            deployment_id=deployment_id,
            **update.dict(exclude_unset=True)
        )
        if not result:
            raise HTTPException(status_code=404, detail="Deployment not found")
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{deployment_id}", status_code=204)
async def delete_deployment(
    deployment_id: UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Delete a deployment."""
    deployment = await deployment_service.get_deployment(db, deployment_id)
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    # Undeploy in background
    background_tasks.add_task(
        deployment_service.undeploy_model,
        db,
        deployment_id
    )
    
    return None


# ============================================================
# Deployment Lifecycle Endpoints
# ============================================================

@router.post("/{deployment_id}/scale")
async def scale_deployment(
    deployment_id: UUID,
    replicas: int = Query(..., ge=0, le=100, description="Target replicas"),
    db: AsyncSession = Depends(get_db)
):
    """Scale deployment replicas."""
    try:
        result = await deployment_service.scale_deployment(db, deployment_id, replicas)
        if not result:
            raise HTTPException(status_code=404, detail="Deployment not found")
        return {"success": True, "replicas": replicas, "message": f"Scaling to {replicas} replicas"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{deployment_id}/pause")
async def pause_deployment(
    deployment_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Pause a deployment (scale to 0)."""
    result = await deployment_service.pause_deployment(db, deployment_id)
    if not result:
        raise HTTPException(status_code=404, detail="Deployment not found")
    return {"success": True, "message": "Deployment paused"}


@router.post("/{deployment_id}/resume")
async def resume_deployment(
    deployment_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Resume a paused deployment."""
    result = await deployment_service.resume_deployment(db, deployment_id)
    if not result:
        raise HTTPException(status_code=404, detail="Deployment not found")
    return {"success": True, "message": "Deployment resumed"}


@router.post("/{deployment_id}/rollback", response_model=RollbackResponse)
async def rollback_deployment(
    deployment_id: UUID,
    version_id: Optional[UUID] = Query(None, description="Specific version to rollback to"),
    background_tasks: BackgroundTasks = None,
    db: AsyncSession = Depends(get_db)
):
    """Rollback deployment to previous version."""
    try:
        result = await deployment_service.rollback_deployment(
            db=db,
            deployment_id=deployment_id,
            target_version_id=version_id
        )
        if not result:
            raise HTTPException(status_code=404, detail="Deployment not found")
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{deployment_id}/promote")
async def promote_deployment(
    deployment_id: UUID,
    target_stage: str = Query(..., description="Target stage: staging, canary, production"),
    db: AsyncSession = Depends(get_db)
):
    """Promote deployment to next stage."""
    try:
        result = await deployment_service.promote_deployment(
            db=db,
            deployment_id=deployment_id,
            target_stage=target_stage
        )
        if not result:
            raise HTTPException(status_code=404, detail="Deployment not found")
        return {"success": True, "new_stage": target_stage, "message": f"Promoted to {target_stage}"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ============================================================
# Canary & A/B Testing Endpoints
# ============================================================

@router.post("/{deployment_id}/canary", response_model=DeploymentResponse)
async def start_canary_deployment(
    deployment_id: UUID,
    config: CanaryConfig,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Start canary deployment."""
    try:
        result = await deployment_service.start_canary(
            db=db,
            deployment_id=deployment_id,
            config=config.dict()
        )
        
        # Start canary analysis in background
        background_tasks.add_task(
            deployment_service.run_canary_analysis,
            db,
            deployment_id
        )
        
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{deployment_id}/canary/status")
async def get_canary_status(
    deployment_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get canary deployment status."""
    status = await deployment_service.get_canary_status(db, deployment_id)
    if not status:
        raise HTTPException(status_code=404, detail="No canary deployment found")
    return status


@router.post("/{deployment_id}/canary/promote")
async def promote_canary(
    deployment_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Promote canary to full production."""
    try:
        result = await deployment_service.promote_canary(db, deployment_id)
        return {"success": True, "message": "Canary promoted to production", "deployment": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{deployment_id}/canary/abort")
async def abort_canary(
    deployment_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Abort canary deployment."""
    try:
        result = await deployment_service.abort_canary(db, deployment_id)
        return {"success": True, "message": "Canary aborted", "deployment": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{deployment_id}/ab-test", response_model=Dict[str, Any])
async def start_ab_test(
    deployment_id: UUID,
    config: ABTestConfig,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Start A/B test with another model version."""
    try:
        result = await deployment_service.start_ab_test(
            db=db,
            deployment_id=deployment_id,
            config=config.dict()
        )
        
        background_tasks.add_task(
            deployment_service.run_ab_analysis,
            db,
            result["test_id"]
        )
        
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{deployment_id}/ab-test/results")
async def get_ab_test_results(
    deployment_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get A/B test results."""
    results = await deployment_service.get_ab_test_results(db, deployment_id)
    if not results:
        raise HTTPException(status_code=404, detail="No A/B test found")
    return results


# ============================================================
# Deployment Metrics & Health
# ============================================================

@router.get("/{deployment_id}/metrics", response_model=DeploymentMetricsResponse)
async def get_deployment_metrics(
    deployment_id: UUID,
    time_range: str = Query("1h", description="Time range: 5m, 15m, 1h, 6h, 24h, 7d"),
    db: AsyncSession = Depends(get_db)
):
    """Get deployment performance metrics."""
    metrics = await deployment_service.get_metrics(db, deployment_id, time_range)
    if not metrics:
        raise HTTPException(status_code=404, detail="Deployment not found")
    return metrics


@router.get("/{deployment_id}/health")
async def get_deployment_health(
    deployment_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get deployment health status."""
    health = await deployment_service.get_health(db, deployment_id)
    if not health:
        raise HTTPException(status_code=404, detail="Deployment not found")
    return health


@router.get("/{deployment_id}/logs")
async def get_deployment_logs(
    deployment_id: UUID,
    lines: int = Query(100, ge=1, le=10000),
    since: Optional[datetime] = Query(None, description="Logs since timestamp"),
    db: AsyncSession = Depends(get_db)
):
    """Get deployment logs."""
    logs = await deployment_service.get_logs(db, deployment_id, lines, since)
    if logs is None:
        raise HTTPException(status_code=404, detail="Deployment not found")
    return {"logs": logs, "deployment_id": str(deployment_id)}


@router.get("/{deployment_id}/events")
async def get_deployment_events(
    deployment_id: UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """Get deployment events."""
    events = await deployment_service.get_events(db, deployment_id, skip, limit)
    if events is None:
        raise HTTPException(status_code=404, detail="Deployment not found")
    return {"events": events, "deployment_id": str(deployment_id)}


# ============================================================
# Shadow Deployments
# ============================================================

@router.post("/{deployment_id}/shadow", response_model=DeploymentResponse)
async def create_shadow_deployment(
    deployment_id: UUID,
    model_version_id: UUID = Query(..., description="Model version to shadow test"),
    traffic_percent: int = Query(100, ge=1, le=100, description="Traffic to duplicate"),
    db: AsyncSession = Depends(get_db)
):
    """Create a shadow deployment for testing."""
    try:
        result = await deployment_service.create_shadow(
            db=db,
            source_deployment_id=deployment_id,
            model_version_id=model_version_id,
            traffic_percent=traffic_percent
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{deployment_id}/shadow/comparison")
async def get_shadow_comparison(
    deployment_id: UUID,
    time_range: str = Query("1h", description="Time range"),
    db: AsyncSession = Depends(get_db)
):
    """Compare shadow deployment with production."""
    comparison = await deployment_service.get_shadow_comparison(db, deployment_id, time_range)
    if not comparison:
        raise HTTPException(status_code=404, detail="No shadow deployment found")
    return comparison


# ============================================================
# Deployment Analytics
# ============================================================

@router.get("/analytics/overview")
async def get_deployments_overview(
    db: AsyncSession = Depends(get_db)
):
    """Get overview of all deployments."""
    return await deployment_service.get_overview(db)


@router.get("/analytics/agents")
async def get_agent_deployment_status(
    db: AsyncSession = Depends(get_db)
):
    """Get deployment status for all agents."""
    return await deployment_service.get_agent_status(db)
