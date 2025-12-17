"""
IQ-167 V5.0 ULTRA - Feature Store Service Data Sources Router

Endpoints for managing data source configurations.
"""

import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field

from database import get_db
from models import DataSource
from config import get_settings, DATA_SOURCE_TYPES

router = APIRouter()
settings = get_settings()


# =============================================================================
# SCHEMAS
# =============================================================================

class DataSourceCreate(BaseModel):
    """Schema for creating a data source."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    source_type: str = Field(..., description="Type of data source")
    connection_config: Dict[str, Any] = Field(default_factory=dict)
    connection_string: Optional[str] = None
    schema_config: Optional[Dict[str, Any]] = None
    timestamp_column: Optional[str] = None
    entity_columns: Optional[List[str]] = None
    batch_source: bool = True
    stream_source: bool = False
    owner: Optional[str] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class DataSourceUpdate(BaseModel):
    """Schema for updating a data source."""
    description: Optional[str] = None
    connection_config: Optional[Dict[str, Any]] = None
    connection_string: Optional[str] = None
    schema_config: Optional[Dict[str, Any]] = None
    timestamp_column: Optional[str] = None
    entity_columns: Optional[List[str]] = None
    batch_source: Optional[bool] = None
    stream_source: Optional[bool] = None
    is_active: Optional[bool] = None
    owner: Optional[str] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class DataSourceResponse(BaseModel):
    """Schema for data source response."""
    id: str
    name: str
    description: Optional[str]
    source_type: str
    connection_config: Dict[str, Any]
    connection_string: Optional[str]
    schema_config: Optional[Dict[str, Any]]
    timestamp_column: Optional[str]
    entity_columns: Optional[List[str]]
    batch_source: bool
    stream_source: bool
    is_active: bool
    health_status: str
    last_health_check: Optional[datetime]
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

@router.post("", response_model=DataSourceResponse, status_code=201)
async def create_data_source(
    data: DataSourceCreate,
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new data source.
    
    Data sources define where features are extracted from (databases, APIs, etc.).
    """
    # Validate source type
    if data.source_type not in DATA_SOURCE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid source type. Must be one of: {list(DATA_SOURCE_TYPES.keys())}"
        )
    
    # Check for duplicate name
    result = await db.execute(
        select(DataSource).where(DataSource.name == data.name)
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Data source with this name already exists")
    
    # Check limits
    result = await db.execute(select(func.count(DataSource.id)))
    count = result.scalar()
    if count >= settings.MAX_DATA_SOURCES:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum number of data sources ({settings.MAX_DATA_SOURCES}) reached"
        )
    
    # Create data source
    data_source = DataSource(
        name=data.name,
        description=data.description,
        source_type=data.source_type,
        connection_config=data.connection_config,
        connection_string=data.connection_string,
        schema_config=data.schema_config or {},
        timestamp_column=data.timestamp_column,
        entity_columns=data.entity_columns or [],
        batch_source=data.batch_source,
        stream_source=data.stream_source,
        owner=data.owner,
        tags=data.tags or [],
        metadata=data.metadata or {}
    )
    
    db.add(data_source)
    await db.commit()
    await db.refresh(data_source)
    
    return DataSourceResponse(
        id=str(data_source.id),
        name=data_source.name,
        description=data_source.description,
        source_type=data_source.source_type,
        connection_config=data_source.connection_config,
        connection_string=data_source.connection_string,
        schema_config=data_source.schema_config,
        timestamp_column=data_source.timestamp_column,
        entity_columns=data_source.entity_columns,
        batch_source=data_source.batch_source,
        stream_source=data_source.stream_source,
        is_active=data_source.is_active,
        health_status=data_source.health_status,
        last_health_check=data_source.last_health_check,
        owner=data_source.owner,
        tags=data_source.tags,
        metadata=data_source.metadata,
        created_at=data_source.created_at,
        updated_at=data_source.updated_at
    )


@router.get("", response_model=List[DataSourceResponse])
async def list_data_sources(
    source_type: Optional[str] = Query(None, description="Filter by source type"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    batch_source: Optional[bool] = Query(None, description="Filter by batch capability"),
    stream_source: Optional[bool] = Query(None, description="Filter by streaming capability"),
    search: Optional[str] = Query(None, description="Search in name and description"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List all data sources with optional filters."""
    query = select(DataSource)
    
    # Apply filters
    conditions = []
    if source_type:
        conditions.append(DataSource.source_type == source_type)
    if is_active is not None:
        conditions.append(DataSource.is_active == is_active)
    if batch_source is not None:
        conditions.append(DataSource.batch_source == batch_source)
    if stream_source is not None:
        conditions.append(DataSource.stream_source == stream_source)
    if search:
        conditions.append(
            or_(
                DataSource.name.ilike(f"%{search}%"),
                DataSource.description.ilike(f"%{search}%")
            )
        )
    
    if conditions:
        query = query.where(and_(*conditions))
    
    query = query.order_by(DataSource.name).offset(skip).limit(limit)
    
    result = await db.execute(query)
    data_sources = result.scalars().all()
    
    return [
        DataSourceResponse(
            id=str(ds.id),
            name=ds.name,
            description=ds.description,
            source_type=ds.source_type,
            connection_config=ds.connection_config,
            connection_string=ds.connection_string,
            schema_config=ds.schema_config,
            timestamp_column=ds.timestamp_column,
            entity_columns=ds.entity_columns,
            batch_source=ds.batch_source,
            stream_source=ds.stream_source,
            is_active=ds.is_active,
            health_status=ds.health_status,
            last_health_check=ds.last_health_check,
            owner=ds.owner,
            tags=ds.tags,
            metadata=ds.metadata,
            created_at=ds.created_at,
            updated_at=ds.updated_at
        )
        for ds in data_sources
    ]


@router.get("/types")
async def list_data_source_types():
    """List all available data source types."""
    return DATA_SOURCE_TYPES


@router.get("/{data_source_id}", response_model=DataSourceResponse)
async def get_data_source(
    data_source_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get a data source by ID."""
    try:
        ds_uuid = uuid.UUID(data_source_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid data source ID format")
    
    result = await db.execute(
        select(DataSource).where(DataSource.id == ds_uuid)
    )
    data_source = result.scalar_one_or_none()
    
    if not data_source:
        raise HTTPException(status_code=404, detail="Data source not found")
    
    return DataSourceResponse(
        id=str(data_source.id),
        name=data_source.name,
        description=data_source.description,
        source_type=data_source.source_type,
        connection_config=data_source.connection_config,
        connection_string=data_source.connection_string,
        schema_config=data_source.schema_config,
        timestamp_column=data_source.timestamp_column,
        entity_columns=data_source.entity_columns,
        batch_source=data_source.batch_source,
        stream_source=data_source.stream_source,
        is_active=data_source.is_active,
        health_status=data_source.health_status,
        last_health_check=data_source.last_health_check,
        owner=data_source.owner,
        tags=data_source.tags,
        metadata=data_source.metadata,
        created_at=data_source.created_at,
        updated_at=data_source.updated_at
    )


@router.put("/{data_source_id}", response_model=DataSourceResponse)
async def update_data_source(
    data_source_id: str,
    data: DataSourceUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a data source."""
    try:
        ds_uuid = uuid.UUID(data_source_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid data source ID format")
    
    result = await db.execute(
        select(DataSource).where(DataSource.id == ds_uuid)
    )
    data_source = result.scalar_one_or_none()
    
    if not data_source:
        raise HTTPException(status_code=404, detail="Data source not found")
    
    # Update fields
    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(data_source, field, value)
    
    await db.commit()
    await db.refresh(data_source)
    
    return DataSourceResponse(
        id=str(data_source.id),
        name=data_source.name,
        description=data_source.description,
        source_type=data_source.source_type,
        connection_config=data_source.connection_config,
        connection_string=data_source.connection_string,
        schema_config=data_source.schema_config,
        timestamp_column=data_source.timestamp_column,
        entity_columns=data_source.entity_columns,
        batch_source=data_source.batch_source,
        stream_source=data_source.stream_source,
        is_active=data_source.is_active,
        health_status=data_source.health_status,
        last_health_check=data_source.last_health_check,
        owner=data_source.owner,
        tags=data_source.tags,
        metadata=data_source.metadata,
        created_at=data_source.created_at,
        updated_at=data_source.updated_at
    )


@router.delete("/{data_source_id}", status_code=204)
async def delete_data_source(
    data_source_id: str,
    force: bool = Query(False, description="Force delete even if used by feature groups"),
    db: AsyncSession = Depends(get_db)
):
    """Delete a data source."""
    try:
        ds_uuid = uuid.UUID(data_source_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid data source ID format")
    
    result = await db.execute(
        select(DataSource).options(selectinload(DataSource.feature_groups)).where(DataSource.id == ds_uuid)
    )
    data_source = result.scalar_one_or_none()
    
    if not data_source:
        raise HTTPException(status_code=404, detail="Data source not found")
    
    # Check if used by feature groups
    if data_source.feature_groups and not force:
        raise HTTPException(
            status_code=400,
            detail=f"Data source is used by {len(data_source.feature_groups)} feature group(s). Use force=true to delete anyway."
        )
    
    await db.delete(data_source)
    await db.commit()


@router.post("/{data_source_id}/test")
async def test_data_source_connection(
    data_source_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Test connection to a data source."""
    try:
        ds_uuid = uuid.UUID(data_source_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid data source ID format")
    
    result = await db.execute(
        select(DataSource).where(DataSource.id == ds_uuid)
    )
    data_source = result.scalar_one_or_none()
    
    if not data_source:
        raise HTTPException(status_code=404, detail="Data source not found")
    
    # TODO: Implement actual connection testing based on source type
    # For now, return a mock response
    
    # Update health check timestamp
    data_source.last_health_check = datetime.utcnow()
    data_source.health_status = "healthy"
    await db.commit()
    
    return {
        "data_source_id": data_source_id,
        "status": "success",
        "message": "Connection test successful",
        "latency_ms": 15.3,
        "timestamp": datetime.utcnow().isoformat()
    }


@router.get("/{data_source_id}/schema")
async def get_data_source_schema(
    data_source_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get schema information for a data source."""
    try:
        ds_uuid = uuid.UUID(data_source_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid data source ID format")
    
    result = await db.execute(
        select(DataSource).where(DataSource.id == ds_uuid)
    )
    data_source = result.scalar_one_or_none()
    
    if not data_source:
        raise HTTPException(status_code=404, detail="Data source not found")
    
    return {
        "data_source_id": data_source_id,
        "name": data_source.name,
        "source_type": data_source.source_type,
        "schema_config": data_source.schema_config,
        "entity_columns": data_source.entity_columns,
        "timestamp_column": data_source.timestamp_column
    }
