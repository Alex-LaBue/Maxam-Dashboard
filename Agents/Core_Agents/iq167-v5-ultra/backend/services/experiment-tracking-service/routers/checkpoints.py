"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Checkpoints Router - Model checkpoint management.
"""

import hashlib
import os
from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, update

from database import get_db
from models import Run, Checkpoint
from config import settings

router = APIRouter(prefix="/checkpoints", tags=["Checkpoints"])


# ================================================================
# Schemas
# ================================================================

class CheckpointCreate(BaseModel):
    """Checkpoint creation request."""
    run_id: UUID
    name: Optional[str] = None
    step: Optional[int] = None
    epoch: Optional[int] = None
    metrics: Dict[str, float] = Field(default_factory=dict)
    storage_uri: str
    size_bytes: Optional[int] = None
    checksum: Optional[str] = None
    is_best: bool = False
    is_final: bool = False


class CheckpointResponse(BaseModel):
    """Checkpoint response."""
    id: UUID
    run_id: UUID
    name: Optional[str]
    step: Optional[int]
    epoch: Optional[int]
    metrics: Dict[str, float]
    storage_uri: str
    size_bytes: Optional[int]
    checksum: Optional[str]
    is_best: bool
    is_final: bool
    created_at: datetime

    class Config:
        from_attributes = True


# ================================================================
# Endpoints
# ================================================================

@router.post("", response_model=CheckpointResponse, status_code=201)
async def create_checkpoint(
    data: CheckpointCreate,
    db: AsyncSession = Depends(get_db)
):
    """Register a checkpoint."""
    # Verify run exists
    run_result = await db.execute(select(Run).where(Run.id == data.run_id))
    if not run_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Run not found")
    
    # If marking as best, unmark previous best
    if data.is_best:
        await db.execute(
            update(Checkpoint)
            .where(and_(Checkpoint.run_id == data.run_id, Checkpoint.is_best == True))
            .values(is_best=False)
        )
    
    checkpoint = Checkpoint(
        id=uuid4(),
        run_id=data.run_id,
        name=data.name,
        step=data.step,
        epoch=data.epoch,
        metrics=data.metrics,
        storage_uri=data.storage_uri,
        size_bytes=data.size_bytes,
        checksum=data.checksum,
        is_best=data.is_best,
        is_final=data.is_final,
        created_at=datetime.utcnow()
    )
    
    db.add(checkpoint)
    await db.commit()
    await db.refresh(checkpoint)
    
    return CheckpointResponse(
        id=checkpoint.id,
        run_id=checkpoint.run_id,
        name=checkpoint.name,
        step=checkpoint.step,
        epoch=checkpoint.epoch,
        metrics=checkpoint.metrics or {},
        storage_uri=checkpoint.storage_uri,
        size_bytes=checkpoint.size_bytes,
        checksum=checkpoint.checksum,
        is_best=checkpoint.is_best,
        is_final=checkpoint.is_final,
        created_at=checkpoint.created_at
    )


@router.post("/upload", response_model=CheckpointResponse, status_code=201)
async def upload_checkpoint(
    run_id: UUID = Form(...),
    file: UploadFile = File(...),
    name: Optional[str] = Form(None),
    step: Optional[int] = Form(None),
    epoch: Optional[int] = Form(None),
    metrics: Optional[str] = Form(None),
    is_best: bool = Form(False),
    is_final: bool = Form(False),
    db: AsyncSession = Depends(get_db)
):
    """Upload a checkpoint file."""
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
    
    checksum = hashlib.sha256(content).hexdigest()
    
    # Store file
    storage_path = f"{settings.ARTIFACT_LOCAL_PATH}/checkpoints/{run_id}"
    os.makedirs(storage_path, exist_ok=True)
    
    filename = name or file.filename or f"checkpoint_{step or epoch or 'final'}.pt"
    file_path = os.path.join(storage_path, filename)
    
    with open(file_path, "wb") as f:
        f.write(content)
    
    storage_uri = f"file://{file_path}"
    
    # Parse metrics
    import json
    metrics_dict = json.loads(metrics) if metrics else {}
    
    # Unmark previous best if needed
    if is_best:
        await db.execute(
            update(Checkpoint)
            .where(and_(Checkpoint.run_id == run_id, Checkpoint.is_best == True))
            .values(is_best=False)
        )
    
    checkpoint = Checkpoint(
        id=uuid4(),
        run_id=run_id,
        name=filename,
        step=step,
        epoch=epoch,
        metrics=metrics_dict,
        storage_uri=storage_uri,
        size_bytes=size_bytes,
        checksum=checksum,
        is_best=is_best,
        is_final=is_final,
        created_at=datetime.utcnow()
    )
    
    db.add(checkpoint)
    await db.commit()
    await db.refresh(checkpoint)
    
    return CheckpointResponse(
        id=checkpoint.id,
        run_id=checkpoint.run_id,
        name=checkpoint.name,
        step=checkpoint.step,
        epoch=checkpoint.epoch,
        metrics=checkpoint.metrics or {},
        storage_uri=checkpoint.storage_uri,
        size_bytes=checkpoint.size_bytes,
        checksum=checkpoint.checksum,
        is_best=checkpoint.is_best,
        is_final=checkpoint.is_final,
        created_at=checkpoint.created_at
    )


@router.get("", response_model=List[CheckpointResponse])
async def list_checkpoints(
    run_id: Optional[UUID] = Query(None),
    is_best: Optional[bool] = Query(None),
    is_final: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List checkpoints."""
    query = select(Checkpoint)
    
    if run_id:
        query = query.where(Checkpoint.run_id == run_id)
    if is_best is not None:
        query = query.where(Checkpoint.is_best == is_best)
    if is_final is not None:
        query = query.where(Checkpoint.is_final == is_final)
    
    query = query.order_by(Checkpoint.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    checkpoints = result.scalars().all()
    
    return [
        CheckpointResponse(
            id=c.id,
            run_id=c.run_id,
            name=c.name,
            step=c.step,
            epoch=c.epoch,
            metrics=c.metrics or {},
            storage_uri=c.storage_uri,
            size_bytes=c.size_bytes,
            checksum=c.checksum,
            is_best=c.is_best,
            is_final=c.is_final,
            created_at=c.created_at
        )
        for c in checkpoints
    ]


@router.get("/{checkpoint_id}", response_model=CheckpointResponse)
async def get_checkpoint(
    checkpoint_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get checkpoint by ID."""
    result = await db.execute(
        select(Checkpoint).where(Checkpoint.id == checkpoint_id)
    )
    checkpoint = result.scalar_one_or_none()
    
    if not checkpoint:
        raise HTTPException(status_code=404, detail="Checkpoint not found")
    
    return CheckpointResponse(
        id=checkpoint.id,
        run_id=checkpoint.run_id,
        name=checkpoint.name,
        step=checkpoint.step,
        epoch=checkpoint.epoch,
        metrics=checkpoint.metrics or {},
        storage_uri=checkpoint.storage_uri,
        size_bytes=checkpoint.size_bytes,
        checksum=checkpoint.checksum,
        is_best=checkpoint.is_best,
        is_final=checkpoint.is_final,
        created_at=checkpoint.created_at
    )


@router.get("/{checkpoint_id}/download")
async def download_checkpoint(
    checkpoint_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Download checkpoint file."""
    result = await db.execute(
        select(Checkpoint).where(Checkpoint.id == checkpoint_id)
    )
    checkpoint = result.scalar_one_or_none()
    
    if not checkpoint:
        raise HTTPException(status_code=404, detail="Checkpoint not found")
    
    if checkpoint.storage_uri.startswith("file://"):
        file_path = checkpoint.storage_uri[7:]
        
        if not os.path.exists(file_path):
            raise HTTPException(status_code=404, detail="Checkpoint file not found")
        
        def iter_file():
            with open(file_path, "rb") as f:
                yield from f
        
        filename = checkpoint.name or os.path.basename(file_path)
        
        return StreamingResponse(
            iter_file(),
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f"attachment; filename={filename}",
                "Content-Length": str(checkpoint.size_bytes)
            }
        )
    
    raise HTTPException(status_code=400, detail="Unsupported storage type")


@router.delete("/{checkpoint_id}")
async def delete_checkpoint(
    checkpoint_id: UUID = Path(...),
    delete_file: bool = Query(True),
    db: AsyncSession = Depends(get_db)
):
    """Delete a checkpoint."""
    result = await db.execute(
        select(Checkpoint).where(Checkpoint.id == checkpoint_id)
    )
    checkpoint = result.scalar_one_or_none()
    
    if not checkpoint:
        raise HTTPException(status_code=404, detail="Checkpoint not found")
    
    # Delete file
    if delete_file and checkpoint.storage_uri.startswith("file://"):
        file_path = checkpoint.storage_uri[7:]
        if os.path.exists(file_path):
            os.remove(file_path)
    
    await db.delete(checkpoint)
    await db.commit()
    
    return {"message": f"Checkpoint {checkpoint_id} deleted"}


@router.post("/{checkpoint_id}/mark-best")
async def mark_as_best(
    checkpoint_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Mark checkpoint as best."""
    result = await db.execute(
        select(Checkpoint).where(Checkpoint.id == checkpoint_id)
    )
    checkpoint = result.scalar_one_or_none()
    
    if not checkpoint:
        raise HTTPException(status_code=404, detail="Checkpoint not found")
    
    # Unmark previous best
    await db.execute(
        update(Checkpoint)
        .where(and_(
            Checkpoint.run_id == checkpoint.run_id,
            Checkpoint.is_best == True,
            Checkpoint.id != checkpoint_id
        ))
        .values(is_best=False)
    )
    
    checkpoint.is_best = True
    await db.commit()
    
    return {"checkpoint_id": str(checkpoint_id), "is_best": True}


@router.get("/run/{run_id}/best", response_model=Optional[CheckpointResponse])
async def get_best_checkpoint(
    run_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get best checkpoint for a run."""
    result = await db.execute(
        select(Checkpoint)
        .where(and_(Checkpoint.run_id == run_id, Checkpoint.is_best == True))
    )
    checkpoint = result.scalar_one_or_none()
    
    if not checkpoint:
        return None
    
    return CheckpointResponse(
        id=checkpoint.id,
        run_id=checkpoint.run_id,
        name=checkpoint.name,
        step=checkpoint.step,
        epoch=checkpoint.epoch,
        metrics=checkpoint.metrics or {},
        storage_uri=checkpoint.storage_uri,
        size_bytes=checkpoint.size_bytes,
        checksum=checkpoint.checksum,
        is_best=checkpoint.is_best,
        is_final=checkpoint.is_final,
        created_at=checkpoint.created_at
    )


@router.get("/run/{run_id}/latest", response_model=Optional[CheckpointResponse])
async def get_latest_checkpoint(
    run_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get latest checkpoint for a run."""
    result = await db.execute(
        select(Checkpoint)
        .where(Checkpoint.run_id == run_id)
        .order_by(Checkpoint.created_at.desc())
        .limit(1)
    )
    checkpoint = result.scalar_one_or_none()
    
    if not checkpoint:
        return None
    
    return CheckpointResponse(
        id=checkpoint.id,
        run_id=checkpoint.run_id,
        name=checkpoint.name,
        step=checkpoint.step,
        epoch=checkpoint.epoch,
        metrics=checkpoint.metrics or {},
        storage_uri=checkpoint.storage_uri,
        size_bytes=checkpoint.size_bytes,
        checksum=checkpoint.checksum,
        is_best=checkpoint.is_best,
        is_final=checkpoint.is_final,
        created_at=checkpoint.created_at
    )


@router.get("/stats")
async def get_checkpoint_stats(
    db: AsyncSession = Depends(get_db)
):
    """Get checkpoint statistics."""
    result = await db.execute(
        select(
            func.count(Checkpoint.id),
            func.sum(Checkpoint.size_bytes)
        )
    )
    total, size = result.one()
    
    best_count = await db.execute(
        select(func.count(Checkpoint.id))
        .where(Checkpoint.is_best == True)
    )
    
    return {
        "total_checkpoints": total or 0,
        "total_size_bytes": size or 0,
        "total_size_gb": round((size or 0) / (1024**3), 2),
        "best_checkpoints": best_count.scalar() or 0
    }
