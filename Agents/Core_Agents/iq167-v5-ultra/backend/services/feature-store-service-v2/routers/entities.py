"""
IQ-167 V5.0 ULTRA - Feature Store Service Entities Router

Endpoints for managing entity type definitions.
"""

import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_
from pydantic import BaseModel, Field

from database import get_db
from models import Entity
from config import get_settings, ENTITY_TYPES

router = APIRouter()
settings = get_settings()


# =============================================================================
# SCHEMAS
# =============================================================================

class EntityCreate(BaseModel):
    """Schema for creating an entity type."""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    id_column: str = Field(..., min_length=1, max_length=255)
    id_type: str = Field(default="string")
    common_features: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class EntityUpdate(BaseModel):
    """Schema for updating an entity type."""
    description: Optional[str] = None
    id_column: Optional[str] = None
    id_type: Optional[str] = None
    common_features: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class EntityResponse(BaseModel):
    """Schema for entity type response."""
    id: str
    name: str
    description: Optional[str]
    id_column: str
    id_type: str
    common_features: List[str]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.post("", response_model=EntityResponse, status_code=201)
async def create_entity(
    data: EntityCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new entity type."""
    # Validate id_type
    valid_id_types = ["string", "int64", "uuid"]
    if data.id_type not in valid_id_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid id_type. Must be one of: {valid_id_types}"
        )
    
    # Check for duplicate name
    result = await db.execute(
        select(Entity).where(Entity.name == data.name)
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Entity type with this name already exists")
    
    # Create entity
    entity = Entity(
        name=data.name,
        description=data.description,
        id_column=data.id_column,
        id_type=data.id_type,
        common_features=data.common_features or [],
        metadata=data.metadata or {}
    )
    
    db.add(entity)
    await db.commit()
    await db.refresh(entity)
    
    return EntityResponse(
        id=str(entity.id),
        name=entity.name,
        description=entity.description,
        id_column=entity.id_column,
        id_type=entity.id_type,
        common_features=entity.common_features,
        metadata=entity.metadata,
        created_at=entity.created_at,
        updated_at=entity.updated_at
    )


@router.get("", response_model=List[EntityResponse])
async def list_entities(
    search: Optional[str] = Query(None, description="Search in name and description"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List all entity types."""
    query = select(Entity)
    
    if search:
        query = query.where(
            or_(
                Entity.name.ilike(f"%{search}%"),
                Entity.description.ilike(f"%{search}%")
            )
        )
    
    query = query.order_by(Entity.name).offset(skip).limit(limit)
    
    result = await db.execute(query)
    entities = result.scalars().all()
    
    return [
        EntityResponse(
            id=str(e.id),
            name=e.name,
            description=e.description,
            id_column=e.id_column,
            id_type=e.id_type,
            common_features=e.common_features,
            metadata=e.metadata,
            created_at=e.created_at,
            updated_at=e.updated_at
        )
        for e in entities
    ]


@router.get("/defaults")
async def get_default_entities():
    """Get default entity types from configuration."""
    return ENTITY_TYPES


@router.get("/{entity_id}", response_model=EntityResponse)
async def get_entity(
    entity_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get an entity type by ID."""
    try:
        e_uuid = uuid.UUID(entity_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid entity ID format")
    
    result = await db.execute(
        select(Entity).where(Entity.id == e_uuid)
    )
    entity = result.scalar_one_or_none()
    
    if not entity:
        raise HTTPException(status_code=404, detail="Entity type not found")
    
    return EntityResponse(
        id=str(entity.id),
        name=entity.name,
        description=entity.description,
        id_column=entity.id_column,
        id_type=entity.id_type,
        common_features=entity.common_features,
        metadata=entity.metadata,
        created_at=entity.created_at,
        updated_at=entity.updated_at
    )


@router.get("/by-name/{name}", response_model=EntityResponse)
async def get_entity_by_name(
    name: str,
    db: AsyncSession = Depends(get_db)
):
    """Get an entity type by name."""
    result = await db.execute(
        select(Entity).where(Entity.name == name)
    )
    entity = result.scalar_one_or_none()
    
    if not entity:
        raise HTTPException(status_code=404, detail="Entity type not found")
    
    return EntityResponse(
        id=str(entity.id),
        name=entity.name,
        description=entity.description,
        id_column=entity.id_column,
        id_type=entity.id_type,
        common_features=entity.common_features,
        metadata=entity.metadata,
        created_at=entity.created_at,
        updated_at=entity.updated_at
    )


@router.put("/{entity_id}", response_model=EntityResponse)
async def update_entity(
    entity_id: str,
    data: EntityUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update an entity type."""
    try:
        e_uuid = uuid.UUID(entity_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid entity ID format")
    
    result = await db.execute(
        select(Entity).where(Entity.id == e_uuid)
    )
    entity = result.scalar_one_or_none()
    
    if not entity:
        raise HTTPException(status_code=404, detail="Entity type not found")
    
    # Update fields
    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(entity, field, value)
    
    await db.commit()
    await db.refresh(entity)
    
    return EntityResponse(
        id=str(entity.id),
        name=entity.name,
        description=entity.description,
        id_column=entity.id_column,
        id_type=entity.id_type,
        common_features=entity.common_features,
        metadata=entity.metadata,
        created_at=entity.created_at,
        updated_at=entity.updated_at
    )


@router.delete("/{entity_id}", status_code=204)
async def delete_entity(
    entity_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete an entity type."""
    try:
        e_uuid = uuid.UUID(entity_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid entity ID format")
    
    result = await db.execute(
        select(Entity).where(Entity.id == e_uuid)
    )
    entity = result.scalar_one_or_none()
    
    if not entity:
        raise HTTPException(status_code=404, detail="Entity type not found")
    
    await db.delete(entity)
    await db.commit()
