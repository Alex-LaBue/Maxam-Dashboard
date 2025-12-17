"""
IQ-167 V5.0 ULTRA - Model Registry Service
Version Service - Model version management business logic.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, update

from models import Model, ModelVersion
from config import settings


class VersionService:
    """Service for model version operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create_version(
        self,
        model_id: UUID,
        description: Optional[str] = None,
        run_id: Optional[str] = None,
        experiment_id: Optional[str] = None,
        source_uri: Optional[str] = None,
        input_schema: Optional[Dict[str, Any]] = None,
        output_schema: Optional[Dict[str, Any]] = None,
        parameters: Dict[str, Any] = None,
        metrics: Dict[str, float] = None,
        tags: List[str] = None,
        metadata: Dict[str, Any] = None
    ) -> ModelVersion:
        """Create a new model version."""
        # Get model
        model_result = await self.db.execute(
            select(Model).where(Model.id == model_id)
        )
        model = model_result.scalar_one_or_none()
        
        if not model:
            raise ValueError("Model not found")
        
        # Check version limit
        if model.version_count >= settings.MAX_VERSIONS_PER_MODEL:
            raise ValueError(f"Maximum versions ({settings.MAX_VERSIONS_PER_MODEL}) reached")
        
        # Generate version number
        version_number = model.version_count + 1
        version_string = f"v{version_number}"
        
        version = ModelVersion(
            id=uuid4(),
            model_id=model_id,
            version=version_string,
            version_number=version_number,
            description=description,
            stage="development",
            run_id=run_id,
            experiment_id=experiment_id,
            source_uri=source_uri,
            input_schema=input_schema,
            output_schema=output_schema,
            parameters=parameters or {},
            metrics=metrics or {},
            tags=tags or [],
            metadata=metadata or {},
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        self.db.add(version)
        
        # Update model
        model.version_count = version_number
        model.latest_version = version_string
        model.updated_at = datetime.utcnow()
        
        await self.db.commit()
        await self.db.refresh(version)
        
        return version
    
    async def get_version(self, version_id: UUID) -> Optional[ModelVersion]:
        """Get version by ID."""
        result = await self.db.execute(
            select(ModelVersion).where(ModelVersion.id == version_id)
        )
        return result.scalar_one_or_none()
    
    async def get_latest_version(self, model_id: UUID) -> Optional[ModelVersion]:
        """Get latest version of a model."""
        result = await self.db.execute(
            select(ModelVersion)
            .where(ModelVersion.model_id == model_id)
            .order_by(ModelVersion.version_number.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()
    
    async def get_production_version(self, model_id: UUID) -> Optional[ModelVersion]:
        """Get production version of a model."""
        result = await self.db.execute(
            select(ModelVersion)
            .where(and_(
                ModelVersion.model_id == model_id,
                ModelVersion.stage == "production"
            ))
        )
        return result.scalar_one_or_none()
    
    async def list_versions(
        self,
        model_id: Optional[UUID] = None,
        stage: Optional[str] = None,
        run_id: Optional[str] = None,
        page: int = 1,
        page_size: int = 50
    ) -> List[ModelVersion]:
        """List versions with filters."""
        query = select(ModelVersion)
        
        if model_id:
            query = query.where(ModelVersion.model_id == model_id)
        if stage:
            query = query.where(ModelVersion.stage == stage)
        if run_id:
            query = query.where(ModelVersion.run_id == run_id)
        
        query = query.order_by(ModelVersion.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
    
    async def update_version(
        self,
        version_id: UUID,
        **kwargs
    ) -> Optional[ModelVersion]:
        """Update version metadata."""
        version = await self.get_version(version_id)
        if not version:
            return None
        
        for key, value in kwargs.items():
            if hasattr(version, key) and value is not None:
                setattr(version, key, value)
        
        version.updated_at = datetime.utcnow()
        
        await self.db.commit()
        await self.db.refresh(version)
        
        return version
    
    async def transition_stage(
        self,
        version_id: UUID,
        target_stage: str,
        archive_existing: bool = True
    ) -> Optional[ModelVersion]:
        """Transition version to a new stage."""
        if target_stage not in settings.MODEL_STAGES:
            raise ValueError(f"Invalid stage: {target_stage}")
        
        version = await self.get_version(version_id)
        if not version:
            return None
        
        # Archive existing version in target stage
        if archive_existing and target_stage in ["staging", "production"]:
            await self.db.execute(
                update(ModelVersion)
                .where(and_(
                    ModelVersion.model_id == version.model_id,
                    ModelVersion.stage == target_stage,
                    ModelVersion.id != version_id
                ))
                .values(stage="archived", updated_at=datetime.utcnow())
            )
        
        old_stage = version.stage
        version.stage = target_stage
        version.updated_at = datetime.utcnow()
        
        # Update model's production version
        if target_stage == "production":
            await self.db.execute(
                update(Model)
                .where(Model.id == version.model_id)
                .values(production_version=version.version, updated_at=datetime.utcnow())
            )
        elif old_stage == "production":
            await self.db.execute(
                update(Model)
                .where(Model.id == version.model_id)
                .values(production_version=None, updated_at=datetime.utcnow())
            )
        
        await self.db.commit()
        await self.db.refresh(version)
        
        return version
    
    async def add_metrics(
        self,
        version_id: UUID,
        metrics: Dict[str, float]
    ) -> bool:
        """Add metrics to a version."""
        version = await self.get_version(version_id)
        if not version:
            return False
        
        current_metrics = version.metrics or {}
        current_metrics.update(metrics)
        version.metrics = current_metrics
        version.updated_at = datetime.utcnow()
        
        await self.db.commit()
        return True
    
    async def compare_versions(
        self,
        version_ids: List[UUID]
    ) -> Dict[str, Any]:
        """Compare multiple versions."""
        result = await self.db.execute(
            select(ModelVersion).where(ModelVersion.id.in_(version_ids))
        )
        versions = result.scalars().all()
        
        all_metric_keys = set()
        all_param_keys = set()
        
        for v in versions:
            all_metric_keys.update((v.metrics or {}).keys())
            all_param_keys.update((v.parameters or {}).keys())
        
        comparison = {
            "versions": [
                {
                    "id": str(v.id),
                    "version": v.version,
                    "stage": v.stage,
                    "created_at": v.created_at.isoformat()
                }
                for v in versions
            ],
            "metrics_comparison": {},
            "parameters_comparison": {}
        }
        
        for key in all_metric_keys:
            comparison["metrics_comparison"][key] = {
                str(v.id): (v.metrics or {}).get(key)
                for v in versions
            }
        
        for key in all_param_keys:
            comparison["parameters_comparison"][key] = {
                str(v.id): (v.parameters or {}).get(key)
                for v in versions
            }
        
        return comparison
