"""
IQ-167 V5.0 ULTRA - Feature Store Service
Lineage Router - Feature lineage and dependency tracking.
"""

from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, or_

from database import get_db
from models import FeatureLineage, Feature, FeatureSet, Transformation, DataSource

router = APIRouter()


# ============================================================
# Schemas
# ============================================================

class LineageEdgeCreate(BaseModel):
    """Schema for creating a lineage edge."""
    source_type: str = Field(..., description="feature, data_source, transformation, feature_set")
    source_id: str
    source_name: str
    target_type: str
    target_id: str
    target_name: str
    relationship_type: str = Field(..., description="derived_from, transforms, depends_on, input_to")
    transformation_id: Optional[UUID] = None
    description: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = {}


class LineageEdgeResponse(BaseModel):
    """Lineage edge response."""
    id: UUID
    source_type: str
    source_id: str
    source_name: str
    target_type: str
    target_id: str
    target_name: str
    relationship_type: str
    transformation_id: Optional[UUID]
    description: Optional[str]
    metadata: Optional[Dict[str, Any]]
    created_at: datetime

    class Config:
        from_attributes = True


class LineageGraphResponse(BaseModel):
    """Lineage graph response."""
    nodes: List[Dict[str, Any]]
    edges: List[Dict[str, Any]]
    root_node: Optional[Dict[str, Any]]


# ============================================================
# Lineage Edge Management
# ============================================================

@router.post("/edges", response_model=LineageEdgeResponse, status_code=201)
async def create_lineage_edge(
    data: LineageEdgeCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a lineage edge."""
    # Validate relationship type
    valid_relationships = ["derived_from", "transforms", "depends_on", "input_to", "produces", "consumes"]
    if data.relationship_type not in valid_relationships:
        raise HTTPException(status_code=400, detail=f"Invalid relationship_type. Must be one of: {valid_relationships}")
    
    edge = FeatureLineage(
        id=uuid4(),
        source_type=data.source_type,
        source_id=data.source_id,
        source_name=data.source_name,
        target_type=data.target_type,
        target_id=data.target_id,
        target_name=data.target_name,
        relationship_type=data.relationship_type,
        transformation_id=data.transformation_id,
        description=data.description,
        metadata=data.metadata or {},
        created_at=datetime.utcnow()
    )
    
    db.add(edge)
    await db.commit()
    await db.refresh(edge)
    
    return LineageEdgeResponse.model_validate(edge)


@router.get("/edges", response_model=List[LineageEdgeResponse])
async def list_lineage_edges(
    source_type: Optional[str] = None,
    target_type: Optional[str] = None,
    relationship_type: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db)
):
    """List lineage edges with filtering."""
    query = select(FeatureLineage)
    
    if source_type:
        query = query.where(FeatureLineage.source_type == source_type)
    if target_type:
        query = query.where(FeatureLineage.target_type == target_type)
    if relationship_type:
        query = query.where(FeatureLineage.relationship_type == relationship_type)
    
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    edges = result.scalars().all()
    
    return [LineageEdgeResponse.model_validate(e) for e in edges]


@router.delete("/edges/{edge_id}", status_code=204)
async def delete_lineage_edge(
    edge_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Delete a lineage edge."""
    result = await db.execute(select(FeatureLineage).where(FeatureLineage.id == edge_id))
    edge = result.scalar_one_or_none()
    
    if not edge:
        raise HTTPException(status_code=404, detail="Lineage edge not found")
    
    await db.execute(delete(FeatureLineage).where(FeatureLineage.id == edge_id))
    await db.commit()


# ============================================================
# Lineage Graph Queries
# ============================================================

@router.get("/graph/feature/{feature_id}")
async def get_feature_lineage_graph(
    feature_id: UUID,
    depth: int = Query(3, ge=1, le=10),
    direction: str = Query("both", description="upstream, downstream, or both"),
    db: AsyncSession = Depends(get_db)
):
    """Get lineage graph for a feature."""
    # Get feature
    feature_result = await db.execute(select(Feature).where(Feature.id == feature_id))
    feature = feature_result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    nodes = []
    edges = []
    visited = set()
    
    # Add root node
    root_node = {
        "id": str(feature.id),
        "type": "feature",
        "name": feature.name,
        "dtype": feature.dtype,
        "is_root": True
    }
    nodes.append(root_node)
    visited.add(str(feature.id))
    
    # Get upstream lineage (what this feature depends on)
    if direction in ["upstream", "both"]:
        await _traverse_upstream(str(feature.id), "feature", depth, nodes, edges, visited, db)
    
    # Get downstream lineage (what depends on this feature)
    if direction in ["downstream", "both"]:
        await _traverse_downstream(str(feature.id), "feature", depth, nodes, edges, visited, db)
    
    return LineageGraphResponse(
        nodes=nodes,
        edges=edges,
        root_node=root_node
    )


@router.get("/graph/feature-set/{feature_set_id}")
async def get_feature_set_lineage_graph(
    feature_set_id: UUID,
    depth: int = Query(2, ge=1, le=5),
    db: AsyncSession = Depends(get_db)
):
    """Get lineage graph for a feature set."""
    # Get feature set
    fs_result = await db.execute(select(FeatureSet).where(FeatureSet.id == feature_set_id))
    feature_set = fs_result.scalar_one_or_none()
    
    if not feature_set:
        raise HTTPException(status_code=404, detail="Feature set not found")
    
    nodes = []
    edges = []
    
    # Add feature set node
    root_node = {
        "id": str(feature_set.id),
        "type": "feature_set",
        "name": feature_set.name,
        "is_root": True
    }
    nodes.append(root_node)
    
    # Add feature nodes
    for f in feature_set.features:
        nodes.append({
            "id": str(f.id),
            "type": "feature",
            "name": f.name,
            "dtype": f.dtype
        })
        edges.append({
            "source_id": str(f.id),
            "target_id": str(feature_set.id),
            "relationship": "member_of"
        })
    
    return LineageGraphResponse(
        nodes=nodes,
        edges=edges,
        root_node=root_node
    )


@router.get("/graph/data-source/{source_id}")
async def get_data_source_lineage(
    source_id: UUID,
    depth: int = Query(3, ge=1, le=10),
    db: AsyncSession = Depends(get_db)
):
    """Get lineage for a data source - what features derive from it."""
    source_result = await db.execute(select(DataSource).where(DataSource.id == source_id))
    source = source_result.scalar_one_or_none()
    
    if not source:
        raise HTTPException(status_code=404, detail="Data source not found")
    
    nodes = [{
        "id": str(source.id),
        "type": "data_source",
        "name": source.name,
        "source_type": source.source_type,
        "is_root": True
    }]
    edges = []
    visited = {str(source.id)}
    
    await _traverse_downstream(str(source.id), "data_source", depth, nodes, edges, visited, db)
    
    return LineageGraphResponse(
        nodes=nodes,
        edges=edges,
        root_node=nodes[0]
    )


# ============================================================
# Impact Analysis
# ============================================================

@router.get("/impact/feature/{feature_id}")
async def analyze_feature_impact(
    feature_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Analyze what would be impacted if a feature changes."""
    feature_result = await db.execute(select(Feature).where(Feature.id == feature_id))
    feature = feature_result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    # Find downstream dependencies
    downstream_result = await db.execute(
        select(FeatureLineage).where(
            FeatureLineage.source_id == str(feature_id)
        )
    )
    downstream = downstream_result.scalars().all()
    
    impacted_features = []
    impacted_feature_sets = []
    impacted_transformations = []
    
    for edge in downstream:
        if edge.target_type == "feature":
            impacted_features.append({
                "id": edge.target_id,
                "name": edge.target_name,
                "relationship": edge.relationship_type
            })
        elif edge.target_type == "feature_set":
            impacted_feature_sets.append({
                "id": edge.target_id,
                "name": edge.target_name
            })
        elif edge.target_type == "transformation":
            impacted_transformations.append({
                "id": edge.target_id,
                "name": edge.target_name
            })
    
    return {
        "feature_id": str(feature_id),
        "feature_name": feature.name,
        "impact_summary": {
            "total_impacted": len(downstream),
            "features": len(impacted_features),
            "feature_sets": len(impacted_feature_sets),
            "transformations": len(impacted_transformations)
        },
        "impacted_features": impacted_features,
        "impacted_feature_sets": impacted_feature_sets,
        "impacted_transformations": impacted_transformations
    }


@router.get("/impact/data-source/{source_id}")
async def analyze_data_source_impact(
    source_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Analyze what would be impacted if a data source changes."""
    source_result = await db.execute(select(DataSource).where(DataSource.id == source_id))
    source = source_result.scalar_one_or_none()
    
    if not source:
        raise HTTPException(status_code=404, detail="Data source not found")
    
    # Find all downstream features
    downstream_result = await db.execute(
        select(FeatureLineage).where(
            FeatureLineage.source_id == str(source_id)
        )
    )
    downstream = downstream_result.scalars().all()
    
    return {
        "data_source_id": str(source_id),
        "data_source_name": source.name,
        "total_impacted": len(downstream),
        "impacted_items": [
            {
                "type": edge.target_type,
                "id": edge.target_id,
                "name": edge.target_name
            }
            for edge in downstream
        ]
    }


# ============================================================
# Dependency Analysis
# ============================================================

@router.get("/dependencies/feature/{feature_id}")
async def get_feature_dependencies(
    feature_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get all dependencies of a feature."""
    feature_result = await db.execute(select(Feature).where(Feature.id == feature_id))
    feature = feature_result.scalar_one_or_none()
    
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found")
    
    # Find upstream dependencies
    upstream_result = await db.execute(
        select(FeatureLineage).where(
            FeatureLineage.target_id == str(feature_id)
        )
    )
    upstream = upstream_result.scalars().all()
    
    data_sources = []
    source_features = []
    transformations = []
    
    for edge in upstream:
        item = {
            "id": edge.source_id,
            "name": edge.source_name,
            "relationship": edge.relationship_type
        }
        
        if edge.source_type == "data_source":
            data_sources.append(item)
        elif edge.source_type == "feature":
            source_features.append(item)
        elif edge.source_type == "transformation":
            transformations.append(item)
    
    return {
        "feature_id": str(feature_id),
        "feature_name": feature.name,
        "dependencies": {
            "data_sources": data_sources,
            "features": source_features,
            "transformations": transformations
        },
        "total_dependencies": len(upstream)
    }


@router.get("/dependencies/circular")
async def detect_circular_dependencies(
    db: AsyncSession = Depends(get_db)
):
    """Detect any circular dependencies in the lineage graph."""
    # Get all edges
    result = await db.execute(select(FeatureLineage))
    edges = result.scalars().all()
    
    # Build adjacency list
    graph = {}
    for edge in edges:
        if edge.source_id not in graph:
            graph[edge.source_id] = []
        graph[edge.source_id].append(edge.target_id)
    
    # Detect cycles using DFS
    cycles = []
    visited = set()
    rec_stack = set()
    
    def dfs(node, path):
        visited.add(node)
        rec_stack.add(node)
        path.append(node)
        
        for neighbor in graph.get(node, []):
            if neighbor not in visited:
                result = dfs(neighbor, path.copy())
                if result:
                    return result
            elif neighbor in rec_stack:
                # Found cycle
                cycle_start = path.index(neighbor)
                return path[cycle_start:] + [neighbor]
        
        rec_stack.remove(node)
        return None
    
    for node in graph:
        if node not in visited:
            cycle = dfs(node, [])
            if cycle:
                cycles.append(cycle)
    
    return {
        "has_cycles": len(cycles) > 0,
        "cycle_count": len(cycles),
        "cycles": cycles[:10]  # Limit to first 10 cycles
    }


# ============================================================
# Lineage Statistics
# ============================================================

@router.get("/stats")
async def get_lineage_statistics(
    db: AsyncSession = Depends(get_db)
):
    """Get lineage statistics."""
    result = await db.execute(select(FeatureLineage))
    edges = result.scalars().all()
    
    # Count by type
    source_types = {}
    target_types = {}
    relationship_types = {}
    
    for edge in edges:
        source_types[edge.source_type] = source_types.get(edge.source_type, 0) + 1
        target_types[edge.target_type] = target_types.get(edge.target_type, 0) + 1
        relationship_types[edge.relationship_type] = relationship_types.get(edge.relationship_type, 0) + 1
    
    return {
        "total_edges": len(edges),
        "source_type_counts": source_types,
        "target_type_counts": target_types,
        "relationship_type_counts": relationship_types
    }


# ============================================================
# Auto-Discovery
# ============================================================

@router.post("/discover")
async def discover_lineage(
    db: AsyncSession = Depends(get_db)
):
    """Auto-discover lineage from transformation definitions."""
    # Get all transformations
    trans_result = await db.execute(select(Transformation).where(Transformation.is_active == True))
    transformations = trans_result.scalars().all()
    
    discovered = []
    
    for trans in transformations:
        # For each transformation, create lineage edges
        for input_feature in trans.input_features:
            # Find feature by name
            f_result = await db.execute(select(Feature).where(Feature.name == input_feature))
            feature = f_result.scalar_one_or_none()
            
            if feature:
                # Create edge: feature -> transformation
                edge = FeatureLineage(
                    id=uuid4(),
                    source_type="feature",
                    source_id=str(feature.id),
                    source_name=feature.name,
                    target_type="transformation",
                    target_id=str(trans.id),
                    target_name=trans.name,
                    relationship_type="input_to",
                    transformation_id=trans.id,
                    created_at=datetime.utcnow()
                )
                db.add(edge)
                discovered.append({
                    "source": feature.name,
                    "target": trans.name,
                    "type": "input_to"
                })
        
        for output_feature in trans.output_features:
            f_result = await db.execute(select(Feature).where(Feature.name == output_feature))
            feature = f_result.scalar_one_or_none()
            
            if feature:
                # Create edge: transformation -> feature
                edge = FeatureLineage(
                    id=uuid4(),
                    source_type="transformation",
                    source_id=str(trans.id),
                    source_name=trans.name,
                    target_type="feature",
                    target_id=str(feature.id),
                    target_name=feature.name,
                    relationship_type="produces",
                    transformation_id=trans.id,
                    created_at=datetime.utcnow()
                )
                db.add(edge)
                discovered.append({
                    "source": trans.name,
                    "target": feature.name,
                    "type": "produces"
                })
    
    await db.commit()
    
    return {
        "message": "Lineage discovery completed",
        "edges_created": len(discovered),
        "discovered": discovered
    }


# ============================================================
# Helper Functions
# ============================================================

async def _traverse_upstream(
    node_id: str,
    node_type: str,
    depth: int,
    nodes: List,
    edges: List,
    visited: set,
    db: AsyncSession
):
    """Traverse lineage graph upstream."""
    if depth <= 0:
        return
    
    # Find edges where this node is the target
    result = await db.execute(
        select(FeatureLineage).where(FeatureLineage.target_id == node_id)
    )
    upstream_edges = result.scalars().all()
    
    for edge in upstream_edges:
        source_key = f"{edge.source_type}:{edge.source_id}"
        
        edges.append({
            "source_id": edge.source_id,
            "source_type": edge.source_type,
            "target_id": edge.target_id,
            "target_type": edge.target_type,
            "relationship": edge.relationship_type
        })
        
        if source_key not in visited:
            visited.add(source_key)
            nodes.append({
                "id": edge.source_id,
                "type": edge.source_type,
                "name": edge.source_name
            })
            
            # Recurse
            await _traverse_upstream(edge.source_id, edge.source_type, depth - 1, nodes, edges, visited, db)


async def _traverse_downstream(
    node_id: str,
    node_type: str,
    depth: int,
    nodes: List,
    edges: List,
    visited: set,
    db: AsyncSession
):
    """Traverse lineage graph downstream."""
    if depth <= 0:
        return
    
    # Find edges where this node is the source
    result = await db.execute(
        select(FeatureLineage).where(FeatureLineage.source_id == node_id)
    )
    downstream_edges = result.scalars().all()
    
    for edge in downstream_edges:
        target_key = f"{edge.target_type}:{edge.target_id}"
        
        edges.append({
            "source_id": edge.source_id,
            "source_type": edge.source_type,
            "target_id": edge.target_id,
            "target_type": edge.target_type,
            "relationship": edge.relationship_type
        })
        
        if target_key not in visited:
            visited.add(target_key)
            nodes.append({
                "id": edge.target_id,
                "type": edge.target_type,
                "name": edge.target_name
            })
            
            # Recurse
            await _traverse_downstream(edge.target_id, edge.target_type, depth - 1, nodes, edges, visited, db)
