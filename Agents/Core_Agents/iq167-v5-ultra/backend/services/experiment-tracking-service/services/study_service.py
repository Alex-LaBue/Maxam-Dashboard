"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Study Service - Business logic for hyperparameter studies.
"""

import random
from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from models import Experiment, HyperparameterStudy, Trial
from config import settings, SEARCH_ALGORITHMS
from redis_client import redis_client


class StudyService:
    """Service for hyperparameter study operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create_study(
        self,
        experiment_id: UUID,
        name: str,
        objective_metric: str,
        search_space: Dict[str, Any],
        direction: str = "minimize",
        search_algorithm: str = "bayesian",
        max_trials: int = 100,
        max_concurrent_trials: int = 5,
        timeout_hours: Optional[float] = None,
        pruning_enabled: bool = True,
        description: Optional[str] = None
    ) -> HyperparameterStudy:
        """Create a hyperparameter study."""
        # Validate search algorithm
        if search_algorithm not in SEARCH_ALGORITHMS:
            raise ValueError(f"Invalid search algorithm: {search_algorithm}")
        
        # Check experiment exists
        exp_result = await self.db.execute(
            select(Experiment).where(Experiment.id == experiment_id)
        )
        if not exp_result.scalar_one_or_none():
            raise ValueError("Experiment not found")
        
        study = HyperparameterStudy(
            id=uuid4(),
            experiment_id=experiment_id,
            name=name,
            description=description,
            objective_metric=objective_metric,
            direction=direction,
            search_algorithm=search_algorithm,
            search_space=search_space,
            max_trials=min(max_trials, settings.MAX_TRIALS_PER_STUDY),
            max_concurrent_trials=min(max_concurrent_trials, settings.MAX_CONCURRENT_TRIALS),
            timeout_hours=timeout_hours,
            pruning_enabled=pruning_enabled,
            status="created",
            trial_count=0,
            completed_trials=0,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        self.db.add(study)
        await self.db.commit()
        await self.db.refresh(study)
        
        return study
    
    async def get_study(self, study_id: UUID) -> Optional[HyperparameterStudy]:
        """Get study by ID."""
        result = await self.db.execute(
            select(HyperparameterStudy).where(HyperparameterStudy.id == study_id)
        )
        return result.scalar_one_or_none()
    
    async def start_study(self, study_id: UUID) -> HyperparameterStudy:
        """Start a study."""
        study = await self.get_study(study_id)
        if not study:
            raise ValueError("Study not found")
        
        if study.status not in ["created", "paused"]:
            raise ValueError(f"Cannot start study in status: {study.status}")
        
        study.status = "running"
        study.started_at = datetime.utcnow()
        study.updated_at = datetime.utcnow()
        
        await self.db.commit()
        await redis_client.set_study_status(study_id, "running")
        
        return study
    
    async def complete_study(self, study_id: UUID) -> HyperparameterStudy:
        """Mark study as completed."""
        study = await self.get_study(study_id)
        if not study:
            raise ValueError("Study not found")
        
        study.status = "completed"
        study.completed_at = datetime.utcnow()
        study.updated_at = datetime.utcnow()
        
        await self.db.commit()
        await redis_client.set_study_status(
            study_id, "completed", study.best_value, study.best_params
        )
        
        return study
    
    async def suggest_params(self, study_id: UUID) -> Dict[str, Any]:
        """Suggest parameters for next trial."""
        study = await self.get_study(study_id)
        if not study:
            raise ValueError("Study not found")
        
        if study.status != "running":
            raise ValueError("Study is not running")
        
        if study.trial_count >= study.max_trials:
            raise ValueError("Maximum trials reached")
        
        # Sample parameters based on search space
        params = {}
        for param_name, config in study.search_space.items():
            params[param_name] = self._sample_parameter(config)
        
        return params
    
    def _sample_parameter(self, config: Dict[str, Any]) -> Any:
        """Sample a parameter value from config."""
        param_type = config.get("type", "float")
        
        if param_type == "categorical":
            choices = config.get("choices", [])
            return random.choice(choices) if choices else None
        
        elif param_type == "bool":
            return random.choice([True, False])
        
        elif param_type in ["float", "int"]:
            low = config.get("low", 0)
            high = config.get("high", 1)
            log_scale = config.get("log_scale", False)
            
            if log_scale:
                import math
                log_low = math.log(max(low, 1e-10))
                log_high = math.log(max(high, 1e-10))
                value = math.exp(random.uniform(log_low, log_high))
            else:
                value = random.uniform(low, high)
            
            if param_type == "int":
                value = int(round(value))
            
            return value
        
        return None
    
    async def create_trial(
        self,
        study_id: UUID,
        params: Dict[str, Any],
        run_id: Optional[UUID] = None
    ) -> Trial:
        """Create a new trial."""
        study = await self.get_study(study_id)
        if not study:
            raise ValueError("Study not found")
        
        trial_number = study.trial_count + 1
        
        trial = Trial(
            id=uuid4(),
            study_id=study_id,
            run_id=run_id,
            trial_number=trial_number,
            params=params,
            status="waiting",
            created_at=datetime.utcnow()
        )
        
        self.db.add(trial)
        
        study.trial_count = trial_number
        study.updated_at = datetime.utcnow()
        
        await self.db.commit()
        await self.db.refresh(trial)
        
        return trial
    
    async def complete_trial(
        self,
        trial_id: UUID,
        objective_value: float,
        user_attrs: Dict[str, Any] = None
    ) -> Trial:
        """Complete a trial with objective value."""
        result = await self.db.execute(
            select(Trial).where(Trial.id == trial_id)
        )
        trial = result.scalar_one_or_none()
        
        if not trial:
            raise ValueError("Trial not found")
        
        trial.status = "completed"
        trial.objective_value = objective_value
        trial.completed_at = datetime.utcnow()
        trial.duration_seconds = (
            (trial.completed_at - trial.started_at).total_seconds()
            if trial.started_at else None
        )
        
        if user_attrs:
            trial.user_attrs = user_attrs
        
        await self.db.commit()
        
        # Update study best
        await self._update_study_best(trial.study_id, trial)
        
        return trial
    
    async def _update_study_best(self, study_id: UUID, trial: Trial):
        """Update study best trial if this is better."""
        study = await self.get_study(study_id)
        if not study or trial.objective_value is None:
            return
        
        should_update = False
        if study.best_value is None:
            should_update = True
        elif study.direction == "minimize":
            should_update = trial.objective_value < study.best_value
        else:
            should_update = trial.objective_value > study.best_value
        
        if should_update:
            study.best_trial_id = trial.id
            study.best_value = trial.objective_value
            study.best_params = trial.params
            study.completed_trials += 1
            study.updated_at = datetime.utcnow()
            
            await self.db.commit()
            
            await redis_client.set_study_status(
                study_id, study.status, study.best_value, study.best_params
            )
    
    async def prune_trial(self, trial_id: UUID, step: int) -> Trial:
        """Prune a trial."""
        result = await self.db.execute(
            select(Trial).where(Trial.id == trial_id)
        )
        trial = result.scalar_one_or_none()
        
        if not trial:
            raise ValueError("Trial not found")
        
        trial.status = "pruned"
        trial.is_pruned = True
        trial.pruned_step = step
        trial.completed_at = datetime.utcnow()
        
        await self.db.commit()
        
        return trial
    
    async def get_study_trials(
        self,
        study_id: UUID,
        status: Optional[str] = None
    ) -> List[Trial]:
        """Get all trials for a study."""
        query = select(Trial).where(Trial.study_id == study_id)
        
        if status:
            query = query.where(Trial.status == status)
        
        query = query.order_by(Trial.trial_number)
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
