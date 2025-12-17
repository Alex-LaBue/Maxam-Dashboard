"""
IQ-167 V5.0 ULTRA - Model Registry Service
Serving Router - Model serving configuration and management.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func

from database import get_db
from models import Model, ModelVersion, ModelDeployment, ServingConfig
from config import settings

router = APIRouter(prefix="/serving", tags=["Model Serving"])


# ================================================================
# Request/Response Schemas
# ================================================================

class ServingConfigCreate(BaseModel):
    """Serving configuration creation."""
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    version_id: UUID
    runtime: str = Field(default="triton")
    protocol: str = Field(default="rest")
    batch_size: int = Field(default=32, ge=1, le=1024)
    max_batch_latency_ms: int = Field(default=100, ge=1)
    timeout_ms: int = Field(default=5000, ge=100)
    max_concurrent_requests: int = Field(default=100, ge=1)
    enable_batching: bool = Field(default=True)
    enable_caching: bool = Field(default=False)
    cache_ttl_seconds: int = Field(default=300, ge=0)
    warmup_requests: int = Field(default=0, ge=0)
    preprocessing: Optional[Dict[str, Any]] = None
    postprocessing: Optional[Dict[str, Any]] = None
    environment_vars: Dict[str, str] = Field(default_factory=dict)
    labels: Dict[str, str] = Field(default_factory=dict)


class ServingConfigUpdate(BaseModel):
    """Serving configuration update."""
    description: Optional[str] = None
    batch_size: Optional[int] = None
    max_batch_latency_ms: Optional[int] = None
    timeout_ms: Optional[int] = None
    max_concurrent_requests: Optional[int] = None
    enable_batching: Optional[bool] = None
    enable_caching: Optional[bool] = None
    cache_ttl_seconds: Optional[int] = None
    preprocessing: Optional[Dict[str, Any]] = None
    postprocessing: Optional[Dict[str, Any]] = None
    environment_vars: Optional[Dict[str, str]] = None


class ServingConfigResponse(BaseModel):
    """Serving configuration response."""
    id: UUID
    name: str
    description: Optional[str]
    version_id: UUID
    runtime: str
    protocol: str
    batch_size: int
    max_batch_latency_ms: int
    timeout_ms: int
    max_concurrent_requests: int
    enable_batching: bool
    enable_caching: bool
    cache_ttl_seconds: int
    warmup_requests: int
    preprocessing: Optional[Dict[str, Any]]
    postprocessing: Optional[Dict[str, Any]]
    environment_vars: Dict[str, str]
    labels: Dict[str, str]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ServingStatsResponse(BaseModel):
    """Serving statistics response."""
    version_id: UUID
    total_requests: int
    successful_requests: int
    failed_requests: int
    avg_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    requests_per_second: float
    batch_efficiency: float


# ================================================================
# Serving Configuration Endpoints
# ================================================================

@router.post("/configs", response_model=ServingConfigResponse, status_code=201)
async def create_serving_config(
    data: ServingConfigCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new serving configuration."""
    # Verify version exists
    version_result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == data.version_id)
    )
    version = version_result.scalar_one_or_none()
    
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    
    # Check name uniqueness
    existing = await db.execute(
        select(ServingConfig).where(ServingConfig.name == data.name)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"Serving config '{data.name}' already exists")
    
    config = ServingConfig(
        id=uuid4(),
        name=data.name,
        description=data.description,
        version_id=data.version_id,
        runtime=data.runtime,
        protocol=data.protocol,
        batch_size=data.batch_size,
        max_batch_latency_ms=data.max_batch_latency_ms,
        timeout_ms=data.timeout_ms,
        max_concurrent_requests=data.max_concurrent_requests,
        enable_batching=data.enable_batching,
        enable_caching=data.enable_caching,
        cache_ttl_seconds=data.cache_ttl_seconds,
        warmup_requests=data.warmup_requests,
        preprocessing=data.preprocessing,
        postprocessing=data.postprocessing,
        environment_vars=data.environment_vars,
        labels=data.labels,
        is_active=True,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(config)
    await db.commit()
    await db.refresh(config)
    
    return ServingConfigResponse(
        id=config.id,
        name=config.name,
        description=config.description,
        version_id=config.version_id,
        runtime=config.runtime,
        protocol=config.protocol,
        batch_size=config.batch_size,
        max_batch_latency_ms=config.max_batch_latency_ms,
        timeout_ms=config.timeout_ms,
        max_concurrent_requests=config.max_concurrent_requests,
        enable_batching=config.enable_batching,
        enable_caching=config.enable_caching,
        cache_ttl_seconds=config.cache_ttl_seconds,
        warmup_requests=config.warmup_requests,
        preprocessing=config.preprocessing,
        postprocessing=config.postprocessing,
        environment_vars=config.environment_vars or {},
        labels=config.labels or {},
        is_active=config.is_active,
        created_at=config.created_at,
        updated_at=config.updated_at
    )


@router.get("/configs", response_model=List[ServingConfigResponse])
async def list_serving_configs(
    version_id: Optional[UUID] = Query(None),
    runtime: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List serving configurations."""
    query = select(ServingConfig)
    
    if version_id:
        query = query.where(ServingConfig.version_id == version_id)
    if runtime:
        query = query.where(ServingConfig.runtime == runtime)
    if is_active is not None:
        query = query.where(ServingConfig.is_active == is_active)
    
    query = query.order_by(ServingConfig.name)
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    configs = result.scalars().all()
    
    return [
        ServingConfigResponse(
            id=c.id,
            name=c.name,
            description=c.description,
            version_id=c.version_id,
            runtime=c.runtime,
            protocol=c.protocol,
            batch_size=c.batch_size,
            max_batch_latency_ms=c.max_batch_latency_ms,
            timeout_ms=c.timeout_ms,
            max_concurrent_requests=c.max_concurrent_requests,
            enable_batching=c.enable_batching,
            enable_caching=c.enable_caching,
            cache_ttl_seconds=c.cache_ttl_seconds,
            warmup_requests=c.warmup_requests,
            preprocessing=c.preprocessing,
            postprocessing=c.postprocessing,
            environment_vars=c.environment_vars or {},
            labels=c.labels or {},
            is_active=c.is_active,
            created_at=c.created_at,
            updated_at=c.updated_at
        )
        for c in configs
    ]


@router.get("/configs/{config_id}", response_model=ServingConfigResponse)
async def get_serving_config(
    config_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get serving configuration by ID."""
    result = await db.execute(
        select(ServingConfig).where(ServingConfig.id == config_id)
    )
    config = result.scalar_one_or_none()
    
    if not config:
        raise HTTPException(status_code=404, detail="Serving config not found")
    
    return ServingConfigResponse(
        id=config.id,
        name=config.name,
        description=config.description,
        version_id=config.version_id,
        runtime=config.runtime,
        protocol=config.protocol,
        batch_size=config.batch_size,
        max_batch_latency_ms=config.max_batch_latency_ms,
        timeout_ms=config.timeout_ms,
        max_concurrent_requests=config.max_concurrent_requests,
        enable_batching=config.enable_batching,
        enable_caching=config.enable_caching,
        cache_ttl_seconds=config.cache_ttl_seconds,
        warmup_requests=config.warmup_requests,
        preprocessing=config.preprocessing,
        postprocessing=config.postprocessing,
        environment_vars=config.environment_vars or {},
        labels=config.labels or {},
        is_active=config.is_active,
        created_at=config.created_at,
        updated_at=config.updated_at
    )


@router.put("/configs/{config_id}", response_model=ServingConfigResponse)
async def update_serving_config(
    config_id: UUID = Path(...),
    data: ServingConfigUpdate = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Update serving configuration."""
    result = await db.execute(
        select(ServingConfig).where(ServingConfig.id == config_id)
    )
    config = result.scalar_one_or_none()
    
    if not config:
        raise HTTPException(status_code=404, detail="Serving config not found")
    
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(config, key, value)
    
    config.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(config)
    
    return ServingConfigResponse(
        id=config.id,
        name=config.name,
        description=config.description,
        version_id=config.version_id,
        runtime=config.runtime,
        protocol=config.protocol,
        batch_size=config.batch_size,
        max_batch_latency_ms=config.max_batch_latency_ms,
        timeout_ms=config.timeout_ms,
        max_concurrent_requests=config.max_concurrent_requests,
        enable_batching=config.enable_batching,
        enable_caching=config.enable_caching,
        cache_ttl_seconds=config.cache_ttl_seconds,
        warmup_requests=config.warmup_requests,
        preprocessing=config.preprocessing,
        postprocessing=config.postprocessing,
        environment_vars=config.environment_vars or {},
        labels=config.labels or {},
        is_active=config.is_active,
        created_at=config.created_at,
        updated_at=config.updated_at
    )


@router.delete("/configs/{config_id}")
async def delete_serving_config(
    config_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Delete serving configuration."""
    result = await db.execute(
        select(ServingConfig).where(ServingConfig.id == config_id)
    )
    config = result.scalar_one_or_none()
    
    if not config:
        raise HTTPException(status_code=404, detail="Serving config not found")
    
    await db.delete(config)
    await db.commit()
    
    return {"message": f"Serving config {config_id} deleted"}


# ================================================================
# Runtime Information
# ================================================================

@router.get("/runtimes")
async def list_runtimes():
    """List available serving runtimes."""
    return {
        "runtimes": [
            {
                "name": "triton",
                "description": "NVIDIA Triton Inference Server",
                "frameworks": ["pytorch", "tensorflow", "onnx", "tensorrt"],
                "protocols": ["rest", "grpc"]
            },
            {
                "name": "torchserve",
                "description": "PyTorch TorchServe",
                "frameworks": ["pytorch"],
                "protocols": ["rest", "grpc"]
            },
            {
                "name": "tensorflow_serving",
                "description": "TensorFlow Serving",
                "frameworks": ["tensorflow", "keras"],
                "protocols": ["rest", "grpc"]
            },
            {
                "name": "mlserver",
                "description": "Seldon MLServer",
                "frameworks": ["sklearn", "xgboost", "lightgbm", "onnx"],
                "protocols": ["rest", "grpc"]
            },
            {
                "name": "custom",
                "description": "Custom runtime",
                "frameworks": ["*"],
                "protocols": ["rest"]
            }
        ],
        "protocols": settings.SERVING_PROTOCOLS
    }


# ================================================================
# Statistics and Monitoring
# ================================================================

@router.get("/stats/{version_id}", response_model=ServingStatsResponse)
async def get_serving_stats(
    version_id: UUID = Path(...),
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
):
    """Get serving statistics for a model version."""
    # Verify version exists
    version_result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == version_id)
    )
    version = version_result.scalar_one_or_none()
    
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    
    # In production, this would query metrics from Prometheus/time-series DB
    return ServingStatsResponse(
        version_id=version_id,
        total_requests=0,
        successful_requests=0,
        failed_requests=0,
        avg_latency_ms=0.0,
        p50_latency_ms=0.0,
        p95_latency_ms=0.0,
        p99_latency_ms=0.0,
        requests_per_second=0.0,
        batch_efficiency=0.0
    )


@router.get("/health")
async def get_serving_health(
    db: AsyncSession = Depends(get_db)
):
    """Get overall serving system health."""
    # Count active deployments
    deployment_count = await db.execute(
        select(func.count(ModelDeployment.id))
        .where(ModelDeployment.status == "running")
    )
    active_deployments = deployment_count.scalar()
    
    # Count active configs
    config_count = await db.execute(
        select(func.count(ServingConfig.id))
        .where(ServingConfig.is_active == True)
    )
    active_configs = config_count.scalar()
    
    return {
        "status": "healthy",
        "active_deployments": active_deployments or 0,
        "active_serving_configs": active_configs or 0,
        "timestamp": datetime.utcnow().isoformat()
    }


# ================================================================
# Cache Management
# ================================================================

@router.post("/cache/clear")
async def clear_serving_cache(
    version_id: Optional[UUID] = Query(None, description="Clear cache for specific version"),
    db: AsyncSession = Depends(get_db)
):
    """Clear serving cache."""
    # In production, this would clear Redis/cache layer
    return {
        "message": "Cache cleared",
        "version_id": str(version_id) if version_id else "all"
    }


@router.get("/cache/stats")
async def get_cache_stats():
    """Get serving cache statistics."""
    # In production, this would query cache metrics
    return {
        "hit_rate": 0.0,
        "miss_rate": 0.0,
        "size_mb": 0,
        "entry_count": 0
    }


# ================================================================
# Warmup
# ================================================================

@router.post("/warmup/{config_id}")
async def warmup_model(
    config_id: UUID = Path(...),
    num_requests: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """Send warmup requests to model serving endpoint."""
    result = await db.execute(
        select(ServingConfig).where(ServingConfig.id == config_id)
    )
    config = result.scalar_one_or_none()
    
    if not config:
        raise HTTPException(status_code=404, detail="Serving config not found")
    
    # In production, this would send actual warmup requests
    return {
        "config_id": str(config_id),
        "warmup_requests_sent": num_requests,
        "status": "completed"
    }
