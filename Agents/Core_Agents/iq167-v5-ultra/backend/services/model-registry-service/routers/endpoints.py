"""
IQ-167 V5.0 ULTRA - Model Registry Service
Endpoints Router - Model serving endpoint management.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func, update

from database import get_db
from models import Model, ModelVersion, ModelDeployment, ModelEndpoint
from config import settings

router = APIRouter(prefix="/endpoints", tags=["Model Endpoints"])


# ================================================================
# Request/Response Schemas
# ================================================================

class EndpointCreate(BaseModel):
    """Endpoint creation request."""
    deployment_id: UUID
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    protocol: str = Field(default="rest")
    path: str = Field(default="/predict")
    method: str = Field(default="POST")
    timeout_ms: int = Field(default=5000, ge=100, le=60000)
    rate_limit_rps: int = Field(default=1000, ge=1)
    auth_required: bool = Field(default=True)
    input_schema: Optional[Dict[str, Any]] = None
    output_schema: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class EndpointUpdate(BaseModel):
    """Endpoint update request."""
    description: Optional[str] = None
    timeout_ms: Optional[int] = None
    rate_limit_rps: Optional[int] = None
    auth_required: Optional[bool] = None
    input_schema: Optional[Dict[str, Any]] = None
    output_schema: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None


class EndpointResponse(BaseModel):
    """Endpoint response."""
    id: UUID
    deployment_id: UUID
    name: str
    description: Optional[str]
    protocol: str
    path: str
    method: str
    url: Optional[str]
    status: str
    timeout_ms: int
    rate_limit_rps: int
    auth_required: bool
    input_schema: Optional[Dict[str, Any]]
    output_schema: Optional[Dict[str, Any]]
    request_count: int
    error_count: int
    avg_latency_ms: float
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class EndpointHealthResponse(BaseModel):
    """Endpoint health response."""
    endpoint_id: UUID
    name: str
    status: str
    latency_ms: float
    last_check: datetime
    consecutive_failures: int


class InferenceRequest(BaseModel):
    """Inference request."""
    inputs: Any
    parameters: Dict[str, Any] = Field(default_factory=dict)


class InferenceResponse(BaseModel):
    """Inference response."""
    outputs: Any
    model_name: str
    model_version: str
    inference_time_ms: float


# ================================================================
# Endpoints
# ================================================================

@router.post("", response_model=EndpointResponse, status_code=201)
async def create_endpoint(
    data: EndpointCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new serving endpoint."""
    # Validate protocol
    if data.protocol not in settings.SERVING_PROTOCOLS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid protocol: {data.protocol}. Valid: {settings.SERVING_PROTOCOLS}"
        )
    
    # Verify deployment exists
    deployment_result = await db.execute(
        select(ModelDeployment).where(ModelDeployment.id == data.deployment_id)
    )
    deployment = deployment_result.scalar_one_or_none()
    
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    # Check name uniqueness
    existing = await db.execute(
        select(ModelEndpoint).where(ModelEndpoint.name == data.name)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"Endpoint '{data.name}' already exists")
    
    # Generate URL
    base_url = deployment.endpoint_url or f"http://{deployment.name}.models.svc.cluster.local"
    endpoint_url = f"{base_url}{data.path}"
    
    endpoint = ModelEndpoint(
        id=uuid4(),
        deployment_id=data.deployment_id,
        name=data.name,
        description=data.description,
        protocol=data.protocol,
        path=data.path,
        method=data.method,
        url=endpoint_url,
        status="active" if deployment.status == "running" else "inactive",
        timeout_ms=data.timeout_ms,
        rate_limit_rps=data.rate_limit_rps,
        auth_required=data.auth_required,
        input_schema=data.input_schema,
        output_schema=data.output_schema,
        request_count=0,
        error_count=0,
        avg_latency_ms=0.0,
        metadata=data.metadata,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(endpoint)
    await db.commit()
    await db.refresh(endpoint)
    
    return EndpointResponse(
        id=endpoint.id,
        deployment_id=endpoint.deployment_id,
        name=endpoint.name,
        description=endpoint.description,
        protocol=endpoint.protocol,
        path=endpoint.path,
        method=endpoint.method,
        url=endpoint.url,
        status=endpoint.status,
        timeout_ms=endpoint.timeout_ms,
        rate_limit_rps=endpoint.rate_limit_rps,
        auth_required=endpoint.auth_required,
        input_schema=endpoint.input_schema,
        output_schema=endpoint.output_schema,
        request_count=endpoint.request_count,
        error_count=endpoint.error_count,
        avg_latency_ms=endpoint.avg_latency_ms,
        metadata=endpoint.metadata or {},
        created_at=endpoint.created_at,
        updated_at=endpoint.updated_at
    )


@router.get("", response_model=List[EndpointResponse])
async def list_endpoints(
    deployment_id: Optional[UUID] = Query(None),
    protocol: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List endpoints with filters."""
    query = select(ModelEndpoint)
    
    if deployment_id:
        query = query.where(ModelEndpoint.deployment_id == deployment_id)
    if protocol:
        query = query.where(ModelEndpoint.protocol == protocol)
    if status:
        query = query.where(ModelEndpoint.status == status)
    
    query = query.order_by(ModelEndpoint.name)
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    endpoints = result.scalars().all()
    
    return [
        EndpointResponse(
            id=e.id,
            deployment_id=e.deployment_id,
            name=e.name,
            description=e.description,
            protocol=e.protocol,
            path=e.path,
            method=e.method,
            url=e.url,
            status=e.status,
            timeout_ms=e.timeout_ms,
            rate_limit_rps=e.rate_limit_rps,
            auth_required=e.auth_required,
            input_schema=e.input_schema,
            output_schema=e.output_schema,
            request_count=e.request_count,
            error_count=e.error_count,
            avg_latency_ms=e.avg_latency_ms,
            metadata=e.metadata or {},
            created_at=e.created_at,
            updated_at=e.updated_at
        )
        for e in endpoints
    ]


@router.get("/{endpoint_id}", response_model=EndpointResponse)
async def get_endpoint(
    endpoint_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get endpoint by ID."""
    result = await db.execute(
        select(ModelEndpoint).where(ModelEndpoint.id == endpoint_id)
    )
    endpoint = result.scalar_one_or_none()
    
    if not endpoint:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    
    return EndpointResponse(
        id=endpoint.id,
        deployment_id=endpoint.deployment_id,
        name=endpoint.name,
        description=endpoint.description,
        protocol=endpoint.protocol,
        path=endpoint.path,
        method=endpoint.method,
        url=endpoint.url,
        status=endpoint.status,
        timeout_ms=endpoint.timeout_ms,
        rate_limit_rps=endpoint.rate_limit_rps,
        auth_required=endpoint.auth_required,
        input_schema=endpoint.input_schema,
        output_schema=endpoint.output_schema,
        request_count=endpoint.request_count,
        error_count=endpoint.error_count,
        avg_latency_ms=endpoint.avg_latency_ms,
        metadata=endpoint.metadata or {},
        created_at=endpoint.created_at,
        updated_at=endpoint.updated_at
    )


@router.put("/{endpoint_id}", response_model=EndpointResponse)
async def update_endpoint(
    endpoint_id: UUID = Path(...),
    data: EndpointUpdate = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Update endpoint configuration."""
    result = await db.execute(
        select(ModelEndpoint).where(ModelEndpoint.id == endpoint_id)
    )
    endpoint = result.scalar_one_or_none()
    
    if not endpoint:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(endpoint, key, value)
    
    endpoint.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(endpoint)
    
    return EndpointResponse(
        id=endpoint.id,
        deployment_id=endpoint.deployment_id,
        name=endpoint.name,
        description=endpoint.description,
        protocol=endpoint.protocol,
        path=endpoint.path,
        method=endpoint.method,
        url=endpoint.url,
        status=endpoint.status,
        timeout_ms=endpoint.timeout_ms,
        rate_limit_rps=endpoint.rate_limit_rps,
        auth_required=endpoint.auth_required,
        input_schema=endpoint.input_schema,
        output_schema=endpoint.output_schema,
        request_count=endpoint.request_count,
        error_count=endpoint.error_count,
        avg_latency_ms=endpoint.avg_latency_ms,
        metadata=endpoint.metadata or {},
        created_at=endpoint.created_at,
        updated_at=endpoint.updated_at
    )


@router.delete("/{endpoint_id}")
async def delete_endpoint(
    endpoint_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Delete an endpoint."""
    result = await db.execute(
        select(ModelEndpoint).where(ModelEndpoint.id == endpoint_id)
    )
    endpoint = result.scalar_one_or_none()
    
    if not endpoint:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    
    await db.delete(endpoint)
    await db.commit()
    
    return {"message": f"Endpoint {endpoint_id} deleted"}


# ================================================================
# Endpoint Status and Health
# ================================================================

@router.get("/{endpoint_id}/health", response_model=EndpointHealthResponse)
async def get_endpoint_health(
    endpoint_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get endpoint health status."""
    result = await db.execute(
        select(ModelEndpoint).where(ModelEndpoint.id == endpoint_id)
    )
    endpoint = result.scalar_one_or_none()
    
    if not endpoint:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    
    # In production, this would perform actual health check
    return EndpointHealthResponse(
        endpoint_id=endpoint.id,
        name=endpoint.name,
        status=endpoint.status,
        latency_ms=endpoint.avg_latency_ms,
        last_check=datetime.utcnow(),
        consecutive_failures=0 if endpoint.status == "active" else 1
    )


@router.post("/{endpoint_id}/enable")
async def enable_endpoint(
    endpoint_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Enable an endpoint."""
    result = await db.execute(
        select(ModelEndpoint).where(ModelEndpoint.id == endpoint_id)
    )
    endpoint = result.scalar_one_or_none()
    
    if not endpoint:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    
    endpoint.status = "active"
    endpoint.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"endpoint_id": str(endpoint_id), "status": "active"}


@router.post("/{endpoint_id}/disable")
async def disable_endpoint(
    endpoint_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Disable an endpoint."""
    result = await db.execute(
        select(ModelEndpoint).where(ModelEndpoint.id == endpoint_id)
    )
    endpoint = result.scalar_one_or_none()
    
    if not endpoint:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    
    endpoint.status = "inactive"
    endpoint.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"endpoint_id": str(endpoint_id), "status": "inactive"}


# ================================================================
# Inference (Proxy)
# ================================================================

@router.post("/{endpoint_id}/infer", response_model=InferenceResponse)
async def inference(
    endpoint_id: UUID = Path(...),
    request: InferenceRequest = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Perform inference through endpoint (proxy)."""
    result = await db.execute(
        select(ModelEndpoint).where(ModelEndpoint.id == endpoint_id)
    )
    endpoint = result.scalar_one_or_none()
    
    if not endpoint:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    
    if endpoint.status != "active":
        raise HTTPException(status_code=503, detail="Endpoint is not active")
    
    # Get deployment and version info
    deployment_result = await db.execute(
        select(ModelDeployment).where(ModelDeployment.id == endpoint.deployment_id)
    )
    deployment = deployment_result.scalar_one_or_none()
    
    version_result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == deployment.version_id)
    )
    version = version_result.scalar_one_or_none()
    
    model_result = await db.execute(
        select(Model).where(Model.id == version.model_id)
    )
    model = model_result.scalar_one_or_none()
    
    # In production, this would forward to actual model serving endpoint
    # For now, return mock response
    import time
    start_time = time.time()
    
    # Simulate inference
    inference_time = (time.time() - start_time) * 1000
    
    # Update stats
    endpoint.request_count += 1
    total_latency = endpoint.avg_latency_ms * (endpoint.request_count - 1) + inference_time
    endpoint.avg_latency_ms = total_latency / endpoint.request_count
    endpoint.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return InferenceResponse(
        outputs={"prediction": "mock_output"},
        model_name=model.name,
        model_version=version.version,
        inference_time_ms=inference_time
    )


# ================================================================
# Statistics
# ================================================================

@router.get("/{endpoint_id}/stats")
async def get_endpoint_stats(
    endpoint_id: UUID = Path(...),
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db)
):
    """Get endpoint statistics."""
    result = await db.execute(
        select(ModelEndpoint).where(ModelEndpoint.id == endpoint_id)
    )
    endpoint = result.scalar_one_or_none()
    
    if not endpoint:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    
    error_rate = (endpoint.error_count / endpoint.request_count * 100) if endpoint.request_count > 0 else 0
    
    return {
        "endpoint_id": str(endpoint_id),
        "period_hours": hours,
        "total_requests": endpoint.request_count,
        "total_errors": endpoint.error_count,
        "error_rate_percent": round(error_rate, 2),
        "avg_latency_ms": round(endpoint.avg_latency_ms, 2),
        "requests_per_second": endpoint.request_count / (hours * 3600) if hours > 0 else 0
    }


@router.post("/{endpoint_id}/reset-stats")
async def reset_endpoint_stats(
    endpoint_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Reset endpoint statistics."""
    result = await db.execute(
        select(ModelEndpoint).where(ModelEndpoint.id == endpoint_id)
    )
    endpoint = result.scalar_one_or_none()
    
    if not endpoint:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    
    endpoint.request_count = 0
    endpoint.error_count = 0
    endpoint.avg_latency_ms = 0.0
    endpoint.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"message": "Statistics reset", "endpoint_id": str(endpoint_id)}


# ================================================================
# Schema Endpoints
# ================================================================

@router.get("/{endpoint_id}/schema")
async def get_endpoint_schema(
    endpoint_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get endpoint input/output schema."""
    result = await db.execute(
        select(ModelEndpoint).where(ModelEndpoint.id == endpoint_id)
    )
    endpoint = result.scalar_one_or_none()
    
    if not endpoint:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    
    return {
        "endpoint_id": str(endpoint_id),
        "input_schema": endpoint.input_schema,
        "output_schema": endpoint.output_schema
    }


@router.put("/{endpoint_id}/schema")
async def update_endpoint_schema(
    endpoint_id: UUID = Path(...),
    input_schema: Optional[Dict[str, Any]] = Body(None),
    output_schema: Optional[Dict[str, Any]] = Body(None),
    db: AsyncSession = Depends(get_db)
):
    """Update endpoint schema."""
    result = await db.execute(
        select(ModelEndpoint).where(ModelEndpoint.id == endpoint_id)
    )
    endpoint = result.scalar_one_or_none()
    
    if not endpoint:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    
    if input_schema is not None:
        endpoint.input_schema = input_schema
    if output_schema is not None:
        endpoint.output_schema = output_schema
    
    endpoint.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"message": "Schema updated", "endpoint_id": str(endpoint_id)}
