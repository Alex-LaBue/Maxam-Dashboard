"""
IQ-167 V5.0 ULTRA - Model Registry Service
Artifacts Router - Model artifact storage and management.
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
from sqlalchemy import select, and_, update

from database import get_db
from models import Model, ModelVersion, ModelArtifact
from config import settings

router = APIRouter(prefix="/artifacts", tags=["Model Artifacts"])


# ================================================================
# Request/Response Schemas
# ================================================================

class ArtifactUploadResponse(BaseModel):
    """Artifact upload response."""
    artifact_id: UUID
    version_id: UUID
    filename: str
    artifact_type: str
    size_bytes: int
    checksum: str
    storage_uri: str
    uploaded_at: datetime


class ArtifactResponse(BaseModel):
    """Artifact response."""
    id: UUID
    version_id: UUID
    filename: str
    artifact_type: str
    size_bytes: int
    checksum: str
    storage_uri: str
    content_type: Optional[str]
    metadata: Dict[str, Any]
    created_at: datetime

    class Config:
        from_attributes = True


class ArtifactMetadataUpdate(BaseModel):
    """Update artifact metadata."""
    metadata: Dict[str, Any]


# ================================================================
# Helper Functions
# ================================================================

def compute_checksum(data: bytes) -> str:
    """Compute SHA256 checksum."""
    return hashlib.sha256(data).hexdigest()


async def store_artifact(
    version_id: UUID,
    filename: str,
    data: bytes
) -> str:
    """Store artifact and return storage URI."""
    # In production, this would upload to S3/GCS/Azure
    storage_path = f"{settings.ARTIFACT_STORAGE_PATH}{version_id}/{filename}"
    
    # For local storage (dev/test)
    if settings.ARTIFACT_STORAGE_TYPE == "local":
        local_path = os.path.join(settings.ARTIFACT_LOCAL_PATH, str(version_id))
        os.makedirs(local_path, exist_ok=True)
        file_path = os.path.join(local_path, filename)
        with open(file_path, "wb") as f:
            f.write(data)
        return f"file://{file_path}"
    
    # Return storage URI (would be implemented for cloud storage)
    return storage_path


async def retrieve_artifact(storage_uri: str) -> bytes:
    """Retrieve artifact from storage."""
    if storage_uri.startswith("file://"):
        file_path = storage_uri[7:]
        with open(file_path, "rb") as f:
            return f.read()
    
    # Cloud storage retrieval would be implemented here
    raise HTTPException(status_code=501, detail="Cloud storage retrieval not implemented")


def get_artifact_type(filename: str, content_type: Optional[str] = None) -> str:
    """Determine artifact type from filename."""
    ext = os.path.splitext(filename)[1].lower()
    
    type_map = {
        ".pt": "pytorch_model",
        ".pth": "pytorch_model",
        ".bin": "binary_model",
        ".pb": "tensorflow_model",
        ".h5": "keras_model",
        ".keras": "keras_model",
        ".pkl": "sklearn_model",
        ".joblib": "sklearn_model",
        ".onnx": "onnx_model",
        ".json": "config",
        ".yaml": "config",
        ".yml": "config",
        ".safetensors": "safetensors_model",
        ".txt": "text",
        ".md": "documentation",
        ".py": "code"
    }
    
    return type_map.get(ext, "other")


# ================================================================
# Endpoints
# ================================================================

@router.post("/upload", response_model=ArtifactUploadResponse)
async def upload_artifact(
    version_id: UUID = Form(...),
    file: UploadFile = File(...),
    artifact_type: Optional[str] = Form(None),
    metadata: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db)
):
    """Upload a model artifact."""
    # Verify version exists
    version_result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == version_id)
    )
    version = version_result.scalar_one_or_none()
    
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    
    # Read file content
    content = await file.read()
    size_bytes = len(content)
    
    # Check size limit
    max_size = settings.MAX_MODEL_SIZE_MB * 1024 * 1024
    if size_bytes > max_size:
        raise HTTPException(
            status_code=400,
            detail=f"File size {size_bytes} exceeds maximum {max_size}"
        )
    
    # Compute checksum
    checksum = compute_checksum(content)
    
    # Determine artifact type
    if not artifact_type:
        artifact_type = get_artifact_type(file.filename, file.content_type)
    
    # Store artifact
    storage_uri = await store_artifact(version_id, file.filename, content)
    
    # Parse metadata
    artifact_metadata = {}
    if metadata:
        import json
        try:
            artifact_metadata = json.loads(metadata)
        except json.JSONDecodeError:
            pass
    
    # Create artifact record
    artifact = ModelArtifact(
        id=uuid4(),
        version_id=version_id,
        filename=file.filename,
        artifact_type=artifact_type,
        size_bytes=size_bytes,
        checksum=checksum,
        storage_uri=storage_uri,
        content_type=file.content_type,
        metadata=artifact_metadata,
        created_at=datetime.utcnow()
    )
    
    db.add(artifact)
    
    # Update version with artifact info
    version.artifact_uri = storage_uri
    version.artifact_size_bytes = size_bytes
    version.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(artifact)
    
    return ArtifactUploadResponse(
        artifact_id=artifact.id,
        version_id=version_id,
        filename=file.filename,
        artifact_type=artifact_type,
        size_bytes=size_bytes,
        checksum=checksum,
        storage_uri=storage_uri,
        uploaded_at=artifact.created_at
    )


@router.get("", response_model=List[ArtifactResponse])
async def list_artifacts(
    version_id: Optional[UUID] = Query(None),
    artifact_type: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List artifacts with filters."""
    query = select(ModelArtifact)
    
    if version_id:
        query = query.where(ModelArtifact.version_id == version_id)
    if artifact_type:
        query = query.where(ModelArtifact.artifact_type == artifact_type)
    
    query = query.order_by(ModelArtifact.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    artifacts = result.scalars().all()
    
    return [
        ArtifactResponse(
            id=a.id,
            version_id=a.version_id,
            filename=a.filename,
            artifact_type=a.artifact_type,
            size_bytes=a.size_bytes,
            checksum=a.checksum,
            storage_uri=a.storage_uri,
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
        select(ModelArtifact).where(ModelArtifact.id == artifact_id)
    )
    artifact = result.scalar_one_or_none()
    
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    
    return ArtifactResponse(
        id=artifact.id,
        version_id=artifact.version_id,
        filename=artifact.filename,
        artifact_type=artifact.artifact_type,
        size_bytes=artifact.size_bytes,
        checksum=artifact.checksum,
        storage_uri=artifact.storage_uri,
        content_type=artifact.content_type,
        metadata=artifact.metadata or {},
        created_at=artifact.created_at
    )


@router.get("/{artifact_id}/download")
async def download_artifact(
    artifact_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Download artifact file."""
    result = await db.execute(
        select(ModelArtifact).where(ModelArtifact.id == artifact_id)
    )
    artifact = result.scalar_one_or_none()
    
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    
    try:
        content = await retrieve_artifact(artifact.storage_uri)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to retrieve artifact: {e}")
    
    # Verify checksum
    if compute_checksum(content) != artifact.checksum:
        raise HTTPException(status_code=500, detail="Artifact checksum mismatch")
    
    def iterfile():
        yield content
    
    return StreamingResponse(
        iterfile(),
        media_type=artifact.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename={artifact.filename}",
            "Content-Length": str(artifact.size_bytes),
            "X-Checksum-SHA256": artifact.checksum
        }
    )


@router.put("/{artifact_id}/metadata", response_model=ArtifactResponse)
async def update_artifact_metadata(
    artifact_id: UUID = Path(...),
    data: ArtifactMetadataUpdate = ...,
    db: AsyncSession = Depends(get_db)
):
    """Update artifact metadata."""
    result = await db.execute(
        select(ModelArtifact).where(ModelArtifact.id == artifact_id)
    )
    artifact = result.scalar_one_or_none()
    
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    
    artifact.metadata = data.metadata
    
    await db.commit()
    await db.refresh(artifact)
    
    return ArtifactResponse(
        id=artifact.id,
        version_id=artifact.version_id,
        filename=artifact.filename,
        artifact_type=artifact.artifact_type,
        size_bytes=artifact.size_bytes,
        checksum=artifact.checksum,
        storage_uri=artifact.storage_uri,
        content_type=artifact.content_type,
        metadata=artifact.metadata or {},
        created_at=artifact.created_at
    )


@router.delete("/{artifact_id}")
async def delete_artifact(
    artifact_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Delete an artifact."""
    result = await db.execute(
        select(ModelArtifact).where(ModelArtifact.id == artifact_id)
    )
    artifact = result.scalar_one_or_none()
    
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    
    # Delete from storage (in production)
    # await delete_from_storage(artifact.storage_uri)
    
    await db.delete(artifact)
    await db.commit()
    
    return {"message": f"Artifact {artifact_id} deleted"}


# ================================================================
# Version-specific Artifact Endpoints
# ================================================================

@router.get("/version/{version_id}", response_model=List[ArtifactResponse])
async def get_version_artifacts(
    version_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get all artifacts for a model version."""
    result = await db.execute(
        select(ModelArtifact)
        .where(ModelArtifact.version_id == version_id)
        .order_by(ModelArtifact.created_at)
    )
    artifacts = result.scalars().all()
    
    return [
        ArtifactResponse(
            id=a.id,
            version_id=a.version_id,
            filename=a.filename,
            artifact_type=a.artifact_type,
            size_bytes=a.size_bytes,
            checksum=a.checksum,
            storage_uri=a.storage_uri,
            content_type=a.content_type,
            metadata=a.metadata or {},
            created_at=a.created_at
        )
        for a in artifacts
    ]


@router.get("/version/{version_id}/primary")
async def get_primary_artifact(
    version_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get primary model artifact for a version."""
    model_types = ["pytorch_model", "tensorflow_model", "onnx_model", 
                   "sklearn_model", "keras_model", "binary_model", "safetensors_model"]
    
    result = await db.execute(
        select(ModelArtifact)
        .where(and_(
            ModelArtifact.version_id == version_id,
            ModelArtifact.artifact_type.in_(model_types)
        ))
        .order_by(ModelArtifact.created_at.desc())
        .limit(1)
    )
    artifact = result.scalar_one_or_none()
    
    if not artifact:
        raise HTTPException(status_code=404, detail="No model artifact found")
    
    return ArtifactResponse(
        id=artifact.id,
        version_id=artifact.version_id,
        filename=artifact.filename,
        artifact_type=artifact.artifact_type,
        size_bytes=artifact.size_bytes,
        checksum=artifact.checksum,
        storage_uri=artifact.storage_uri,
        content_type=artifact.content_type,
        metadata=artifact.metadata or {},
        created_at=artifact.created_at
    )


# ================================================================
# Signed URL Endpoints
# ================================================================

@router.get("/{artifact_id}/signed-url")
async def get_signed_download_url(
    artifact_id: UUID = Path(...),
    expires_in: int = Query(3600, ge=60, le=86400, description="URL expiry in seconds"),
    db: AsyncSession = Depends(get_db)
):
    """Get signed URL for artifact download."""
    result = await db.execute(
        select(ModelArtifact).where(ModelArtifact.id == artifact_id)
    )
    artifact = result.scalar_one_or_none()
    
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    
    # In production, generate pre-signed S3/GCS URL
    # For now, return direct URI
    return {
        "artifact_id": str(artifact_id),
        "signed_url": artifact.storage_uri,
        "expires_in": expires_in,
        "method": "GET"
    }


@router.post("/version/{version_id}/signed-upload-url")
async def get_signed_upload_url(
    version_id: UUID = Path(...),
    filename: str = Query(...),
    content_type: Optional[str] = Query(None),
    expires_in: int = Query(3600, ge=60, le=86400),
    db: AsyncSession = Depends(get_db)
):
    """Get signed URL for artifact upload."""
    # Verify version exists
    result = await db.execute(
        select(ModelVersion).where(ModelVersion.id == version_id)
    )
    version = result.scalar_one_or_none()
    
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    
    storage_path = f"{settings.ARTIFACT_STORAGE_PATH}{version_id}/{filename}"
    
    # In production, generate pre-signed S3/GCS URL
    return {
        "version_id": str(version_id),
        "filename": filename,
        "signed_url": storage_path,
        "expires_in": expires_in,
        "method": "PUT",
        "headers": {
            "Content-Type": content_type or "application/octet-stream"
        }
    }


# ================================================================
# Storage Statistics
# ================================================================

@router.get("/stats")
async def get_artifact_stats(
    db: AsyncSession = Depends(get_db)
):
    """Get artifact storage statistics."""
    from sqlalchemy import func
    
    # Total size
    size_result = await db.execute(
        select(func.sum(ModelArtifact.size_bytes), func.count(ModelArtifact.id))
    )
    total_size, total_count = size_result.one()
    
    # By type
    type_result = await db.execute(
        select(
            ModelArtifact.artifact_type,
            func.count(ModelArtifact.id),
            func.sum(ModelArtifact.size_bytes)
        ).group_by(ModelArtifact.artifact_type)
    )
    by_type = type_result.all()
    
    return {
        "total_artifacts": total_count or 0,
        "total_size_bytes": total_size or 0,
        "total_size_gb": round((total_size or 0) / (1024 ** 3), 2),
        "by_type": {
            t: {"count": c, "size_bytes": s}
            for t, c, s in by_type
        },
        "storage_type": settings.ARTIFACT_STORAGE_TYPE,
        "storage_path": settings.ARTIFACT_STORAGE_PATH
    }
