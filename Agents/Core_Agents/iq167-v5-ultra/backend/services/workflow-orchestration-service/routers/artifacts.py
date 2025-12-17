"""
IQ-167 V5.0 ULTRA - Workflow Orchestration Service Artifacts Router

Workflow artifact management endpoints.
"""

import uuid
import hashlib
import json
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings
from models import WorkflowArtifact, WorkflowRun, TaskRun

router = APIRouter(prefix="/artifacts", tags=["Artifacts"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class ArtifactCreate(BaseModel):
    """Create an artifact."""
    workflow_run_id: str
    task_run_id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=255)
    artifact_type: str
    storage_type: str = Field(default="database")
    storage_path: Optional[str] = None
    storage_config: Dict[str, Any] = Field(default_factory=dict)
    size_bytes: Optional[int] = None
    content_type: Optional[str] = None
    inline_data: Optional[Dict[str, Any]] = None
    expires_at: Optional[datetime] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ArtifactUpdate(BaseModel):
    """Update an artifact."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    storage_path: Optional[str] = None
    storage_config: Optional[Dict[str, Any]] = None
    expires_at: Optional[datetime] = None
    metadata: Optional[Dict[str, Any]] = None


class ArtifactResponse(BaseModel):
    """Artifact response."""
    id: str
    workflow_run_id: str
    task_run_id: Optional[str]
    name: str
    artifact_type: str
    storage_type: str
    storage_path: Optional[str]
    storage_config: Dict[str, Any]
    size_bytes: Optional[int]
    content_type: Optional[str]
    checksum: Optional[str]
    expires_at: Optional[datetime]
    metadata: Dict[str, Any]
    created_at: datetime

    class Config:
        from_attributes = True


# =============================================================================
# Artifact Types
# =============================================================================

ARTIFACT_TYPES = {
    "file": {"description": "Generic file artifact", "max_size_mb": 100},
    "data": {"description": "Structured data (JSON)", "max_size_mb": 10},
    "model": {"description": "ML model file", "max_size_mb": 500},
    "report": {"description": "Report document", "max_size_mb": 50},
    "log": {"description": "Log file", "max_size_mb": 20},
    "checkpoint": {"description": "State checkpoint", "max_size_mb": 100},
    "config": {"description": "Configuration file", "max_size_mb": 1},
    "metrics": {"description": "Metrics data", "max_size_mb": 10},
}

STORAGE_TYPES = {
    "database": {"description": "Store inline in database (small data)"},
    "s3": {"description": "AWS S3 storage"},
    "gcs": {"description": "Google Cloud Storage"},
    "azure": {"description": "Azure Blob Storage"},
    "local": {"description": "Local filesystem"},
    "redis": {"description": "Redis cache (ephemeral)"},
}


# =============================================================================
# Helper Functions
# =============================================================================

def calculate_checksum(data: Any) -> str:
    """Calculate checksum for data."""
    if isinstance(data, dict):
        data_str = json.dumps(data, sort_keys=True)
    else:
        data_str = str(data)
    return hashlib.sha256(data_str.encode()).hexdigest()[:16]


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=ArtifactResponse, status_code=201)
async def create_artifact(
    artifact: ArtifactCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a workflow artifact."""
    # Verify workflow run exists
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == artifact.workflow_run_id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Workflow run not found")
    
    # Verify task run if provided
    if artifact.task_run_id:
        result = await db.execute(
            select(TaskRun).where(TaskRun.id == artifact.task_run_id)
        )
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Task run not found")
    
    # Validate artifact type
    if artifact.artifact_type not in ARTIFACT_TYPES:
        raise HTTPException(status_code=400, detail=f"Invalid artifact type: {artifact.artifact_type}")
    
    # Validate storage type
    if artifact.storage_type not in STORAGE_TYPES:
        raise HTTPException(status_code=400, detail=f"Invalid storage type: {artifact.storage_type}")
    
    # Calculate checksum if inline data
    checksum = None
    if artifact.inline_data:
        checksum = calculate_checksum(artifact.inline_data)
    
    db_artifact = WorkflowArtifact(
        id=str(uuid.uuid4()),
        workflow_run_id=artifact.workflow_run_id,
        task_run_id=artifact.task_run_id,
        name=artifact.name,
        artifact_type=artifact.artifact_type,
        storage_type=artifact.storage_type,
        storage_path=artifact.storage_path,
        storage_config=artifact.storage_config,
        size_bytes=artifact.size_bytes,
        content_type=artifact.content_type,
        checksum=checksum,
        inline_data=artifact.inline_data,
        expires_at=artifact.expires_at,
        metadata=artifact.metadata
    )
    
    db.add(db_artifact)
    await db.commit()
    await db.refresh(db_artifact)
    
    return ArtifactResponse.model_validate(db_artifact)


@router.get("", response_model=List[ArtifactResponse])
async def list_artifacts(
    workflow_run_id: Optional[str] = None,
    task_run_id: Optional[str] = None,
    artifact_type: Optional[str] = None,
    storage_type: Optional[str] = None,
    search: Optional[str] = None,
    days: int = Query(7, ge=1, le=90),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List workflow artifacts."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    query = select(WorkflowArtifact).where(WorkflowArtifact.created_at >= cutoff)
    
    filters = []
    
    if workflow_run_id:
        filters.append(WorkflowArtifact.workflow_run_id == workflow_run_id)
    
    if task_run_id:
        filters.append(WorkflowArtifact.task_run_id == task_run_id)
    
    if artifact_type:
        filters.append(WorkflowArtifact.artifact_type == artifact_type)
    
    if storage_type:
        filters.append(WorkflowArtifact.storage_type == storage_type)
    
    if search:
        filters.append(WorkflowArtifact.name.ilike(f"%{search}%"))
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(desc(WorkflowArtifact.created_at))
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    artifacts = result.scalars().all()
    
    return [ArtifactResponse.model_validate(a) for a in artifacts]


@router.get("/types")
async def list_artifact_types():
    """List available artifact types."""
    return ARTIFACT_TYPES


@router.get("/storage-types")
async def list_storage_types():
    """List available storage types."""
    return STORAGE_TYPES


@router.get("/stats")
async def get_artifact_stats(
    workflow_run_id: Optional[str] = None,
    days: int = Query(7, ge=1, le=90),
    db: AsyncSession = Depends(get_db)
):
    """Get artifact statistics."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    base_filter = WorkflowArtifact.created_at >= cutoff
    if workflow_run_id:
        base_filter = and_(base_filter, WorkflowArtifact.workflow_run_id == workflow_run_id)
    
    # Total artifacts
    total_query = select(func.count(WorkflowArtifact.id)).where(base_filter)
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # Total size
    size_query = select(func.sum(WorkflowArtifact.size_bytes)).where(base_filter)
    result = await db.execute(size_query)
    total_size = result.scalar() or 0
    
    # By type
    type_query = select(
        WorkflowArtifact.artifact_type,
        func.count(WorkflowArtifact.id)
    ).where(base_filter).group_by(WorkflowArtifact.artifact_type)
    
    result = await db.execute(type_query)
    by_type = {row[0]: row[1] for row in result.all()}
    
    # By storage
    storage_query = select(
        WorkflowArtifact.storage_type,
        func.count(WorkflowArtifact.id)
    ).where(base_filter).group_by(WorkflowArtifact.storage_type)
    
    result = await db.execute(storage_query)
    by_storage = {row[0]: row[1] for row in result.all()}
    
    return {
        "period_days": days,
        "total_artifacts": total,
        "total_size_bytes": total_size,
        "total_size_mb": round(total_size / (1024 * 1024), 2) if total_size else 0,
        "by_type": by_type,
        "by_storage": by_storage
    }


@router.get("/{artifact_id}", response_model=ArtifactResponse)
async def get_artifact(
    artifact_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get an artifact."""
    result = await db.execute(
        select(WorkflowArtifact).where(WorkflowArtifact.id == artifact_id)
    )
    artifact = result.scalar_one_or_none()
    
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    
    return ArtifactResponse.model_validate(artifact)


@router.get("/{artifact_id}/data")
async def get_artifact_data(
    artifact_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get artifact inline data."""
    result = await db.execute(
        select(WorkflowArtifact).where(WorkflowArtifact.id == artifact_id)
    )
    artifact = result.scalar_one_or_none()
    
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    
    if artifact.storage_type != "database":
        raise HTTPException(
            status_code=400,
            detail=f"Artifact stored in {artifact.storage_type}, use download URL"
        )
    
    return {
        "artifact_id": artifact_id,
        "name": artifact.name,
        "data": artifact.inline_data,
        "checksum": artifact.checksum
    }


@router.get("/{artifact_id}/download-url")
async def get_artifact_download_url(
    artifact_id: str,
    expires_minutes: int = Query(60, ge=5, le=1440),
    db: AsyncSession = Depends(get_db)
):
    """Get presigned download URL for artifact."""
    result = await db.execute(
        select(WorkflowArtifact).where(WorkflowArtifact.id == artifact_id)
    )
    artifact = result.scalar_one_or_none()
    
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    
    if artifact.storage_type == "database":
        raise HTTPException(
            status_code=400,
            detail="Inline data, use /data endpoint"
        )
    
    # In production, generate presigned URL based on storage type
    expires_at = datetime.utcnow() + timedelta(minutes=expires_minutes)
    
    return {
        "artifact_id": artifact_id,
        "name": artifact.name,
        "storage_type": artifact.storage_type,
        "download_url": f"/api/artifacts/{artifact_id}/download",
        "expires_at": expires_at.isoformat()
    }


@router.put("/{artifact_id}", response_model=ArtifactResponse)
async def update_artifact(
    artifact_id: str,
    update: ArtifactUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update an artifact."""
    result = await db.execute(
        select(WorkflowArtifact).where(WorkflowArtifact.id == artifact_id)
    )
    artifact = result.scalar_one_or_none()
    
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    
    update_data = update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(artifact, field, value)
    
    await db.commit()
    await db.refresh(artifact)
    
    return ArtifactResponse.model_validate(artifact)


@router.delete("/{artifact_id}", status_code=204)
async def delete_artifact(
    artifact_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete an artifact."""
    result = await db.execute(
        select(WorkflowArtifact).where(WorkflowArtifact.id == artifact_id)
    )
    artifact = result.scalar_one_or_none()
    
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    
    await db.delete(artifact)
    await db.commit()


@router.delete("/expired", status_code=200)
async def cleanup_expired_artifacts(
    db: AsyncSession = Depends(get_db)
):
    """Delete expired artifacts."""
    now = datetime.utcnow()
    
    result = await db.execute(
        select(WorkflowArtifact).where(
            and_(
                WorkflowArtifact.expires_at.isnot(None),
                WorkflowArtifact.expires_at < now
            )
        )
    )
    expired = result.scalars().all()
    
    count = len(expired)
    for artifact in expired:
        await db.delete(artifact)
    
    await db.commit()
    
    return {
        "deleted_count": count,
        "cleaned_at": now.isoformat()
    }


@router.get("/run/{workflow_run_id}")
async def list_run_artifacts(
    workflow_run_id: str,
    artifact_type: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """List all artifacts for a workflow run."""
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == workflow_run_id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Workflow run not found")
    
    query = select(WorkflowArtifact).where(
        WorkflowArtifact.workflow_run_id == workflow_run_id
    )
    
    if artifact_type:
        query = query.where(WorkflowArtifact.artifact_type == artifact_type)
    
    query = query.order_by(WorkflowArtifact.created_at)
    
    result = await db.execute(query)
    artifacts = result.scalars().all()
    
    return [ArtifactResponse.model_validate(a) for a in artifacts]
