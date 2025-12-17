"""
IQ-167 V5.0 ULTRA - Model Registry Service
Deployments Router - Model deployment management.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func, update

from database import get_db
from models import Model, ModelVersion, ModelDeployment
from config import settings

router = APIRouter(prefix="/deployments", tags=["Model Deployments"])


# ================================================================
# Request/Response Schemas
# ================================================================

class ResourceConfig(BaseModel):
    """Resource configuration for deployment."""
    cpu_request: str = Field(default="500m")
    cpu_limit: str = Field(default="2")
    memory_request: str = Field(default="1Gi")
    memory_limit: str = Field(default="4Gi")
    gpu_count: int = Field(default=0)
    gpu_type: Optional[str] = None


class ScalingConfig(BaseModel):
    """Auto-scaling configuration."""
    min_replicas: int = Field(default=1, ge=0)
    max_replicas: int = Field(default=10, ge=1)
    target_cpu_utilization: int = Field(default=80, ge=1, le=100)
    target_memory_utilization: int = Field(default=80, ge=1, le=100)
    scale_down_delay_seconds: int = Field(default=300)


class DeploymentCreate(BaseModel):
    """Deployment creation request."""
    version_id: UUID
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    target: str = Field(default="kubernetes", description="Deployment target")
    environment: str = Field(default="staging", description="staging, production")
    replicas: int = Field(default=2, ge=1, le=20)
    resources: ResourceConfig = Field(default_factory=ResourceConfig)
    scaling: Optional[ScalingConfig] = None
    serving_protocol: str = Field(default="rest")
    batch_size: int = Field(default=32, ge=1)
    timeout_ms: int = Field(default=5000, ge=100)
    config: Dict[str, Any] = Field(default_factory=dict)
    labels: Dict[str, str] = Field(default_factory=dict)


class DeploymentUpdate(BaseModel):
    """Deployment update request."""
    description: Optional[str] = None
    replicas: Optional[int] = None
    resources: Optional[ResourceConfig] = None
    scaling: Optional[ScalingConfig] = None
    batch_size: Optional[int] = None
    timeout_ms: Optional[int] = None
    config: Optional[Dict[str, Any]] = None
    labels: Optional[Dict[str, str]] = None


class DeploymentResponse(BaseModel):
    """Deployment response."""
    id: UUID
    version_id: UUID
    model_id: UUID
    name: str
    description: Optional[str]
    target: str
    environment: str
    status: str
    replicas: int
    ready_replicas: int
    resources: Dict[str, Any]
    scaling: Optional[Dict[str, Any]]
    serving_protocol: str
    batch_size: int
    timeout_ms: int
    endpoint_url: Optional[str]
    config: Dict[str, Any]
    labels: Dict[str, str]
    created_at: datetime
    updated_at: datetime
    deployed_at: Optional[datetime]

    class Config:
        from_attributes = True


class DeploymentStatusResponse(BaseModel):
    """Deployment status response."""
    deployment_id: UUID
    name: str
    status: str
    replicas: int
    ready_replicas: int
    available_replicas: int
    conditions: List[Dict[str, Any]]
    events: List[Dict[str, Any]]


# ================================================================
# Endpoints
# ================================================================

@router.post("", response_model=DeploymentResponse, status_code=201)
async def create_deployment(
    data: DeploymentCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new model deployment."""
    # Validate target
    if data.target not in settings.DEPLOYMENT_TARGETS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid target: {data.target}. Valid: {settings.DEPLOYMENT_TARGETS}"
        )
    
    # Validate protocol
    if data.serving_protocol not in settings.SERVING_PROTOCOLS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid protocol: {data.serving_protocol}. Valid: {settings.SERVING_PROTOCOLS}"
        )
    
    # Verify version exists and is in appropriate stage
    version_result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == data.version_id)
    )
    version = version_result.scalar_one_or_none()
    
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    
    if data.environment == "production" and version.stage != "production":
        raise HTTPException(
            status_code=400,
            detail="Only production-stage versions can be deployed to production environment"
        )
    
    # Check existing deployment limit
    count_result = await db.execute(
        select(func.count(ModelDeployment.id))
        .where(ModelDeployment.version_id == data.version_id)
    )
    current_count = count_result.scalar()
    
    if current_count >= settings.MAX_DEPLOYMENTS_PER_MODEL:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum deployments ({settings.MAX_DEPLOYMENTS_PER_MODEL}) reached for this version"
        )
    
    # Check name uniqueness
    existing = await db.execute(
        select(ModelDeployment).where(ModelDeployment.name == data.name)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"Deployment '{data.name}' already exists")
    
    deployment = ModelDeployment(
        id=uuid4(),
        version_id=data.version_id,
        model_id=version.model_id,
        name=data.name,
        description=data.description,
        target=data.target,
        environment=data.environment,
        status="pending",
        replicas=data.replicas,
        ready_replicas=0,
        resources=data.resources.model_dump(),
        scaling=data.scaling.model_dump() if data.scaling else None,
        serving_protocol=data.serving_protocol,
        batch_size=data.batch_size,
        timeout_ms=data.timeout_ms,
        config=data.config,
        labels=data.labels,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(deployment)
    await db.commit()
    await db.refresh(deployment)
    
    return DeploymentResponse(
        id=deployment.id,
        version_id=deployment.version_id,
        model_id=deployment.model_id,
        name=deployment.name,
        description=deployment.description,
        target=deployment.target,
        environment=deployment.environment,
        status=deployment.status,
        replicas=deployment.replicas,
        ready_replicas=deployment.ready_replicas,
        resources=deployment.resources or {},
        scaling=deployment.scaling,
        serving_protocol=deployment.serving_protocol,
        batch_size=deployment.batch_size,
        timeout_ms=deployment.timeout_ms,
        endpoint_url=deployment.endpoint_url,
        config=deployment.config or {},
        labels=deployment.labels or {},
        created_at=deployment.created_at,
        updated_at=deployment.updated_at,
        deployed_at=deployment.deployed_at
    )


@router.get("", response_model=List[DeploymentResponse])
async def list_deployments(
    model_id: Optional[UUID] = Query(None),
    version_id: Optional[UUID] = Query(None),
    target: Optional[str] = Query(None),
    environment: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List deployments with filters."""
    query = select(ModelDeployment)
    
    if model_id:
        query = query.where(ModelDeployment.model_id == model_id)
    if version_id:
        query = query.where(ModelDeployment.version_id == version_id)
    if target:
        query = query.where(ModelDeployment.target == target)
    if environment:
        query = query.where(ModelDeployment.environment == environment)
    if status:
        query = query.where(ModelDeployment.status == status)
    
    query = query.order_by(ModelDeployment.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    deployments = result.scalars().all()
    
    return [
        DeploymentResponse(
            id=d.id,
            version_id=d.version_id,
            model_id=d.model_id,
            name=d.name,
            description=d.description,
            target=d.target,
            environment=d.environment,
            status=d.status,
            replicas=d.replicas,
            ready_replicas=d.ready_replicas,
            resources=d.resources or {},
            scaling=d.scaling,
            serving_protocol=d.serving_protocol,
            batch_size=d.batch_size,
            timeout_ms=d.timeout_ms,
            endpoint_url=d.endpoint_url,
            config=d.config or {},
            labels=d.labels or {},
            created_at=d.created_at,
            updated_at=d.updated_at,
            deployed_at=d.deployed_at
        )
        for d in deployments
    ]


@router.get("/{deployment_id}", response_model=DeploymentResponse)
async def get_deployment(
    deployment_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get deployment by ID."""
    result = await db.execute(
        select(ModelDeployment).where(ModelDeployment.id == deployment_id)
    )
    deployment = result.scalar_one_or_none()
    
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    return DeploymentResponse(
        id=deployment.id,
        version_id=deployment.version_id,
        model_id=deployment.model_id,
        name=deployment.name,
        description=deployment.description,
        target=deployment.target,
        environment=deployment.environment,
        status=deployment.status,
        replicas=deployment.replicas,
        ready_replicas=deployment.ready_replicas,
        resources=deployment.resources or {},
        scaling=deployment.scaling,
        serving_protocol=deployment.serving_protocol,
        batch_size=deployment.batch_size,
        timeout_ms=deployment.timeout_ms,
        endpoint_url=deployment.endpoint_url,
        config=deployment.config or {},
        labels=deployment.labels or {},
        created_at=deployment.created_at,
        updated_at=deployment.updated_at,
        deployed_at=deployment.deployed_at
    )


@router.put("/{deployment_id}", response_model=DeploymentResponse)
async def update_deployment(
    deployment_id: UUID = Path(...),
    data: DeploymentUpdate = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Update deployment configuration."""
    result = await db.execute(
        select(ModelDeployment).where(ModelDeployment.id == deployment_id)
    )
    deployment = result.scalar_one_or_none()
    
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    update_data = data.model_dump(exclude_unset=True)
    
    # Handle nested objects
    if "resources" in update_data and update_data["resources"]:
        update_data["resources"] = update_data["resources"].model_dump() if hasattr(update_data["resources"], 'model_dump') else update_data["resources"]
    if "scaling" in update_data and update_data["scaling"]:
        update_data["scaling"] = update_data["scaling"].model_dump() if hasattr(update_data["scaling"], 'model_dump') else update_data["scaling"]
    
    for key, value in update_data.items():
        setattr(deployment, key, value)
    
    deployment.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(deployment)
    
    return DeploymentResponse(
        id=deployment.id,
        version_id=deployment.version_id,
        model_id=deployment.model_id,
        name=deployment.name,
        description=deployment.description,
        target=deployment.target,
        environment=deployment.environment,
        status=deployment.status,
        replicas=deployment.replicas,
        ready_replicas=deployment.ready_replicas,
        resources=deployment.resources or {},
        scaling=deployment.scaling,
        serving_protocol=deployment.serving_protocol,
        batch_size=deployment.batch_size,
        timeout_ms=deployment.timeout_ms,
        endpoint_url=deployment.endpoint_url,
        config=deployment.config or {},
        labels=deployment.labels or {},
        created_at=deployment.created_at,
        updated_at=deployment.updated_at,
        deployed_at=deployment.deployed_at
    )


@router.delete("/{deployment_id}")
async def delete_deployment(
    deployment_id: UUID = Path(...),
    force: bool = Query(False),
    db: AsyncSession = Depends(get_db)
):
    """Delete a deployment."""
    result = await db.execute(
        select(ModelDeployment).where(ModelDeployment.id == deployment_id)
    )
    deployment = result.scalar_one_or_none()
    
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    if deployment.status == "running" and not force:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete running deployment. Use force=true or stop first."
        )
    
    await db.delete(deployment)
    await db.commit()
    
    return {"message": f"Deployment {deployment_id} deleted"}


# ================================================================
# Deployment Lifecycle
# ================================================================

@router.post("/{deployment_id}/deploy")
async def deploy(
    deployment_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Deploy the model to target environment."""
    result = await db.execute(
        select(ModelDeployment).where(ModelDeployment.id == deployment_id)
    )
    deployment = result.scalar_one_or_none()
    
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    if deployment.status not in ["pending", "stopped", "failed"]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot deploy from status: {deployment.status}"
        )
    
    # Update status
    deployment.status = "deploying"
    deployment.updated_at = datetime.utcnow()
    
    await db.commit()
    
    # In production, this would:
    # 1. Generate Kubernetes manifests or deployment config
    # 2. Apply to cluster
    # 3. Monitor rollout
    
    # Simulate deployment completion
    deployment.status = "running"
    deployment.ready_replicas = deployment.replicas
    deployment.deployed_at = datetime.utcnow()
    deployment.endpoint_url = f"http://{deployment.name}.models.svc.cluster.local"
    deployment.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(deployment)
    
    return {
        "deployment_id": str(deployment_id),
        "status": deployment.status,
        "endpoint_url": deployment.endpoint_url,
        "message": "Deployment initiated"
    }


@router.post("/{deployment_id}/stop")
async def stop_deployment(
    deployment_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Stop a running deployment."""
    result = await db.execute(
        select(ModelDeployment).where(ModelDeployment.id == deployment_id)
    )
    deployment = result.scalar_one_or_none()
    
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    if deployment.status != "running":
        raise HTTPException(status_code=400, detail="Deployment is not running")
    
    deployment.status = "stopping"
    deployment.updated_at = datetime.utcnow()
    
    await db.commit()
    
    # Simulate stop completion
    deployment.status = "stopped"
    deployment.ready_replicas = 0
    deployment.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"deployment_id": str(deployment_id), "status": "stopped"}


@router.post("/{deployment_id}/restart")
async def restart_deployment(
    deployment_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Restart a deployment."""
    result = await db.execute(
        select(ModelDeployment).where(ModelDeployment.id == deployment_id)
    )
    deployment = result.scalar_one_or_none()
    
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    deployment.status = "restarting"
    deployment.ready_replicas = 0
    deployment.updated_at = datetime.utcnow()
    
    await db.commit()
    
    # Simulate restart completion
    deployment.status = "running"
    deployment.ready_replicas = deployment.replicas
    deployment.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"deployment_id": str(deployment_id), "status": "running"}


@router.post("/{deployment_id}/scale")
async def scale_deployment(
    deployment_id: UUID = Path(...),
    replicas: int = Query(..., ge=0, le=20),
    db: AsyncSession = Depends(get_db)
):
    """Scale deployment replicas."""
    result = await db.execute(
        select(ModelDeployment).where(ModelDeployment.id == deployment_id)
    )
    deployment = result.scalar_one_or_none()
    
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    old_replicas = deployment.replicas
    deployment.replicas = replicas
    deployment.ready_replicas = replicas if deployment.status == "running" else 0
    deployment.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {
        "deployment_id": str(deployment_id),
        "old_replicas": old_replicas,
        "new_replicas": replicas
    }


# ================================================================
# Status and Health
# ================================================================

@router.get("/{deployment_id}/status", response_model=DeploymentStatusResponse)
async def get_deployment_status(
    deployment_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get detailed deployment status."""
    result = await db.execute(
        select(ModelDeployment).where(ModelDeployment.id == deployment_id)
    )
    deployment = result.scalar_one_or_none()
    
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    # In production, this would query Kubernetes API
    return DeploymentStatusResponse(
        deployment_id=deployment.id,
        name=deployment.name,
        status=deployment.status,
        replicas=deployment.replicas,
        ready_replicas=deployment.ready_replicas,
        available_replicas=deployment.ready_replicas,
        conditions=[
            {
                "type": "Available",
                "status": "True" if deployment.status == "running" else "False",
                "reason": "MinimumReplicasAvailable" if deployment.status == "running" else "Unavailable",
                "last_update": deployment.updated_at.isoformat()
            }
        ],
        events=[]
    )


@router.get("/{deployment_id}/logs")
async def get_deployment_logs(
    deployment_id: UUID = Path(...),
    tail: int = Query(100, ge=1, le=1000),
    container: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Get deployment logs."""
    result = await db.execute(
        select(ModelDeployment).where(ModelDeployment.id == deployment_id)
    )
    deployment = result.scalar_one_or_none()
    
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    # In production, this would fetch logs from Kubernetes/container runtime
    return {
        "deployment_id": str(deployment_id),
        "logs": f"[Logs for deployment {deployment.name}]\n...",
        "tail": tail
    }


# ================================================================
# Rolling Updates
# ================================================================

@router.post("/{deployment_id}/rollout")
async def rollout_update(
    deployment_id: UUID = Path(...),
    version_id: UUID = Query(..., description="New model version to deploy"),
    strategy: str = Query("rolling", description="rolling, blue-green, canary"),
    db: AsyncSession = Depends(get_db)
):
    """Perform rolling update to new model version."""
    result = await db.execute(
        select(ModelDeployment).where(ModelDeployment.id == deployment_id)
    )
    deployment = result.scalar_one_or_none()
    
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    # Verify new version
    version_result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == version_id)
    )
    version = version_result.scalar_one_or_none()
    
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    
    old_version = deployment.version_id
    deployment.version_id = version_id
    deployment.status = "updating"
    deployment.updated_at = datetime.utcnow()
    
    await db.commit()
    
    # Simulate rollout completion
    deployment.status = "running"
    deployment.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {
        "deployment_id": str(deployment_id),
        "old_version_id": str(old_version),
        "new_version_id": str(version_id),
        "strategy": strategy,
        "status": "completed"
    }


@router.post("/{deployment_id}/rollback")
async def rollback_deployment(
    deployment_id: UUID = Path(...),
    revision: int = Query(None, description="Revision to rollback to"),
    db: AsyncSession = Depends(get_db)
):
    """Rollback deployment to previous version."""
    result = await db.execute(
        select(ModelDeployment).where(ModelDeployment.id == deployment_id)
    )
    deployment = result.scalar_one_or_none()
    
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    deployment.status = "rolling_back"
    deployment.updated_at = datetime.utcnow()
    
    await db.commit()
    
    # Simulate rollback completion
    deployment.status = "running"
    deployment.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {
        "deployment_id": str(deployment_id),
        "status": "rolled_back",
        "revision": revision or "previous"
    }
