"""
IQ-167 V5.0 ULTRA - Feature Store Service
Lineage Service - Feature lineage and dependency tracking.
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional, Any, Set, Tuple
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, and_, or_

from models import FeatureLineage, Feature, FeatureSet, Transformation, DataSource

logger = logging.getLogger(__name__)


class LineageService:
    """Service for tracking feature lineage and dependencies."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ================================================================
    # Lineage Record Management
    # ================================================================
    
    async def create_lineage(
        self,
        source_type: str,
        source_id: str,
        source_name: str,
        target_type: str,
        target_id: str,
        target_name: str,
        relationship_type: str,
        transformation_id: Optional[UUID] = None,
        description: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> FeatureLineage:
        """Create a new lineage record."""
        lineage = FeatureLineage(
            id=uuid4(),
            source_type=source_type,
            source_id=source_id,
            source_name=source_name,
            target_type=target_type,
            target_id=target_id,
            target_name=target_name,
            relationship_type=relationship_type,
            transformation_id=transformation_id,
            description=description,
            metadata=metadata or {},
            created_at=datetime.utcnow()
        )
        
        self.db.add(lineage)
        await self.db.commit()
        await self.db.refresh(lineage)
        
        return lineage
    
    async def get_lineage(self, lineage_id: UUID) -> Optional[FeatureLineage]:
        """Get lineage record by ID."""
        result = await self.db.execute(
            select(FeatureLineage).where(FeatureLineage.id == lineage_id)
        )
        return result.scalar_one_or_none()
    
    async def delete_lineage(self, lineage_id: UUID) -> bool:
        """Delete a lineage record."""
        result = await self.db.execute(
            delete(FeatureLineage).where(FeatureLineage.id == lineage_id)
        )
        await self.db.commit()
        return result.rowcount > 0
    
    # ================================================================
    # Upstream/Downstream Queries
    # ================================================================
    
    async def get_upstream(
        self,
        target_type: str,
        target_id: str,
        depth: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Get all upstream dependencies for a target.
        Returns the complete upstream lineage graph.
        """
        visited: Set[Tuple[str, str]] = set()
        result = []
        
        await self._traverse_upstream(
            target_type, target_id, depth, visited, result, 0
        )
        
        return result
    
    async def _traverse_upstream(
        self,
        target_type: str,
        target_id: str,
        max_depth: int,
        visited: Set[Tuple[str, str]],
        result: List[Dict[str, Any]],
        current_depth: int
    ):
        """Recursively traverse upstream dependencies."""
        if current_depth >= max_depth:
            return
        
        key = (target_type, target_id)
        if key in visited:
            return
        visited.add(key)
        
        # Find all sources for this target
        query = select(FeatureLineage).where(
            and_(
                FeatureLineage.target_type == target_type,
                FeatureLineage.target_id == target_id
            )
        )
        
        db_result = await self.db.execute(query)
        lineages = db_result.scalars().all()
        
        for lineage in lineages:
            result.append({
                "lineage_id": str(lineage.id),
                "source_type": lineage.source_type,
                "source_id": lineage.source_id,
                "source_name": lineage.source_name,
                "target_type": lineage.target_type,
                "target_id": lineage.target_id,
                "target_name": lineage.target_name,
                "relationship_type": lineage.relationship_type,
                "depth": current_depth + 1
            })
            
            # Recursively get upstream of source
            await self._traverse_upstream(
                lineage.source_type,
                lineage.source_id,
                max_depth,
                visited,
                result,
                current_depth + 1
            )
    
    async def get_downstream(
        self,
        source_type: str,
        source_id: str,
        depth: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Get all downstream dependents for a source.
        Returns the complete downstream lineage graph.
        """
        visited: Set[Tuple[str, str]] = set()
        result = []
        
        await self._traverse_downstream(
            source_type, source_id, depth, visited, result, 0
        )
        
        return result
    
    async def _traverse_downstream(
        self,
        source_type: str,
        source_id: str,
        max_depth: int,
        visited: Set[Tuple[str, str]],
        result: List[Dict[str, Any]],
        current_depth: int
    ):
        """Recursively traverse downstream dependencies."""
        if current_depth >= max_depth:
            return
        
        key = (source_type, source_id)
        if key in visited:
            return
        visited.add(key)
        
        # Find all targets for this source
        query = select(FeatureLineage).where(
            and_(
                FeatureLineage.source_type == source_type,
                FeatureLineage.source_id == source_id
            )
        )
        
        db_result = await self.db.execute(query)
        lineages = db_result.scalars().all()
        
        for lineage in lineages:
            result.append({
                "lineage_id": str(lineage.id),
                "source_type": lineage.source_type,
                "source_id": lineage.source_id,
                "source_name": lineage.source_name,
                "target_type": lineage.target_type,
                "target_id": lineage.target_id,
                "target_name": lineage.target_name,
                "relationship_type": lineage.relationship_type,
                "depth": current_depth + 1
            })
            
            # Recursively get downstream of target
            await self._traverse_downstream(
                lineage.target_type,
                lineage.target_id,
                max_depth,
                visited,
                result,
                current_depth + 1
            )
    
    # ================================================================
    # Feature-Specific Lineage
    # ================================================================
    
    async def get_feature_lineage(
        self,
        feature_id: UUID,
        direction: str = "both"
    ) -> Dict[str, Any]:
        """Get complete lineage for a feature."""
        feature_id_str = str(feature_id)
        
        result = {
            "feature_id": feature_id_str,
            "upstream": [],
            "downstream": []
        }
        
        if direction in ["both", "upstream"]:
            result["upstream"] = await self.get_upstream("feature", feature_id_str)
        
        if direction in ["both", "downstream"]:
            result["downstream"] = await self.get_downstream("feature", feature_id_str)
        
        return result
    
    async def get_feature_set_lineage(
        self,
        feature_set_id: UUID
    ) -> Dict[str, Any]:
        """Get lineage for all features in a feature set."""
        # Get feature set
        result = await self.db.execute(
            select(FeatureSet).where(FeatureSet.id == feature_set_id)
        )
        feature_set = result.scalar_one_or_none()
        
        if not feature_set:
            raise ValueError(f"Feature set {feature_set_id} not found")
        
        lineage = {
            "feature_set_id": str(feature_set_id),
            "feature_set_name": feature_set.name,
            "features": []
        }
        
        for feature in feature_set.features:
            feature_lineage = await self.get_feature_lineage(feature.id)
            lineage["features"].append({
                "feature_id": str(feature.id),
                "feature_name": feature.name,
                "lineage": feature_lineage
            })
        
        return lineage
    
    # ================================================================
    # Auto-Discovery
    # ================================================================
    
    async def discover_lineage_from_transformation(
        self,
        transformation_id: UUID
    ) -> List[FeatureLineage]:
        """Auto-discover lineage from a transformation's input/output features."""
        result = await self.db.execute(
            select(Transformation).where(Transformation.id == transformation_id)
        )
        transformation = result.scalar_one_or_none()
        
        if not transformation:
            raise ValueError(f"Transformation {transformation_id} not found")
        
        created_lineages = []
        
        # Create lineage from input features to output features
        for input_feature in transformation.input_features:
            # Try to find the input feature in database
            input_result = await self.db.execute(
                select(Feature).where(Feature.name == input_feature)
            )
            input_feat = input_result.scalar_one_or_none()
            
            for output_feature in transformation.output_features:
                # Try to find the output feature in database
                output_result = await self.db.execute(
                    select(Feature).where(Feature.name == output_feature)
                )
                output_feat = output_result.scalar_one_or_none()
                
                lineage = await self.create_lineage(
                    source_type="feature" if input_feat else "column",
                    source_id=str(input_feat.id) if input_feat else input_feature,
                    source_name=input_feature,
                    target_type="feature" if output_feat else "column",
                    target_id=str(output_feat.id) if output_feat else output_feature,
                    target_name=output_feature,
                    relationship_type="transforms",
                    transformation_id=transformation_id,
                    description=f"Generated by transformation: {transformation.name}"
                )
                created_lineages.append(lineage)
        
        return created_lineages
    
    async def link_to_data_source(
        self,
        feature_id: UUID,
        data_source_id: UUID,
        source_column: Optional[str] = None
    ) -> FeatureLineage:
        """Link a feature to its source data."""
        # Verify feature exists
        feat_result = await self.db.execute(
            select(Feature).where(Feature.id == feature_id)
        )
        feature = feat_result.scalar_one_or_none()
        if not feature:
            raise ValueError(f"Feature {feature_id} not found")
        
        # Verify data source exists
        ds_result = await self.db.execute(
            select(DataSource).where(DataSource.id == data_source_id)
        )
        data_source = ds_result.scalar_one_or_none()
        if not data_source:
            raise ValueError(f"Data source {data_source_id} not found")
        
        return await self.create_lineage(
            source_type="data_source",
            source_id=str(data_source_id),
            source_name=f"{data_source.name}" + (f".{source_column}" if source_column else ""),
            target_type="feature",
            target_id=str(feature_id),
            target_name=feature.name,
            relationship_type="derived_from",
            metadata={"source_column": source_column} if source_column else None
        )
    
    # ================================================================
    # Impact Analysis
    # ================================================================
    
    async def analyze_impact(
        self,
        source_type: str,
        source_id: str
    ) -> Dict[str, Any]:
        """
        Analyze the impact of changes to a source.
        Returns all affected downstream entities.
        """
        downstream = await self.get_downstream(source_type, source_id, depth=10)
        
        # Group by type
        affected = {
            "features": [],
            "feature_sets": [],
            "feature_views": [],
            "models": [],
            "total_affected": len(downstream)
        }
        
        for item in downstream:
            target_type = item["target_type"]
            if target_type == "feature":
                affected["features"].append(item["target_name"])
            elif target_type == "feature_set":
                affected["feature_sets"].append(item["target_name"])
            elif target_type == "feature_view":
                affected["feature_views"].append(item["target_name"])
            elif target_type == "model":
                affected["models"].append(item["target_name"])
        
        # Deduplicate
        for key in affected:
            if isinstance(affected[key], list):
                affected[key] = list(set(affected[key]))
        
        return affected
    
    # ================================================================
    # Lineage Visualization
    # ================================================================
    
    async def get_lineage_graph(
        self,
        entity_type: str,
        entity_id: str,
        direction: str = "both",
        depth: int = 3
    ) -> Dict[str, Any]:
        """Get lineage as a graph structure for visualization."""
        nodes = []
        edges = []
        node_ids = set()
        
        # Add center node
        center_key = f"{entity_type}:{entity_id}"
        nodes.append({
            "id": center_key,
            "type": entity_type,
            "entity_id": entity_id,
            "is_center": True
        })
        node_ids.add(center_key)
        
        # Get upstream
        if direction in ["both", "upstream"]:
            upstream = await self.get_upstream(entity_type, entity_id, depth)
            for item in upstream:
                source_key = f"{item['source_type']}:{item['source_id']}"
                target_key = f"{item['target_type']}:{item['target_id']}"
                
                if source_key not in node_ids:
                    nodes.append({
                        "id": source_key,
                        "type": item["source_type"],
                        "entity_id": item["source_id"],
                        "name": item["source_name"],
                        "is_center": False
                    })
                    node_ids.add(source_key)
                
                edges.append({
                    "source": source_key,
                    "target": target_key,
                    "relationship": item["relationship_type"]
                })
        
        # Get downstream
        if direction in ["both", "downstream"]:
            downstream = await self.get_downstream(entity_type, entity_id, depth)
            for item in downstream:
                source_key = f"{item['source_type']}:{item['source_id']}"
                target_key = f"{item['target_type']}:{item['target_id']}"
                
                if target_key not in node_ids:
                    nodes.append({
                        "id": target_key,
                        "type": item["target_type"],
                        "entity_id": item["target_id"],
                        "name": item["target_name"],
                        "is_center": False
                    })
                    node_ids.add(target_key)
                
                edges.append({
                    "source": source_key,
                    "target": target_key,
                    "relationship": item["relationship_type"]
                })
        
        return {
            "nodes": nodes,
            "edges": edges,
            "center": {
                "type": entity_type,
                "id": entity_id
            }
        }
