"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Experiment Service - Business logic for experiments.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update, or_

from models import Project, Experiment, Run
from config import settings, EXPERIMENT_TYPES
from redis_client import redis_client


class ExperimentService:
    """Service for experiment operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create_experiment(
        self,
        project_id: UUID,
        name: str,
        experiment_type: str = "training",
        description: Optional[str] = None,
        hypothesis: Optional[str] = None,
        objective_metric: Optional[str] = None,
        objective_direction: str = "minimize",
        owner: Optional[str] = None,
        tags: List[str] = None,
        labels: Dict[str, str] = None,
        metadata: Dict[str, Any] = None
    ) -> Experiment:
        """Create a new experiment."""
        # Validate experiment type
        if experiment_type not in EXPERIMENT_TYPES:
            raise ValueError(f"Invalid experiment type: {experiment_type}")
        
        # Check project exists
        project_result = await self.db.execute(
            select(Project).where(Project.id == project_id)
        )
        project = project_result.scalar_one_or_none()
        if not project:
            raise ValueError("Project not found")
        
        # Check experiment limit
        if project.experiment_count >= settings.MAX_EXPERIMENTS_PER_PROJECT:
            raise ValueError(f"Maximum experiments ({settings.MAX_EXPERIMENTS_PER_PROJECT}) reached")
        
        # Check duplicate name
        existing = await self.db.execute(
            select(Experiment).where(
                Experiment.project_id == project_id,
                Experiment.name == name
            )
        )
        if existing.scalar_one_or_none():
            raise ValueError(f"Experiment '{name}' already exists")
        
        experiment = Experiment(
            id=uuid4(),
            project_id=project_id,
            name=name,
            description=description,
            experiment_type=experiment_type,
            hypothesis=hypothesis,
            objective_metric=objective_metric,
            objective_direction=objective_direction,
            owner=owner,
            tags=tags or [],
            labels=labels or {},
            metadata=metadata or {},
            status="active",
            is_archived=False,
            run_count=0,
            completed_runs=0,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        self.db.add(experiment)
        
        # Update project count
        project.experiment_count += 1
        project.updated_at = datetime.utcnow()
        
        await self.db.commit()
        await self.db.refresh(experiment)
        
        return experiment
    
    async def get_experiment(self, experiment_id: UUID) -> Optional[Experiment]:
        """Get experiment by ID."""
        result = await self.db.execute(
            select(Experiment).where(Experiment.id == experiment_id)
        )
        return result.scalar_one_or_none()
    
    async def list_experiments(
        self,
        project_id: Optional[UUID] = None,
        experiment_type: Optional[str] = None,
        status: Optional[str] = None,
        owner: Optional[str] = None,
        is_archived: Optional[bool] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 50
    ) -> List[Experiment]:
        """List experiments with filters."""
        query = select(Experiment)
        
        if project_id:
            query = query.where(Experiment.project_id == project_id)
        if experiment_type:
            query = query.where(Experiment.experiment_type == experiment_type)
        if status:
            query = query.where(Experiment.status == status)
        if owner:
            query = query.where(Experiment.owner == owner)
        if is_archived is not None:
            query = query.where(Experiment.is_archived == is_archived)
        if search:
            query = query.where(
                or_(
                    Experiment.name.ilike(f"%{search}%"),
                    Experiment.description.ilike(f"%{search}%")
                )
            )
        
        query = query.order_by(Experiment.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
    
    async def update_experiment(
        self,
        experiment_id: UUID,
        **kwargs
    ) -> Optional[Experiment]:
        """Update experiment."""
        result = await self.db.execute(
            select(Experiment).where(Experiment.id == experiment_id)
        )
        experiment = result.scalar_one_or_none()
        
        if not experiment:
            return None
        
        for key, value in kwargs.items():
            if hasattr(experiment, key) and value is not None:
                setattr(experiment, key, value)
        
        experiment.updated_at = datetime.utcnow()
        await self.db.commit()
        await self.db.refresh(experiment)
        
        # Invalidate cache
        await redis_client.invalidate_experiment(experiment_id)
        
        return experiment
    
    async def archive_experiment(self, experiment_id: UUID) -> bool:
        """Archive an experiment."""
        experiment = await self.get_experiment(experiment_id)
        if not experiment:
            return False
        
        experiment.is_archived = True
        experiment.status = "archived"
        experiment.updated_at = datetime.utcnow()
        
        await self.db.commit()
        await redis_client.invalidate_experiment(experiment_id)
        
        return True
    
    async def update_best_run(
        self,
        experiment_id: UUID,
        run_id: UUID,
        metric_value: float
    ):
        """Update best run for experiment."""
        experiment = await self.get_experiment(experiment_id)
        if not experiment:
            return
        
        should_update = False
        if experiment.best_metric_value is None:
            should_update = True
        elif experiment.objective_direction == "minimize":
            should_update = metric_value < experiment.best_metric_value
        else:
            should_update = metric_value > experiment.best_metric_value
        
        if should_update:
            experiment.best_run_id = run_id
            experiment.best_metric_value = metric_value
            experiment.updated_at = datetime.utcnow()
            await self.db.commit()
    
    async def get_experiment_stats(self, experiment_id: UUID) -> Dict[str, Any]:
        """Get experiment statistics."""
        experiment = await self.get_experiment(experiment_id)
        if not experiment:
            raise ValueError("Experiment not found")
        
        # Count runs by status
        status_result = await self.db.execute(
            select(Run.status, func.count(Run.id))
            .where(Run.experiment_id == experiment_id)
            .group_by(Run.status)
        )
        by_status = dict(status_result.all())
        
        return {
            "experiment_id": str(experiment_id),
            "total_runs": experiment.run_count,
            "completed_runs": experiment.completed_runs,
            "runs_by_status": by_status,
            "best_run_id": str(experiment.best_run_id) if experiment.best_run_id else None,
            "best_metric_value": experiment.best_metric_value
        }
