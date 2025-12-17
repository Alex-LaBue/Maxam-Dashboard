"""
IQ-167 V5.0 ULTRA - Model Registry Service
Model Service - Core model management business logic.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func, update, delete

from models import Model, ModelVersion
from config import settings


class ModelService:
    """Service for model management operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create_model(
        self,
        name: str,
        framework: str,
        model_type: str,
        description: Optional[str] = None,
        agent_type: Optional[str] = None,
        owner: Optional[str] = None,
        team: Optional[str] = None,
        tags: List[str] = None,
        labels: Dict[str, str] = None,
        metadata: Dict[str, Any] = None
    ) -> Model:
        """Create a new model."""
        # Validate framework
        if framework not in settings.SUPPORTED_FRAMEWORKS:
            raise ValueError(f"Unsupported framework: {framework}")
        
        # Validate agent type
        if agent_type and agent_type not in settings.AGENT_MODEL_TYPES:
            raise ValueError(f"Invalid agent type: {agent_type}")
        
        # Check for duplicate name
        existing = await self.db.execute(
            select(Model).where(Model.name == name)
        )
        if existing.scalar_one_or_none():
            raise ValueError(f"Model '{name}' already exists")
        
        model = Model(
            id=uuid4(),
            name=name,
            description=description,
            framework=framework,
            model_type=model_type,
            agent_type=agent_type,
            owner=owner,
            team=team,
            tags=tags or [],
            labels=labels or {},
            metadata=metadata or {},
            version_count=0,
            is_active=True,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        self.db.add(model)
        await self.db.commit()
        await self.db.refresh(model)
        
        return model
    
    async def get_model(self, model_id: UUID) -> Optional[Model]:
        """Get model by ID."""
        result = await self.db.execute(
            select(Model).where(Model.id == model_id)
        )
        return result.scalar_one_or_none()
    
    async def get_model_by_name(self, name: str) -> Optional[Model]:
        """Get model by name."""
        result = await self.db.execute(
            select(Model).where(Model.name == name)
        )
        return result.scalar_one_or_none()
    
    async def list_models(
        self,
        framework: Optional[str] = None,
        model_type: Optional[str] = None,
        agent_type: Optional[str] = None,
        owner: Optional[str] = None,
        team: Optional[str] = None,
        is_active: Optional[bool] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 50
    ) -> List[Model]:
        """List models with filters."""
        query = select(Model)
        
        if framework:
            query = query.where(Model.framework == framework)
        if model_type:
            query = query.where(Model.model_type == model_type)
        if agent_type:
            query = query.where(Model.agent_type == agent_type)
        if owner:
            query = query.where(Model.owner == owner)
        if team:
            query = query.where(Model.team == team)
        if is_active is not None:
            query = query.where(Model.is_active == is_active)
        if search:
            query = query.where(
                or_(
                    Model.name.ilike(f"%{search}%"),
                    Model.description.ilike(f"%{search}%")
                )
            )
        
        query = query.order_by(Model.name)
        query = query.offset((page - 1) * page_size).limit(page_size)
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
    
    async def update_model(
        self,
        model_id: UUID,
        **kwargs
    ) -> Optional[Model]:
        """Update model metadata."""
        model = await self.get_model(model_id)
        if not model:
            return None
        
        for key, value in kwargs.items():
            if hasattr(model, key) and value is not None:
                setattr(model, key, value)
        
        model.updated_at = datetime.utcnow()
        
        await self.db.commit()
        await self.db.refresh(model)
        
        return model
    
    async def delete_model(self, model_id: UUID, force: bool = False) -> bool:
        """Delete a model."""
        model = await self.get_model(model_id)
        if not model:
            return False
        
        if model.version_count > 0 and not force:
            raise ValueError(f"Model has {model.version_count} versions")
        
        if force:
            await self.db.execute(
                delete(ModelVersion).where(ModelVersion.model_id == model_id)
            )
        
        await self.db.delete(model)
        await self.db.commit()
        
        return True
    
    async def archive_model(self, model_id: UUID) -> bool:
        """Archive a model."""
        model = await self.get_model(model_id)
        if not model:
            return False
        
        model.is_active = False
        model.updated_at = datetime.utcnow()
        
        await self.db.commit()
        return True
    
    async def restore_model(self, model_id: UUID) -> bool:
        """Restore an archived model."""
        model = await self.get_model(model_id)
        if not model:
            return False
        
        model.is_active = True
        model.updated_at = datetime.utcnow()
        
        await self.db.commit()
        return True
    
    async def get_models_by_agent(
        self,
        agent_type: str,
        include_archived: bool = False
    ) -> List[Model]:
        """Get all models for an agent type."""
        if agent_type not in settings.AGENT_MODEL_TYPES:
            raise ValueError(f"Invalid agent type: {agent_type}")
        
        query = select(Model).where(Model.agent_type == agent_type)
        
        if not include_archived:
            query = query.where(Model.is_active == True)
        
        query = query.order_by(Model.name)
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
    
    async def get_production_models_by_agent(self, agent_type: str) -> List[Model]:
        """Get production models for an agent type."""
        if agent_type not in settings.AGENT_MODEL_TYPES:
            raise ValueError(f"Invalid agent type: {agent_type}")
        
        query = select(Model).where(
            and_(
                Model.agent_type == agent_type,
                Model.is_active == True,
                Model.production_version.isnot(None)
            )
        )
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
    
    async def count_models(
        self,
        framework: Optional[str] = None,
        agent_type: Optional[str] = None,
        is_active: Optional[bool] = None
    ) -> int:
        """Count models with filters."""
        query = select(func.count(Model.id))
        
        if framework:
            query = query.where(Model.framework == framework)
        if agent_type:
            query = query.where(Model.agent_type == agent_type)
        if is_active is not None:
            query = query.where(Model.is_active == is_active)
        
        result = await self.db.execute(query)
        return result.scalar() or 0
    
    async def get_model_stats(self) -> Dict[str, Any]:
        """Get overall model statistics."""
        total = await self.count_models()
        active = await self.count_models(is_active=True)
        
        # Count by framework
        framework_result = await self.db.execute(
            select(Model.framework, func.count(Model.id))
            .group_by(Model.framework)
        )
        by_framework = dict(framework_result.all())
        
        # Count by agent type
        agent_result = await self.db.execute(
            select(Model.agent_type, func.count(Model.id))
            .where(Model.agent_type.isnot(None))
            .group_by(Model.agent_type)
        )
        by_agent = dict(agent_result.all())
        
        return {
            "total_models": total,
            "active_models": active,
            "archived_models": total - active,
            "by_framework": by_framework,
            "by_agent_type": by_agent
        }
