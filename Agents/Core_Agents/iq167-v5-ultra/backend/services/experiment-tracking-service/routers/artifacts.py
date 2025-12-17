"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Artifacts Router - Run artifact management.
"""

import hashlib
import os
from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from database import get_db
from models import Run, RunArtifact
from config import settings

router = APIRouter(prefix="/artifacts", tags=["Artifacts"])


# ================================================================
# Schemas
# ================================================================

class ArtifactResponse(BaseModel):
    """Artifact response."""
    id: UUID
    run_id: UUID
    path: str
    filename: str
    artifact_type: Optional[str]
    size_bytes: Optional[int]
    checksum: Optional[str]
    content_type: Optional[str]
    metadata: Dict[str, Any]
    created_at: datetime

    class Config:
        from_attributes = True


# ================================================================
# Helper Functions
# ================================================================

def compute_checksum(data: bytes) -> str:
    """Compute SHA256 checksum."""
    return hashlib.sha256(data).hexdigest()


def get_artifact_type(filename: str) -> str:
    """Determine artifact type."""
    ext = os.path.splitext(filename)[1].lower()
    type_map = {
        ".pt": "model", ".pth": "model", ".h5": "model", ".onnx": "model",
        ".pkl": "model", ".joblib": "model",
        ".json": "config", ".yaml": "config", ".yml": "config",
        ".png": "image", ".jpg": "image", ".jpeg": "image",
        ".csv": "data", ".parquet": "data",
        ".txt": "text", ".md": "text", ".log": "log",
        ".py": "code", ".ipynb": "notebook"
    }
    return type_map.get(ext, "other")


# ================================================================
# Endpoints
# ================================================================

@router.post("/upload", response_model=ArtifactResponse, status_code=201)
async def upload_artifact(
    run_id: UUID = Form(...),
    path: str = Form(default="/"),
    file: UploadFile = File(...),
    artifact_type: Optional[str] = Form(None),
    metadata: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db)
):
    """Upload an artifact."""
    # Verify run exists
    run_result = await db.execute(select(Run).where(Run.id == run_id))
    if not run_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Run not found")
    
    content = await file.read()
    size_bytes = len(content)
    
    # Check size limit
    max_size = settings.MAX_ARTIFACT_SIZE_MB * 1024 * 1024
    if size_bytes > max_size:
        raise HTTPException(status_code=400, detail=f"File too large. Max: {settings.MAX_ARTIFACT_SIZE_MB}MB")
    
    checksum = compute_checksum(content)
    
    # Determine artifact type
    if not artifact_type:
        artifact_type = get_artifact_type(file.filename)
    
    # Store artifact (simplified - in production use S3/GCS)
    storage_path = f"{settings.ARTIFACT_LOCAL_PATH}/{run_id}/{path}"
    os.makedirs(os.path.dirname(storage_path), exist_ok=True)
    file_path = os.path.join(storage_path, file.filename)
    
    with open(file_path, "wb") as f:
        f.write(content)
    
    storage_uri = f"file://{file_path}"
    
    # Parse metadata
    import json
    meta = json.loads(metadata) if metadata else {}
    
    artifact = RunArtifact(
        id=uuid4(),
        run_id=run_id,
        path=path,
        filename=file.filename,
        artifact_type=artifact_type,
        size_bytes=size_bytes,
        checksum=checksum,
        storage_uri=storage_uri,
        content_type=file.content_type,
        metadata=meta,
        created_at=datetime.utcnow()
    )
    
    db.add(artifact)
    await db.commit()
    await db.refresh(artifact)
    
    return ArtifactResponse(
        id=artifact.id,
        run_id=artifact.run_id,
        path=artifact.path,
        filename=artifact.filename,
        artifact_type=artifact.artifact_type,
        size_bytes=artifact.size_bytes,
        checksum=artifact.checksum,
        content_type=artifact.content_type,
        metadata=artifact.metadata or {},
        created_at=artifact.created_at
    )


@router.get("", response_model=List[ArtifactResponse])
async def list_artifacts(
    run_id: Optional[UUID] = Query(None),
    artifact_type: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List artifacts."""
    query = select(RunArtifact)
    
    if run_id:
        query = query.where(RunArtifact.run_id == run_id)
    if artifact_type:
        query = query.where(RunArtifact.artifact_type == artifact_type)
    
    query = query.order_by(RunArtifact.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    artifacts = result.scalars().all()
    
    return [
        ArtifactResponse(
            id=a.id,
            run_id=a.run_id,
            path=a.path,
            filename=a.filename,
            artifact_type=a.artifact_type,
            size_bytes=a.size_bytes,
            checksum=a.checksum,
            content_type=a.content_type,
            metadata=a.metadata or {},
            created_at=a.created_at
        )
        for a in artifacts
    ]


@router.get("/{artifact_id}", response_model=ArtifactResponse)
async def get_artifact(
    artifact_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get artifact metadata."""
    result = await db.execute(
        select(RunArtifact).where(RunArtifact.id == artifact_id)
    )
    artifact = result.scalar_one_or_none()
    
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    
    return ArtifactResponse(
        id=artifact.id,
        run_id=artifact.run_id,
        path=artifact.path,
        filename=artifact.filename,
        artifact_type=artifact.artifact_type,
        size_bytes=artifact.size_bytes,
        checksum=artifact.checksum,
        content_type=artifact.content_type,
        metadata=artifact.metadata or {},
        created_at=artifact.created_at
    )


@router.get("/{artifact_id}/download")
async def download_artifact(
    artifact_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Download artifact."""
    result = await db.execute(
        select(RunArtifact).where(RunArtifact.id == artifact_id)
    )
    artifact = result.scalar_one_or_none()
    
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    
    if artifact.storage_uri.startswith("file://"):
        file_path = artifact.storage_uri[7:]
        
        if not os.path.exists(file_path):
            raise HTTPException(status_code=404, detail="Artifact file not found")
        
        def iter_file():
            with open(file_path, "rb") as f:
                yield from f
        
        return StreamingResponse(
            iter_file(),
            media_type=artifact.content_type or "application/octet-stream",
            headers={
                "Content-Disposition": f"attachment; filename={artifact.filename}",
                "Content-Length": str(artifact.size_bytes)
            }
        )
    
    raise HTTPException(status_code=400, detail="Unsupported storage type")


@router.delete("/{artifact_id}")
async def delete_artifact(
    artifact_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Delete artifact."""
    result = await db.execute(
        select(RunArtifact).where(RunArtifact.id == artifact_id)
    )
    artifact = result.scalar_one_or_none()
    
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    
    # Delete file
    if artifact.storage_uri.startswith("file://"):
        file_path = artifact.storage_uri[7:]
        if os.path.exists(file_path):
            os.remove(file_path)
    
    await db.delete(artifact)
    await db.commit()
    
    return {"message": f"Artifact {artifact_id} deleted"}


@router.get("/run/{run_id}", response_model=List[ArtifactResponse])
async def get_run_artifacts(
    run_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get all artifacts for a run."""
    result = await db.execute(
        select(RunArtifact)
        .where(RunArtifact.run_id == run_id)
        .order_by(RunArtifact.path, RunArtifact.filename)
    )
    artifacts = result.scalars().all()
    
    return [
        ArtifactResponse(
            id=a.id,
            run_id=a.run_id,
            path=a.path,
            filename=a.filename,
            artifact_type=a.artifact_type,
            size_bytes=a.size_bytes,
            checksum=a.checksum,
            content_type=a.content_type,
            metadata=a.metadata or {},
            created_at=a.created_at
        )
        for a in artifacts
    ]


@router.get("/stats")
async def get_artifact_stats(
    db: AsyncSession = Depends(get_db)
):
    """Get artifact statistics."""
    result = await db.execute(
        select(
            func.count(RunArtifact.id),
            func.sum(RunArtifact.size_bytes)
        )
    )
    total, size = result.one()
    
    type_result = await db.execute(
        select(RunArtifact.artifact_type, func.count(RunArtifact.id))
        .group_by(RunArtifact.artifact_type)
    )
    by_type = dict(type_result.all())
    
    return {
        "total_artifacts": total or 0,
        "total_size_bytes": size or 0,
        "total_size_gb": round((size or 0) / (1024**3), 2),
        "by_type": by_type
    }
