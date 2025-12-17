"""
IQ-167 V5.0 ULTRA - Model Registry Service
Lineage Router - Model lineage and dependency tracking.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_

from database import get_db
from models import Model, ModelVersion, ModelLineage

router = APIRouter(prefix="/lineage", tags=["Model Lineage"])


# ================================================================
# Request/Response Schemas
# ================================================================

class LineageCreate(BaseModel):
    """Lineage relationship creation."""
    source_type: str = Field(..., description="feature, dataset, model, version")
    source_id: str
    target_type: str = Field(..., description="model, version")
    target_id: UUID
    relationship_type: str = Field(default="derived_from")
    metadata: Dict[str, Any] = Field(default_factory=dict)


class LineageResponse(BaseModel):
    """Lineage response."""
    id: UUID
    source_type: str
    source_id: str
    source_name: Optional[str]
    target_type: str
    target_id: UUID
    target_name: Optional[str]
    relationship_type: str
    metadata: Dict[str, Any]
    created_at: datetime

    class Config:
        from_attributes = True


class LineageGraphNode(BaseModel):
    """Node in lineage graph."""
    id: str
    type: str
    name: str
    metadata: Dict[str, Any]


class LineageGraphEdge(BaseModel):
    """Edge in lineage graph."""
    source: str
    target: str
    relationship: str


class LineageGraphResponse(BaseModel):
    """Lineage graph response."""
    nodes: List[LineageGraphNode]
    edges: List[LineageGraphEdge]


# ================================================================
# Endpoints
# ================================================================

@router.post("", response_model=LineageResponse, status_code=201)
async def create_lineage(
    data: LineageCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a lineage relationship."""
    # Validate target exists
    if data.target_type == "model":
        result = await db.execute(
            select(Model).where(Model.id == data.target_id)
        )
        target = result.scalar_one_or_none()
        target_name = target.name if target else None
    else:
        result = await db.execute(
            select(ModelVersion).where(ModelVersion.id == data.target_id)
        )
        target = result.scalar_one_or_none()
        target_name = target.version if target else None
    
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    
    lineage = ModelLineage(
        id=uuid4(),
        source_type=data.source_type,
        source_id=data.source_id,
        source_name=None,  # Could be looked up based on source_type
        target_type=data.target_type,
        target_id=data.target_id,
        target_name=target_name,
        relationship_type=data.relationship_type,
        metadata=data.metadata,
        created_at=datetime.utcnow()
    )
    
    db.add(lineage)
    await db.commit()
    await db.refresh(lineage)
    
    return LineageResponse(
        id=lineage.id,
        source_type=lineage.source_type,
        source_id=lineage.source_id,
        source_name=lineage.source_name,
        target_type=lineage.target_type,
        target_id=lineage.target_id,
        target_name=lineage.target_name,
        relationship_type=lineage.relationship_type,
        metadata=lineage.metadata or {},
        created_at=lineage.created_at
    )


@router.get("", response_model=List[LineageResponse])
async def list_lineage(
    source_type: Optional[str] = Query(None),
    source_id: Optional[str] = Query(None),
    target_type: Optional[str] = Query(None),
    target_id: Optional[UUID] = Query(None),
    relationship_type: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List lineage relationships."""
    query = select(ModelLineage)
    
    if source_type:
        query = query.where(ModelLineage.source_type == source_type)
    if source_id:
        query = query.where(ModelLineage.source_id == source_id)
    if target_type:
        query = query.where(ModelLineage.target_type == target_type)
    if target_id:
        query = query.where(ModelLineage.target_id == target_id)
    if relationship_type:
        query = query.where(ModelLineage.relationship_type == relationship_type)
    
    query = query.order_by(ModelLineage.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    lineages = result.scalars().all()
    
    return [
        LineageResponse(
            id=l.id,
            source_type=l.source_type,
            source_id=l.source_id,
            source_name=l.source_name,
            target_type=l.target_type,
            target_id=l.target_id,
            target_name=l.target_name,
            relationship_type=l.relationship_type,
            metadata=l.metadata or {},
            created_at=l.created_at
        )
        for l in lineages
    ]


@router.get("/{lineage_id}", response_model=LineageResponse)
async def get_lineage(
    lineage_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get lineage by ID."""
    result = await db.execute(
        select(ModelLineage).where(ModelLineage.id == lineage_id)
    )
    lineage = result.scalar_one_or_none()
    
    if not lineage:
        raise HTTPException(status_code=404, detail="Lineage not found")
    
    return LineageResponse(
        id=lineage.id,
        source_type=lineage.source_type,
        source_id=lineage.source_id,
        source_name=lineage.source_name,
        target_type=lineage.target_type,
        target_id=lineage.target_id,
        target_name=lineage.target_name,
        relationship_type=lineage.relationship_type,
        metadata=lineage.metadata or {},
        created_at=lineage.created_at
    )


@router.delete("/{lineage_id}")
async def delete_lineage(
    lineage_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Delete a lineage relationship."""
    result = await db.execute(
        select(ModelLineage).where(ModelLineage.id == lineage_id)
    )
    lineage = result.scalar_one_or_none()
    
    if not lineage:
        raise HTTPException(status_code=404, detail="Lineage not found")
    
    await db.delete(lineage)
    await db.commit()
    
    return {"message": f"Lineage {lineage_id} deleted"}


# ================================================================
# Model/Version Lineage
# ================================================================

@router.get("/model/{model_id}/upstream", response_model=List[LineageResponse])
async def get_model_upstream(
    model_id: UUID = Path(...),
    depth: int = Query(3, ge=1, le=10),
    db: AsyncSession = Depends(get_db)
):
    """Get upstream dependencies for a model."""
    result = await db.execute(
        select(ModelLineage).where(
            and_(
                ModelLineage.target_type == "model",
                ModelLineage.target_id == model_id
            )
        )
    )
    lineages = result.scalars().all()
    
    return [
        LineageResponse(
            id=l.id,
            source_type=l.source_type,
            source_id=l.source_id,
            source_name=l.source_name,
            target_type=l.target_type,
            target_id=l.target_id,
            target_name=l.target_name,
            relationship_type=l.relationship_type,
            metadata=l.metadata or {},
            created_at=l.created_at
        )
        for l in lineages
    ]


@router.get("/model/{model_id}/downstream", response_model=List[LineageResponse])
async def get_model_downstream(
    model_id: UUID = Path(...),
    depth: int = Query(3, ge=1, le=10),
    db: AsyncSession = Depends(get_db)
):
    """Get downstream dependents for a model."""
    result = await db.execute(
        select(ModelLineage).where(
            and_(
                ModelLineage.source_type == "model",
                ModelLineage.source_id == str(model_id)
            )
        )
    )
    lineages = result.scalars().all()
    
    return [
        LineageResponse(
            id=l.id,
            source_type=l.source_type,
            source_id=l.source_id,
            source_name=l.source_name,
            target_type=l.target_type,
            target_id=l.target_id,
            target_name=l.target_name,
            relationship_type=l.relationship_type,
            metadata=l.metadata or {},
            created_at=l.created_at
        )
        for l in lineages
    ]


@router.get("/version/{version_id}/upstream", response_model=List[LineageResponse])
async def get_version_upstream(
    version_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get upstream dependencies for a model version."""
    result = await db.execute(
        select(ModelLineage).where(
            and_(
                ModelLineage.target_type == "version",
                ModelLineage.target_id == version_id
            )
        )
    )
    lineages = result.scalars().all()
    
    return [
        LineageResponse(
            id=l.id,
            source_type=l.source_type,
            source_id=l.source_id,
            source_name=l.source_name,
            target_type=l.target_type,
            target_id=l.target_id,
            target_name=l.target_name,
            relationship_type=l.relationship_type,
            metadata=l.metadata or {},
            created_at=l.created_at
        )
        for l in lineages
    ]


# ================================================================
# Graph Visualization
# ================================================================

@router.get("/model/{model_id}/graph", response_model=LineageGraphResponse)
async def get_model_lineage_graph(
    model_id: UUID = Path(...),
    depth: int = Query(3, ge=1, le=5),
    db: AsyncSession = Depends(get_db)
):
    """Get lineage graph for visualization."""
    # Get model info
    model_result = await db.execute(
        select(Model).where(Model.id == model_id)
    )
    model = model_result.scalar_one_or_none()
    
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    
    nodes = [
        LineageGraphNode(
            id=str(model_id),
            type="model",
            name=model.name,
            metadata={"framework": model.framework, "model_type": model.model_type}
        )
    ]
    edges = []
    
    # Get all related lineage
    result = await db.execute(
        select(ModelLineage).where(
            or_(
                and_(ModelLineage.target_type == "model", ModelLineage.target_id == model_id),
                and_(ModelLineage.source_type == "model", ModelLineage.source_id == str(model_id))
            )
        )
    )
    lineages = result.scalars().all()
    
    seen_nodes = {str(model_id)}
    
    for l in lineages:
        # Add source node if not seen
        if l.source_id not in seen_nodes:
            nodes.append(LineageGraphNode(
                id=l.source_id,
                type=l.source_type,
                name=l.source_name or l.source_id,
                metadata={}
            ))
            seen_nodes.add(l.source_id)
        
        # Add target node if not seen
        target_id_str = str(l.target_id)
        if target_id_str not in seen_nodes:
            nodes.append(LineageGraphNode(
                id=target_id_str,
                type=l.target_type,
                name=l.target_name or target_id_str,
                metadata={}
            ))
            seen_nodes.add(target_id_str)
        
        # Add edge
        edges.append(LineageGraphEdge(
            source=l.source_id,
            target=target_id_str,
            relationship=l.relationship_type
        ))
    
    return LineageGraphResponse(nodes=nodes, edges=edges)


# ================================================================
# Impact Analysis
# ================================================================

@router.get("/impact/{source_type}/{source_id}")
async def analyze_impact(
    source_type: str = Path(...),
    source_id: str = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Analyze impact of changes to a source entity."""
    # Find all downstream dependencies
    result = await db.execute(
        select(ModelLineage).where(
            and_(
                ModelLineage.source_type == source_type,
                ModelLineage.source_id == source_id
            )
        )
    )
    lineages = result.scalars().all()
    
    affected_models = set()
    affected_versions = set()
    
    for l in lineages:
        if l.target_type == "model":
            affected_models.add(str(l.target_id))
        else:
            affected_versions.add(str(l.target_id))
    
    return {
        "source_type": source_type,
        "source_id": source_id,
        "impact_summary": {
            "affected_models": len(affected_models),
            "affected_versions": len(affected_versions)
        },
        "affected_models": list(affected_models),
        "affected_versions": list(affected_versions)
    }


# ================================================================
# Bulk Operations
# ================================================================

@router.post("/bulk")
async def create_lineage_bulk(
    lineages: List[LineageCreate] = Body(..., max_length=100),
    db: AsyncSession = Depends(get_db)
):
    """Create multiple lineage relationships."""
    created = []
    
    for data in lineages:
        lineage = ModelLineage(
            id=uuid4(),
            source_type=data.source_type,
            source_id=data.source_id,
            target_type=data.target_type,
            target_id=data.target_id,
            relationship_type=data.relationship_type,
            metadata=data.metadata,
            created_at=datetime.utcnow()
        )
        db.add(lineage)
        created.append(str(lineage.id))
    
    await db.commit()
    
    return {"created": len(created), "ids": created}
