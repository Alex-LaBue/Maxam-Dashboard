"""
IQ-167 V5.0 ULTRA - Feature Store Service Training Datasets Router

Endpoints for generating training datasets from features for ML models.
"""

import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field

from database import get_db
from models import TrainingDataset, FeatureView
from config import get_settings

router = APIRouter()
settings = get_settings()


# =============================================================================
# SCHEMAS
# =============================================================================

class TrainingDatasetCreate(BaseModel):
    """Schema for creating a training dataset."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    entity_type: str = Field(..., description="Entity type for dataset")
    entity_source: Optional[str] = None
    feature_view_id: Optional[str] = None
    feature_references: Optional[List[Dict[str, Any]]] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    timestamp_column: Optional[str] = None
    label_column: Optional[str] = None
    label_source: Optional[str] = None
    train_ratio: float = Field(default=0.7, ge=0, le=1)
    validation_ratio: float = Field(default=0.15, ge=0, le=1)
    test_ratio: float = Field(default=0.15, ge=0, le=1)
    split_method: str = Field(default="time")
    output_format: str = Field(default="parquet")
    output_path: Optional[str] = None
    owner: Optional[str] = None
    experiment_id: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class TrainingDatasetUpdate(BaseModel):
    """Schema for updating a training dataset."""
    description: Optional[str] = None
    label_column: Optional[str] = None
    label_source: Optional[str] = None
    train_ratio: Optional[float] = None
    validation_ratio: Optional[float] = None
    test_ratio: Optional[float] = None
    split_method: Optional[str] = None
    output_format: Optional[str] = None
    output_path: Optional[str] = None
    owner: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class TrainingDatasetResponse(BaseModel):
    """Schema for training dataset response."""
    id: str
    name: str
    description: Optional[str]
    entity_type: str
    entity_source: Optional[str]
    feature_view_id: Optional[str]
    feature_references: List[Dict[str, Any]]
    start_time: Optional[datetime]
    end_time: Optional[datetime]
    timestamp_column: Optional[str]
    label_column: Optional[str]
    label_source: Optional[str]
    train_ratio: float
    validation_ratio: float
    test_ratio: float
    split_method: str
    output_format: str
    output_path: Optional[str]
    status: str
    generation_started_at: Optional[datetime]
    generation_completed_at: Optional[datetime]
    row_count: Optional[int]
    file_size_bytes: Optional[int]
    storage_uri: Optional[str]
    owner: Optional[str]
    experiment_id: Optional[str]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


# =============================================================================
# BACKGROUND TASKS
# =============================================================================

async def generate_training_dataset(dataset_id: str, db: AsyncSession):
    """
    Background task to generate training dataset.
    
    In production, this would:
    1. Query features from offline store
    2. Join with labels
    3. Split into train/val/test
    4. Save to output format
    """
    try:
        result = await db.execute(
            select(TrainingDataset).where(TrainingDataset.id == uuid.UUID(dataset_id))
        )
        dataset = result.scalar_one_or_none()
        
        if not dataset:
            return
        
        # Update status
        dataset.status = "generating"
        dataset.generation_started_at = datetime.utcnow()
        await db.commit()
        
        # Simulate dataset generation
        import asyncio
        await asyncio.sleep(2)  # Simulate work
        
        # Complete
        dataset.status = "ready"
        dataset.generation_completed_at = datetime.utcnow()
        dataset.row_count = 10000  # Simulated
        dataset.file_size_bytes = 1024 * 1024 * 10  # 10MB simulated
        dataset.storage_uri = f"s3://{settings.S3_BUCKET}/training-datasets/{dataset_id}/data.parquet"
        
        await db.commit()
        
    except Exception as e:
        dataset.status = "failed"
        dataset.metadata["error"] = str(e)
        await db.commit()


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.post("", response_model=TrainingDatasetResponse, status_code=201)
async def create_training_dataset(
    data: TrainingDatasetCreate,
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new training dataset definition.
    """
    # Validate ratios sum to 1
    total_ratio = data.train_ratio + data.validation_ratio + data.test_ratio
    if abs(total_ratio - 1.0) > 0.001:
        raise HTTPException(
            status_code=400,
            detail=f"Train/validation/test ratios must sum to 1.0, got {total_ratio}"
        )
    
    # Validate split method
    valid_split_methods = ["time", "random", "stratified"]
    if data.split_method not in valid_split_methods:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid split method. Must be one of: {valid_split_methods}"
        )
    
    # Validate output format
    valid_formats = ["parquet", "csv", "tfrecord", "arrow"]
    if data.output_format not in valid_formats:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid output format. Must be one of: {valid_formats}"
        )
    
    # Check for duplicate name
    result = await db.execute(
        select(TrainingDataset).where(TrainingDataset.name == data.name)
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Training dataset with this name already exists")
    
    # Validate feature view if provided
    feature_view_uuid = None
    if data.feature_view_id:
        try:
            feature_view_uuid = uuid.UUID(data.feature_view_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid feature view ID format")
        
        result = await db.execute(
            select(FeatureView).where(FeatureView.id == feature_view_uuid)
        )
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Feature view not found")
    
    # Create dataset
    experiment_uuid = None
    if data.experiment_id:
        try:
            experiment_uuid = uuid.UUID(data.experiment_id)
        except ValueError:
            pass
    
    dataset = TrainingDataset(
        name=data.name,
        description=data.description,
        entity_type=data.entity_type,
        entity_source=data.entity_source,
        feature_view_id=feature_view_uuid,
        feature_references=data.feature_references or [],
        start_time=data.start_time,
        end_time=data.end_time,
        timestamp_column=data.timestamp_column,
        label_column=data.label_column,
        label_source=data.label_source,
        train_ratio=data.train_ratio,
        validation_ratio=data.validation_ratio,
        test_ratio=data.test_ratio,
        split_method=data.split_method,
        output_format=data.output_format,
        output_path=data.output_path,
        owner=data.owner,
        experiment_id=experiment_uuid,
        metadata=data.metadata or {},
        status="created"
    )
    
    db.add(dataset)
    await db.commit()
    await db.refresh(dataset)
    
    return TrainingDatasetResponse(
        id=str(dataset.id),
        name=dataset.name,
        description=dataset.description,
        entity_type=dataset.entity_type,
        entity_source=dataset.entity_source,
        feature_view_id=str(dataset.feature_view_id) if dataset.feature_view_id else None,
        feature_references=dataset.feature_references,
        start_time=dataset.start_time,
        end_time=dataset.end_time,
        timestamp_column=dataset.timestamp_column,
        label_column=dataset.label_column,
        label_source=dataset.label_source,
        train_ratio=dataset.train_ratio,
        validation_ratio=dataset.validation_ratio,
        test_ratio=dataset.test_ratio,
        split_method=dataset.split_method,
        output_format=dataset.output_format,
        output_path=dataset.output_path,
        status=dataset.status,
        generation_started_at=dataset.generation_started_at,
        generation_completed_at=dataset.generation_completed_at,
        row_count=dataset.row_count,
        file_size_bytes=dataset.file_size_bytes,
        storage_uri=dataset.storage_uri,
        owner=dataset.owner,
        experiment_id=str(dataset.experiment_id) if dataset.experiment_id else None,
        metadata=dataset.metadata,
        created_at=dataset.created_at,
        updated_at=dataset.updated_at
    )


@router.get("", response_model=List[TrainingDatasetResponse])
async def list_training_datasets(
    entity_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    owner: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List all training datasets."""
    query = select(TrainingDataset)
    
    conditions = []
    if entity_type:
        conditions.append(TrainingDataset.entity_type == entity_type)
    if status:
        conditions.append(TrainingDataset.status == status)
    if owner:
        conditions.append(TrainingDataset.owner == owner)
    if search:
        conditions.append(
            or_(
                TrainingDataset.name.ilike(f"%{search}%"),
                TrainingDataset.description.ilike(f"%{search}%")
            )
        )
    
    if conditions:
        query = query.where(and_(*conditions))
    
    query = query.order_by(TrainingDataset.created_at.desc()).offset(skip).limit(limit)
    
    result = await db.execute(query)
    datasets = result.scalars().all()
    
    return [
        TrainingDatasetResponse(
            id=str(d.id),
            name=d.name,
            description=d.description,
            entity_type=d.entity_type,
            entity_source=d.entity_source,
            feature_view_id=str(d.feature_view_id) if d.feature_view_id else None,
            feature_references=d.feature_references,
            start_time=d.start_time,
            end_time=d.end_time,
            timestamp_column=d.timestamp_column,
            label_column=d.label_column,
            label_source=d.label_source,
            train_ratio=d.train_ratio,
            validation_ratio=d.validation_ratio,
            test_ratio=d.test_ratio,
            split_method=d.split_method,
            output_format=d.output_format,
            output_path=d.output_path,
            status=d.status,
            generation_started_at=d.generation_started_at,
            generation_completed_at=d.generation_completed_at,
            row_count=d.row_count,
            file_size_bytes=d.file_size_bytes,
            storage_uri=d.storage_uri,
            owner=d.owner,
            experiment_id=str(d.experiment_id) if d.experiment_id else None,
            metadata=d.metadata,
            created_at=d.created_at,
            updated_at=d.updated_at
        )
        for d in datasets
    ]


@router.get("/{dataset_id}", response_model=TrainingDatasetResponse)
async def get_training_dataset(
    dataset_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a training dataset by ID."""
    try:
        d_uuid = uuid.UUID(dataset_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid dataset ID format")
    
    result = await db.execute(
        select(TrainingDataset).where(TrainingDataset.id == d_uuid)
    )
    dataset = result.scalar_one_or_none()
    
    if not dataset:
        raise HTTPException(status_code=404, detail="Training dataset not found")
    
    return TrainingDatasetResponse(
        id=str(dataset.id),
        name=dataset.name,
        description=dataset.description,
        entity_type=dataset.entity_type,
        entity_source=dataset.entity_source,
        feature_view_id=str(dataset.feature_view_id) if dataset.feature_view_id else None,
        feature_references=dataset.feature_references,
        start_time=dataset.start_time,
        end_time=dataset.end_time,
        timestamp_column=dataset.timestamp_column,
        label_column=dataset.label_column,
        label_source=dataset.label_source,
        train_ratio=dataset.train_ratio,
        validation_ratio=dataset.validation_ratio,
        test_ratio=dataset.test_ratio,
        split_method=dataset.split_method,
        output_format=dataset.output_format,
        output_path=dataset.output_path,
        status=dataset.status,
        generation_started_at=dataset.generation_started_at,
        generation_completed_at=dataset.generation_completed_at,
        row_count=dataset.row_count,
        file_size_bytes=dataset.file_size_bytes,
        storage_uri=dataset.storage_uri,
        owner=dataset.owner,
        experiment_id=str(dataset.experiment_id) if dataset.experiment_id else None,
        metadata=dataset.metadata,
        created_at=dataset.created_at,
        updated_at=dataset.updated_at
    )


@router.post("/{dataset_id}/generate")
async def generate_dataset(
    dataset_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Start generating the training dataset."""
    try:
        d_uuid = uuid.UUID(dataset_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid dataset ID format")
    
    result = await db.execute(
        select(TrainingDataset).where(TrainingDataset.id == d_uuid)
    )
    dataset = result.scalar_one_or_none()
    
    if not dataset:
        raise HTTPException(status_code=404, detail="Training dataset not found")
    
    if dataset.status == "generating":
        raise HTTPException(status_code=400, detail="Dataset is already being generated")
    
    # Start generation
    background_tasks.add_task(generate_training_dataset, dataset_id, db)
    
    return {
        "message": "Dataset generation started",
        "dataset_id": dataset_id,
        "status": "generating"
    }


@router.delete("/{dataset_id}", status_code=204)
async def delete_training_dataset(
    dataset_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a training dataset."""
    try:
        d_uuid = uuid.UUID(dataset_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid dataset ID format")
    
    result = await db.execute(
        select(TrainingDataset).where(TrainingDataset.id == d_uuid)
    )
    dataset = result.scalar_one_or_none()
    
    if not dataset:
        raise HTTPException(status_code=404, detail="Training dataset not found")
    
    if dataset.status == "generating":
        raise HTTPException(status_code=400, detail="Cannot delete dataset while generating")
    
    await db.delete(dataset)
    await db.commit()
