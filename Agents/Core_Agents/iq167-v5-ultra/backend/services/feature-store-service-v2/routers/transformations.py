"""
IQ-167 V5.0 ULTRA - Feature Store Service Transformations Router

Endpoints for managing reusable feature transformations.
"""

import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from pydantic import BaseModel, Field

from database import get_db
from models import Transformation
from config import get_settings, TRANSFORMATION_TYPES

router = APIRouter()
settings = get_settings()


# =============================================================================
# SCHEMAS
# =============================================================================

class TransformationCreate(BaseModel):
    """Schema for creating a transformation."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    transformation_type: str = Field(..., description="Type of transformation")
    parameters: Optional[Dict[str, Any]] = None
    custom_function: Optional[str] = None
    module_path: Optional[str] = None
    function_name: Optional[str] = None
    input_types: Optional[List[str]] = None
    output_type: Optional[str] = None
    owner: Optional[str] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class TransformationUpdate(BaseModel):
    """Schema for updating a transformation."""
    description: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    custom_function: Optional[str] = None
    module_path: Optional[str] = None
    function_name: Optional[str] = None
    input_types: Optional[List[str]] = None
    output_type: Optional[str] = None
    owner: Optional[str] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class TransformationFitRequest(BaseModel):
    """Schema for fitting a transformation to data."""
    data_sample: List[Any] = Field(..., description="Sample data to fit transformation")


class TransformationResponse(BaseModel):
    """Schema for transformation response."""
    id: str
    name: str
    description: Optional[str]
    transformation_type: str
    parameters: Dict[str, Any]
    custom_function: Optional[str]
    module_path: Optional[str]
    function_name: Optional[str]
    input_types: List[str]
    output_type: Optional[str]
    is_fitted: bool
    fitted_params: Dict[str, Any]
    fitted_at: Optional[datetime]
    version: int
    is_current: bool
    owner: Optional[str]
    tags: List[str]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.post("", response_model=TransformationResponse, status_code=201)
async def create_transformation(
    data: TransformationCreate,
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new reusable transformation.
    
    Transformations can be applied to features during materialization.
    """
    # Validate transformation type
    if data.transformation_type not in TRANSFORMATION_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid transformation type. Must be one of: {list(TRANSFORMATION_TYPES.keys())}"
        )
    
    # Check for duplicate name
    result = await db.execute(
        select(Transformation).where(Transformation.name == data.name)
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Transformation with this name already exists")
    
    # Check limits
    result = await db.execute(select(func.count(Transformation.id)))
    count = result.scalar()
    if count >= settings.MAX_TRANSFORMATIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum number of transformations ({settings.MAX_TRANSFORMATIONS}) reached"
        )
    
    # Validate custom transformation requirements
    if data.transformation_type == "custom":
        if not data.function_name:
            raise HTTPException(
                status_code=400,
                detail="Custom transformations require function_name"
            )
    
    # Create transformation
    transformation = Transformation(
        name=data.name,
        description=data.description,
        transformation_type=data.transformation_type,
        parameters=data.parameters or {},
        custom_function=data.custom_function,
        module_path=data.module_path,
        function_name=data.function_name,
        input_types=data.input_types or [],
        output_type=data.output_type,
        owner=data.owner,
        tags=data.tags or [],
        metadata=data.metadata or {}
    )
    
    db.add(transformation)
    await db.commit()
    await db.refresh(transformation)
    
    return TransformationResponse(
        id=str(transformation.id),
        name=transformation.name,
        description=transformation.description,
        transformation_type=transformation.transformation_type,
        parameters=transformation.parameters,
        custom_function=transformation.custom_function,
        module_path=transformation.module_path,
        function_name=transformation.function_name,
        input_types=transformation.input_types,
        output_type=transformation.output_type,
        is_fitted=transformation.is_fitted,
        fitted_params=transformation.fitted_params,
        fitted_at=transformation.fitted_at,
        version=transformation.version,
        is_current=transformation.is_current,
        owner=transformation.owner,
        tags=transformation.tags,
        metadata=transformation.metadata,
        created_at=transformation.created_at,
        updated_at=transformation.updated_at
    )


@router.get("", response_model=List[TransformationResponse])
async def list_transformations(
    transformation_type: Optional[str] = Query(None, description="Filter by type"),
    is_fitted: Optional[bool] = Query(None, description="Filter by fitted status"),
    search: Optional[str] = Query(None, description="Search in name and description"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List all transformations with optional filters."""
    query = select(Transformation)
    
    conditions = []
    if transformation_type:
        conditions.append(Transformation.transformation_type == transformation_type)
    if is_fitted is not None:
        conditions.append(Transformation.is_fitted == is_fitted)
    if search:
        conditions.append(
            or_(
                Transformation.name.ilike(f"%{search}%"),
                Transformation.description.ilike(f"%{search}%")
            )
        )
    
    if conditions:
        query = query.where(and_(*conditions))
    
    query = query.order_by(Transformation.name).offset(skip).limit(limit)
    
    result = await db.execute(query)
    transformations = result.scalars().all()
    
    return [
        TransformationResponse(
            id=str(t.id),
            name=t.name,
            description=t.description,
            transformation_type=t.transformation_type,
            parameters=t.parameters,
            custom_function=t.custom_function,
            module_path=t.module_path,
            function_name=t.function_name,
            input_types=t.input_types,
            output_type=t.output_type,
            is_fitted=t.is_fitted,
            fitted_params=t.fitted_params,
            fitted_at=t.fitted_at,
            version=t.version,
            is_current=t.is_current,
            owner=t.owner,
            tags=t.tags,
            metadata=t.metadata,
            created_at=t.created_at,
            updated_at=t.updated_at
        )
        for t in transformations
    ]


@router.get("/types")
async def list_transformation_types():
    """List all available transformation types."""
    return TRANSFORMATION_TYPES


@router.get("/{transformation_id}", response_model=TransformationResponse)
async def get_transformation(
    transformation_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a transformation by ID."""
    try:
        t_uuid = uuid.UUID(transformation_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid transformation ID format")
    
    result = await db.execute(
        select(Transformation).where(Transformation.id == t_uuid)
    )
    transformation = result.scalar_one_or_none()
    
    if not transformation:
        raise HTTPException(status_code=404, detail="Transformation not found")
    
    return TransformationResponse(
        id=str(transformation.id),
        name=transformation.name,
        description=transformation.description,
        transformation_type=transformation.transformation_type,
        parameters=transformation.parameters,
        custom_function=transformation.custom_function,
        module_path=transformation.module_path,
        function_name=transformation.function_name,
        input_types=transformation.input_types,
        output_type=transformation.output_type,
        is_fitted=transformation.is_fitted,
        fitted_params=transformation.fitted_params,
        fitted_at=transformation.fitted_at,
        version=transformation.version,
        is_current=transformation.is_current,
        owner=transformation.owner,
        tags=transformation.tags,
        metadata=transformation.metadata,
        created_at=transformation.created_at,
        updated_at=transformation.updated_at
    )


@router.put("/{transformation_id}", response_model=TransformationResponse)
async def update_transformation(
    transformation_id: str,
    data: TransformationUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a transformation."""
    try:
        t_uuid = uuid.UUID(transformation_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid transformation ID format")
    
    result = await db.execute(
        select(Transformation).where(Transformation.id == t_uuid)
    )
    transformation = result.scalar_one_or_none()
    
    if not transformation:
        raise HTTPException(status_code=404, detail="Transformation not found")
    
    # Update fields
    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(transformation, field, value)
    
    await db.commit()
    await db.refresh(transformation)
    
    return TransformationResponse(
        id=str(transformation.id),
        name=transformation.name,
        description=transformation.description,
        transformation_type=transformation.transformation_type,
        parameters=transformation.parameters,
        custom_function=transformation.custom_function,
        module_path=transformation.module_path,
        function_name=transformation.function_name,
        input_types=transformation.input_types,
        output_type=transformation.output_type,
        is_fitted=transformation.is_fitted,
        fitted_params=transformation.fitted_params,
        fitted_at=transformation.fitted_at,
        version=transformation.version,
        is_current=transformation.is_current,
        owner=transformation.owner,
        tags=transformation.tags,
        metadata=transformation.metadata,
        created_at=transformation.created_at,
        updated_at=transformation.updated_at
    )


@router.delete("/{transformation_id}", status_code=204)
async def delete_transformation(
    transformation_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a transformation."""
    try:
        t_uuid = uuid.UUID(transformation_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid transformation ID format")
    
    result = await db.execute(
        select(Transformation).where(Transformation.id == t_uuid)
    )
    transformation = result.scalar_one_or_none()
    
    if not transformation:
        raise HTTPException(status_code=404, detail="Transformation not found")
    
    await db.delete(transformation)
    await db.commit()


@router.post("/{transformation_id}/fit")
async def fit_transformation(
    transformation_id: str,
    data: TransformationFitRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Fit a transformation to sample data.
    
    This computes the parameters needed for the transformation (e.g., mean/std for standardization).
    """
    try:
        t_uuid = uuid.UUID(transformation_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid transformation ID format")
    
    result = await db.execute(
        select(Transformation).where(Transformation.id == t_uuid)
    )
    transformation = result.scalar_one_or_none()
    
    if not transformation:
        raise HTTPException(status_code=404, detail="Transformation not found")
    
    # Compute fitted parameters based on transformation type
    fitted_params = {}
    
    if transformation.transformation_type == "standardize":
        import statistics
        values = [float(v) for v in data.data_sample if v is not None]
        if values:
            fitted_params["mean"] = statistics.mean(values)
            fitted_params["std"] = statistics.stdev(values) if len(values) > 1 else 1.0
    
    elif transformation.transformation_type == "normalize":
        values = [float(v) for v in data.data_sample if v is not None]
        if values:
            fitted_params["min"] = min(values)
            fitted_params["max"] = max(values)
    
    elif transformation.transformation_type == "clip":
        values = [float(v) for v in data.data_sample if v is not None]
        if values:
            import statistics
            mean = statistics.mean(values)
            std = statistics.stdev(values) if len(values) > 1 else 1.0
            fitted_params["min"] = mean - 3 * std
            fitted_params["max"] = mean + 3 * std
    
    elif transformation.transformation_type == "onehot":
        unique_values = list(set(str(v) for v in data.data_sample if v is not None))
        fitted_params["categories"] = sorted(unique_values)
    
    elif transformation.transformation_type == "bucket":
        values = [float(v) for v in data.data_sample if v is not None]
        if values:
            import statistics
            min_val = min(values)
            max_val = max(values)
            num_buckets = transformation.parameters.get("num_buckets", 10)
            step = (max_val - min_val) / num_buckets
            fitted_params["boundaries"] = [min_val + i * step for i in range(1, num_buckets)]
    
    else:
        fitted_params = {"sample_size": len(data.data_sample)}
    
    # Update transformation
    transformation.fitted_params = fitted_params
    transformation.is_fitted = True
    transformation.fitted_at = datetime.utcnow()
    
    await db.commit()
    
    return {
        "message": "Transformation fitted successfully",
        "transformation_id": transformation_id,
        "fitted_params": fitted_params,
        "fitted_at": transformation.fitted_at.isoformat()
    }


@router.post("/{transformation_id}/apply")
async def apply_transformation(
    transformation_id: str,
    values: List[Any],
    db: AsyncSession = Depends(get_db)
):
    """Apply a transformation to a list of values."""
    try:
        t_uuid = uuid.UUID(transformation_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid transformation ID format")
    
    result = await db.execute(
        select(Transformation).where(Transformation.id == t_uuid)
    )
    transformation = result.scalar_one_or_none()
    
    if not transformation:
        raise HTTPException(status_code=404, detail="Transformation not found")
    
    # Apply transformation
    transformed = []
    t_type = transformation.transformation_type
    params = {**transformation.parameters, **transformation.fitted_params}
    
    for value in values:
        if value is None:
            transformed.append(None)
            continue
        
        try:
            if t_type == "identity":
                transformed.append(value)
            elif t_type == "standardize":
                mean = params.get("mean", 0)
                std = params.get("std", 1)
                transformed.append((float(value) - mean) / std if std != 0 else 0)
            elif t_type == "normalize":
                min_val = params.get("min", 0)
                max_val = params.get("max", 1)
                range_val = max_val - min_val
                transformed.append((float(value) - min_val) / range_val if range_val != 0 else 0)
            elif t_type == "log":
                import math
                offset = params.get("offset", 1)
                transformed.append(math.log(float(value) + offset))
            elif t_type == "log1p":
                import math
                transformed.append(math.log1p(float(value)))
            elif t_type == "sqrt":
                import math
                transformed.append(math.sqrt(max(0, float(value))))
            elif t_type == "clip":
                min_val = params.get("min", float("-inf"))
                max_val = params.get("max", float("inf"))
                transformed.append(max(min_val, min(max_val, float(value))))
            else:
                transformed.append(value)
        except (ValueError, TypeError):
            transformed.append(None)
    
    return {
        "transformation_id": transformation_id,
        "transformation_type": t_type,
        "input_count": len(values),
        "output_count": len(transformed),
        "transformed_values": transformed
    }
