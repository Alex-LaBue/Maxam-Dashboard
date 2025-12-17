"""
IQ-167 V5.0 ULTRA - Model Registry Service
Manages model registration, versioning, and lifecycle.
"""

import hashlib
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID, uuid4

from sqlalchemy import select, update, and_, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from models import (
    Model, ModelVersion, ModelStage, ModelFramework, ModelType,
    Deployment, DeploymentStatus
)
from redis_client import redis_manager

logger = logging.getLogger(__name__)


class ModelRegistryService:
    """Service for model registry operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ============================================================
    # Model Management
    # ============================================================
    
    async def register_model(
        self,
        name: str,
        description: str = None,
        model_type: ModelType = None,
        framework: ModelFramework = None,
        tags: List[str] = None,
        metadata: Dict[str, Any] = None,
        owner_id: UUID = None,
        team_id: UUID = None
    ) -> Model:
        """Register a new model."""
        # Check for existing model
        existing = await self.get_model_by_name(name)
        if existing:
            raise ValueError(f"Model '{name}' already exists")
        
        model = Model(
            id=uuid4(),
            name=name,
            description=description,
            model_type=model_type,
            framework=framework,
            tags=tags or [],
            metadata=metadata or {},
            owner_id=owner_id,
            team_id=team_id,
            created_at=datetime.utcnow()
        )
        
        self.db.add(model)
        await self.db.flush()
        
        logger.info(f"Registered model: {model.id} - {name}")
        return model
    
    async def get_model(self, model_id: UUID) -> Optional[Model]:
        """Get model by ID."""
        result = await self.db.execute(
            select(Model).where(Model.id == model_id)
        )
        return result.scalar_one_or_none()
    
    async def get_model_by_name(self, name: str) -> Optional[Model]:
        """Get model by name."""
        # Try cache first
        cached = await redis_manager.get_cached_model(name)
        if cached:
            pass  # Could reconstitute Model object
        
        result = await self.db.execute(
            select(Model).where(Model.name == name)
        )
        return result.scalar_one_or_none()
    
    async def list_models(
        self,
        model_type: ModelType = None,
        framework: ModelFramework = None,
        owner_id: UUID = None,
        tags: List[str] = None,
        search: str = None,
        limit: int = 50,
        offset: int = 0
    ) -> Tuple[List[Model], int]:
        """List models with filters."""
        query = select(Model)
        count_query = select(func.count(Model.id))
        
        if model_type:
            query = query.where(Model.model_type == model_type)
            count_query = count_query.where(Model.model_type == model_type)
        
        if framework:
            query = query.where(Model.framework == framework)
            count_query = count_query.where(Model.framework == framework)
        
        if owner_id:
            query = query.where(Model.owner_id == owner_id)
            count_query = count_query.where(Model.owner_id == owner_id)
        
        if tags:
            query = query.where(Model.tags.overlap(tags))
            count_query = count_query.where(Model.tags.overlap(tags))
        
        if search:
            search_filter = or_(
                Model.name.ilike(f"%{search}%"),
                Model.description.ilike(f"%{search}%")
            )
            query = query.where(search_filter)
            count_query = count_query.where(search_filter)
        
        total_result = await self.db.execute(count_query)
        total = total_result.scalar()
        
        query = query.order_by(Model.created_at.desc())
        query = query.limit(limit).offset(offset)
        
        result = await self.db.execute(query)
        models = result.scalars().all()
        
        return list(models), total
    
    async def update_model(
        self,
        model_id: UUID,
        description: str = None,
        tags: List[str] = None,
        metadata: Dict[str, Any] = None
    ) -> Model:
        """Update model metadata."""
        model = await self.get_model(model_id)
        if not model:
            raise ValueError(f"Model {model_id} not found")
        
        if description is not None:
            model.description = description
        if tags is not None:
            model.tags = tags
        if metadata is not None:
            model.metadata = metadata
        
        model.updated_at = datetime.utcnow()
        await self.db.flush()
        
        await redis_manager.invalidate_model_cache(model.name)
        return model
    
    async def delete_model(self, model_id: UUID):
        """Delete model and all versions."""
        model = await self.get_model(model_id)
        if not model:
            raise ValueError(f"Model {model_id} not found")
        
        # Check for active deployments
        active_deployments = await self.db.execute(
            select(func.count(Deployment.id))
            .join(ModelVersion, Deployment.model_version_id == ModelVersion.id)
            .where(and_(
                ModelVersion.model_id == model_id,
                Deployment.status == DeploymentStatus.RUNNING
            ))
        )
        if active_deployments.scalar() > 0:
            raise ValueError("Cannot delete model with active deployments")
        
        await self.db.delete(model)
        await self.db.flush()
        
        await redis_manager.invalidate_model_cache(model.name)
        logger.info(f"Deleted model: {model_id}")
    
    # ============================================================
    # Version Management
    # ============================================================
    
    async def create_version(
        self,
        model_id: UUID,
        artifact_path: str,
        run_id: UUID = None,
        input_schema: Dict[str, Any] = None,
        output_schema: Dict[str, Any] = None,
        metrics: Dict[str, float] = None,
        requirements: Dict[str, str] = None,
        conda_env: Dict[str, Any] = None,
        description: str = None,
        tags: List[str] = None,
        metadata: Dict[str, Any] = None
    ) -> ModelVersion:
        """Create a new model version."""
        model = await self.get_model(model_id)
        if not model:
            raise ValueError(f"Model {model_id} not found")
        
        # Get next version number
        version_num = await self._get_next_version(model_id)
        
        # Check version limit
        version_count = await self._get_version_count(model_id)
        if version_count >= settings.MAX_MODEL_VERSIONS:
            raise ValueError(f"Maximum versions ({settings.MAX_MODEL_VERSIONS}) reached")
        
        version = ModelVersion(
            id=uuid4(),
            model_id=model_id,
            version=version_num,
            stage=ModelStage.NONE,
            run_id=run_id,
            artifact_path=artifact_path,
            input_schema=input_schema,
            output_schema=output_schema,
            metrics=metrics or {},
            requirements=requirements or {},
            conda_env=conda_env or {},
            description=description,
            tags=tags or [],
            metadata=metadata or {},
            created_at=datetime.utcnow()
        )
        
        self.db.add(version)
        await self.db.flush()
        
        logger.info(f"Created model version: {model.name} v{version_num}")
        return version
    
    async def _get_next_version(self, model_id: UUID) -> int:
        """Get next version number for model."""
        result = await self.db.execute(
            select(func.max(ModelVersion.version))
            .where(ModelVersion.model_id == model_id)
        )
        max_version = result.scalar()
        return (max_version or 0) + 1
    
    async def _get_version_count(self, model_id: UUID) -> int:
        """Get version count for model."""
        result = await self.db.execute(
            select(func.count(ModelVersion.id))
            .where(ModelVersion.model_id == model_id)
        )
        return result.scalar()
    
    async def get_version(self, version_id: UUID) -> Optional[ModelVersion]:
        """Get model version by ID."""
        result = await self.db.execute(
            select(ModelVersion).where(ModelVersion.id == version_id)
        )
        return result.scalar_one_or_none()
    
    async def get_version_by_number(
        self,
        model_name: str,
        version: int
    ) -> Optional[ModelVersion]:
        """Get model version by model name and version number."""
        model = await self.get_model_by_name(model_name)
        if not model:
            return None
        
        result = await self.db.execute(
            select(ModelVersion).where(and_(
                ModelVersion.model_id == model.id,
                ModelVersion.version == version
            ))
        )
        return result.scalar_one_or_none()
    
    async def get_latest_version(
        self,
        model_name: str,
        stage: ModelStage = None
    ) -> Optional[ModelVersion]:
        """Get latest version of a model, optionally by stage."""
        model = await self.get_model_by_name(model_name)
        if not model:
            return None
        
        query = select(ModelVersion).where(ModelVersion.model_id == model.id)
        
        if stage:
            query = query.where(ModelVersion.stage == stage)
        
        query = query.order_by(ModelVersion.version.desc()).limit(1)
        
        result = await self.db.execute(query)
        return result.scalar_one_or_none()
    
    async def list_versions(
        self,
        model_id: UUID,
        stage: ModelStage = None,
        limit: int = 50,
        offset: int = 0
    ) -> Tuple[List[ModelVersion], int]:
        """List model versions."""
        query = select(ModelVersion).where(ModelVersion.model_id == model_id)
        count_query = select(func.count(ModelVersion.id)).where(
            ModelVersion.model_id == model_id
        )
        
        if stage:
            query = query.where(ModelVersion.stage == stage)
            count_query = count_query.where(ModelVersion.stage == stage)
        
        total_result = await self.db.execute(count_query)
        total = total_result.scalar()
        
        query = query.order_by(ModelVersion.version.desc())
        query = query.limit(limit).offset(offset)
        
        result = await self.db.execute(query)
        versions = result.scalars().all()
        
        return list(versions), total
    
    # ============================================================
    # Stage Transitions
    # ============================================================
    
    async def transition_version_stage(
        self,
        version_id: UUID,
        stage: ModelStage,
        archive_existing: bool = True,
        approved_by: UUID = None
    ) -> ModelVersion:
        """Transition model version to new stage."""
        version = await self.get_version(version_id)
        if not version:
            raise ValueError(f"Version {version_id} not found")
        
        # If moving to production/staging, archive existing versions in that stage
        if archive_existing and stage in [ModelStage.PRODUCTION, ModelStage.STAGING]:
            await self.db.execute(
                update(ModelVersion)
                .where(and_(
                    ModelVersion.model_id == version.model_id,
                    ModelVersion.stage == stage,
                    ModelVersion.id != version_id
                ))
                .values(stage=ModelStage.ARCHIVED)
            )
        
        version.stage = stage
        
        if stage == ModelStage.PRODUCTION and approved_by:
            version.approved_by = approved_by
            version.approved_at = datetime.utcnow()
        
        await self.db.flush()
        
        # Get model for cache invalidation
        model = await self.get_model(version.model_id)
        if model:
            await redis_manager.invalidate_model_cache(model.name)
        
        logger.info(f"Transitioned version {version_id} to {stage}")
        return version
    
    async def get_production_version(self, model_name: str) -> Optional[ModelVersion]:
        """Get production version of a model."""
        return await self.get_latest_version(model_name, ModelStage.PRODUCTION)
    
    async def get_staging_version(self, model_name: str) -> Optional[ModelVersion]:
        """Get staging version of a model."""
        return await self.get_latest_version(model_name, ModelStage.STAGING)
    
    # ============================================================
    # Deployment Management
    # ============================================================
    
    async def get_deployment_counts(self) -> Dict[str, int]:
        """Get deployment counts by stage."""
        result = await self.db.execute(
            select(
                ModelVersion.stage,
                func.count(Deployment.id)
            )
            .join(Deployment, Deployment.model_version_id == ModelVersion.id)
            .where(Deployment.status == DeploymentStatus.RUNNING)
            .group_by(ModelVersion.stage)
        )
        
        counts = {"production": 0, "staging": 0, "none": 0}
        for row in result:
            stage, count = row
            counts[stage.value] = count
        
        return counts
    
    # ============================================================
    # Model Comparison
    # ============================================================
    
    async def compare_versions(
        self,
        version_ids: List[UUID],
        metrics: List[str] = None
    ) -> Dict[str, Any]:
        """Compare multiple model versions."""
        comparison = {
            "versions": [],
            "metrics_comparison": {}
        }
        
        for version_id in version_ids:
            version = await self.get_version(version_id)
            if version:
                model = await self.get_model(version.model_id)
                version_data = {
                    "id": str(version.id),
                    "model_name": model.name if model else None,
                    "version": version.version,
                    "stage": version.stage.value,
                    "metrics": version.metrics or {},
                    "created_at": version.created_at.isoformat()
                }
                comparison["versions"].append(version_data)
                
                # Aggregate metrics
                for name, value in (version.metrics or {}).items():
                    if metrics is None or name in metrics:
                        if name not in comparison["metrics_comparison"]:
                            comparison["metrics_comparison"][name] = []
                        comparison["metrics_comparison"][name].append({
                            "version_id": str(version.id),
                            "version": version.version,
                            "value": value
                        })
        
        return comparison
    
    async def should_promote(
        self,
        version_id: UUID,
        baseline_stage: ModelStage = ModelStage.PRODUCTION
    ) -> Tuple[bool, Dict[str, Any]]:
        """Check if version should be promoted based on metrics."""
        version = await self.get_version(version_id)
        if not version:
            return False, {"error": "Version not found"}
        
        model = await self.get_model(version.model_id)
        if not model:
            return False, {"error": "Model not found"}
        
        # Get baseline version
        baseline = await self.get_latest_version(model.name, baseline_stage)
        if not baseline:
            return True, {"reason": "No baseline to compare"}
        
        if not version.metrics or not baseline.metrics:
            return False, {"error": "Missing metrics for comparison"}
        
        # Compare primary metric
        primary_metric = model.metadata.get("primary_metric", "val_loss")
        minimize = model.metadata.get("objective", "minimize") == "minimize"
        
        if primary_metric not in version.metrics or primary_metric not in baseline.metrics:
            return False, {"error": f"Missing primary metric: {primary_metric}"}
        
        new_value = version.metrics[primary_metric]
        baseline_value = baseline.metrics[primary_metric]
        
        if minimize:
            improvement = (baseline_value - new_value) / baseline_value
        else:
            improvement = (new_value - baseline_value) / baseline_value
        
        should_promote = improvement >= settings.AUTO_PROMOTE_THRESHOLD
        
        return should_promote, {
            "primary_metric": primary_metric,
            "new_value": new_value,
            "baseline_value": baseline_value,
            "improvement": improvement,
            "threshold": settings.AUTO_PROMOTE_THRESHOLD
        }
    
    # ============================================================
    # Cleanup
    # ============================================================
    
    async def cleanup_old_versions(
        self,
        model_id: UUID,
        keep_count: int = 10
    ) -> int:
        """Clean up old archived versions."""
        # Get versions to keep
        result = await self.db.execute(
            select(ModelVersion.id)
            .where(and_(
                ModelVersion.model_id == model_id,
                or_(
                    ModelVersion.stage != ModelStage.ARCHIVED,
                    ModelVersion.stage == ModelStage.ARCHIVED
                )
            ))
            .order_by(ModelVersion.version.desc())
            .limit(keep_count)
        )
        keep_ids = [row[0] for row in result]
        
        # Delete old archived versions not in keep list
        if keep_ids:
            old_versions = await self.db.execute(
                select(ModelVersion)
                .where(and_(
                    ModelVersion.model_id == model_id,
                    ModelVersion.stage == ModelStage.ARCHIVED,
                    ~ModelVersion.id.in_(keep_ids)
                ))
            )
            versions_to_delete = old_versions.scalars().all()
            
            for version in versions_to_delete:
                await self.db.delete(version)
            
            await self.db.flush()
            return len(versions_to_delete)
        
        return 0


# Global instance helper
model_registry_service: ModelRegistryService = None


def get_model_registry_service(db: AsyncSession) -> ModelRegistryService:
    """Get model registry service instance."""
    return ModelRegistryService(db)
