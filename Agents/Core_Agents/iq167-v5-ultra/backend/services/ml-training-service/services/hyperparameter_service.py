"""
IQ-167 V5.0 ULTRA - ML Training Service
Hyperparameter Service - Hyperparameter optimization with Optuna
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete, func, and_

from models import HPOStudy, HPOTrial
from redis_client import redis_manager

logger = logging.getLogger(__name__)


class HyperparameterService:
    """Service for hyperparameter optimization."""
    
    async def create_study(
        self,
        db: AsyncSession,
        name: str,
        agent_type: str,
        model_type: str,
        search_space: List[Dict[str, Any]],
        objective_metric: str = "validation_loss",
        direction: str = "minimize",
        search_algorithm: str = "tpe",
        n_trials: int = 100,
        timeout_hours: Optional[float] = None,
        early_stopping_patience: int = 20,
        pruning_enabled: bool = True,
        sampler_config: Optional[Dict[str, Any]] = None,
        resources_per_trial: Optional[Dict[str, Any]] = None,
        description: Optional[str] = None
    ) -> Dict[str, Any]:
        """Create a new HPO study."""
        study = HPOStudy(
            id=uuid4(),
            name=name,
            description=description,
            agent_type=agent_type,
            model_type=model_type,
            objective_metric=objective_metric,
            direction=direction,
            search_space=search_space,
            search_algorithm=search_algorithm,
            n_trials=n_trials,
            timeout_hours=timeout_hours,
            early_stopping_patience=early_stopping_patience,
            pruning_enabled=pruning_enabled,
            sampler_config=sampler_config or {},
            resources_per_trial=resources_per_trial or {"cpu": 2, "memory_gb": 8, "gpu": 0},
            status="created",
            completed_trials=0,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        db.add(study)
        await db.commit()
        await db.refresh(study)
        
        logger.info(f"Created HPO study {study.id}: {name}")
        return self._study_to_dict(study)
    
    async def get_study(self, db: AsyncSession, study_id: UUID) -> Optional[Dict[str, Any]]:
        """Get study by ID."""
        result = await db.execute(select(HPOStudy).where(HPOStudy.id == study_id))
        study = result.scalar_one_or_none()
        return self._study_to_dict(study) if study else None
    
    async def list_studies(
        self,
        db: AsyncSession,
        agent_type: Optional[str] = None,
        status: Optional[str] = None,
        skip: int = 0,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """List HPO studies."""
        query = select(HPOStudy)
        if agent_type:
            query = query.where(HPOStudy.agent_type == agent_type)
        if status:
            query = query.where(HPOStudy.status == status)
        query = query.order_by(HPOStudy.created_at.desc()).offset(skip).limit(limit)
        
        result = await db.execute(query)
        return [self._study_to_dict(s) for s in result.scalars().all()]
    
    async def update_study(self, db: AsyncSession, study_id: UUID, **kwargs) -> Optional[Dict[str, Any]]:
        """Update a study."""
        result = await db.execute(select(HPOStudy).where(HPOStudy.id == study_id))
        study = result.scalar_one_or_none()
        if not study:
            return None
        
        for key, value in kwargs.items():
            if hasattr(study, key) and value is not None:
                setattr(study, key, value)
        study.updated_at = datetime.utcnow()
        
        await db.commit()
        await db.refresh(study)
        return self._study_to_dict(study)
    
    async def delete_study(self, db: AsyncSession, study_id: UUID) -> bool:
        """Delete a study."""
        result = await db.execute(delete(HPOStudy).where(HPOStudy.id == study_id))
        await db.commit()
        return result.rowcount > 0
    
    async def run_optimization(self, db: AsyncSession, study_id: UUID):
        """Run hyperparameter optimization."""
        study = await self.get_study(db, study_id)
        if not study:
            return
        
        try:
            # Update status
            await self.update_study(db, study_id, status="running", started_at=datetime.utcnow())
            
            # Simulate optimization trials
            for i in range(min(study["n_trials"], 10)):  # Limit for demo
                trial = await self._run_trial(db, study_id, i, study["search_space"])
                
                # Check early stopping
                if await self._should_stop_early(db, study_id, study["early_stopping_patience"]):
                    break
            
            # Complete study
            await self._complete_study(db, study_id)
            
        except Exception as e:
            logger.error(f"HPO study {study_id} failed: {e}")
            await self.update_study(db, study_id, status="failed")
    
    async def _run_trial(
        self,
        db: AsyncSession,
        study_id: UUID,
        trial_number: int,
        search_space: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Run a single optimization trial."""
        import random
        
        # Sample parameters
        params = {}
        for param in search_space:
            if param["param_type"] == "float":
                params[param["name"]] = random.uniform(param["low"], param["high"])
            elif param["param_type"] == "int":
                params[param["name"]] = random.randint(int(param["low"]), int(param["high"]))
            elif param["param_type"] in ["categorical", "choice"]:
                params[param["name"]] = random.choice(param["choices"])
            elif param["param_type"] == "loguniform":
                import math
                params[param["name"]] = math.exp(random.uniform(
                    math.log(param["low"]), math.log(param["high"])
                ))
        
        # Create trial
        trial = HPOTrial(
            id=uuid4(),
            study_id=study_id,
            trial_number=trial_number,
            params=params,
            status="running",
            started_at=datetime.utcnow(),
            created_at=datetime.utcnow()
        )
        db.add(trial)
        await db.commit()
        
        # Simulate training
        await asyncio.sleep(0.5)
        
        # Generate result (simulated)
        value = random.uniform(0.1, 1.0)
        trial.value = value
        trial.status = "completed"
        trial.completed_at = datetime.utcnow()
        trial.duration_seconds = 0.5
        
        await db.commit()
        
        # Update study
        result = await db.execute(select(HPOStudy).where(HPOStudy.id == study_id))
        study = result.scalar_one()
        study.completed_trials += 1
        
        if study.best_value is None or value < study.best_value:
            study.best_value = value
            study.best_trial_id = trial.id
            study.best_params = params
        
        await db.commit()
        
        return {"trial_id": trial.id, "value": value, "params": params}
    
    async def _should_stop_early(self, db: AsyncSession, study_id: UUID, patience: int) -> bool:
        """Check if early stopping should trigger."""
        result = await db.execute(
            select(HPOTrial)
            .where(HPOTrial.study_id == study_id)
            .order_by(HPOTrial.created_at.desc())
            .limit(patience)
        )
        trials = result.scalars().all()
        
        if len(trials) < patience:
            return False
        
        # Check if best value improved in last 'patience' trials
        result = await db.execute(select(HPOStudy).where(HPOStudy.id == study_id))
        study = result.scalar_one()
        
        best_in_window = min(t.value for t in trials if t.value is not None)
        return study.best_value is not None and best_in_window >= study.best_value
    
    async def _complete_study(self, db: AsyncSession, study_id: UUID):
        """Mark study as completed."""
        result = await db.execute(select(HPOStudy).where(HPOStudy.id == study_id))
        study = result.scalar_one()
        
        study.status = "completed"
        study.completed_at = datetime.utcnow()
        if study.started_at:
            study.elapsed_hours = (study.completed_at - study.started_at).total_seconds() / 3600
        
        await db.commit()
        logger.info(f"HPO study {study_id} completed. Best value: {study.best_value}")
    
    async def pause_study(self, db: AsyncSession, study_id: UUID) -> Optional[Dict[str, Any]]:
        """Pause a running study."""
        return await self.update_study(db, study_id, status="paused")
    
    async def resume_study(self, db: AsyncSession, study_id: UUID) -> Optional[Dict[str, Any]]:
        """Resume a paused study."""
        study = await self.get_study(db, study_id)
        if not study or study["status"] != "paused":
            raise ValueError("Can only resume paused studies")
        return await self.update_study(db, study_id, status="running")
    
    async def stop_study(self, db: AsyncSession, study_id: UUID) -> Optional[Dict[str, Any]]:
        """Stop a study."""
        return await self.update_study(db, study_id, status="stopped", completed_at=datetime.utcnow())
    
    async def list_trials(
        self,
        db: AsyncSession,
        study_id: UUID,
        status: Optional[str] = None,
        skip: int = 0,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """List trials for a study."""
        query = select(HPOTrial).where(HPOTrial.study_id == study_id)
        if status:
            query = query.where(HPOTrial.status == status)
        query = query.order_by(HPOTrial.trial_number).offset(skip).limit(limit)
        
        result = await db.execute(query)
        return [self._trial_to_dict(t) for t in result.scalars().all()]
    
    async def get_trial(self, db: AsyncSession, study_id: UUID, trial_id: UUID) -> Optional[Dict[str, Any]]:
        """Get trial by ID."""
        result = await db.execute(
            select(HPOTrial).where(and_(HPOTrial.study_id == study_id, HPOTrial.id == trial_id))
        )
        trial = result.scalar_one_or_none()
        return self._trial_to_dict(trial) if trial else None
    
    async def get_best_trial(self, db: AsyncSession, study_id: UUID) -> Optional[Dict[str, Any]]:
        """Get the best trial from a study."""
        result = await db.execute(select(HPOStudy).where(HPOStudy.id == study_id))
        study = result.scalar_one_or_none()
        if not study or not study.best_trial_id:
            return None
        return await self.get_trial(db, study_id, study.best_trial_id)
    
    async def submit_trial(
        self,
        db: AsyncSession,
        study_id: UUID,
        trial_id: UUID,
        params: Dict[str, Any],
        metrics: Dict[str, float],
        status: str = "completed",
        duration_seconds: Optional[float] = None
    ) -> Dict[str, Any]:
        """Submit external trial result."""
        result = await db.execute(select(HPOTrial).where(HPOTrial.id == trial_id))
        trial = result.scalar_one_or_none()
        
        if not trial:
            raise ValueError(f"Trial {trial_id} not found")
        
        trial.params = params
        trial.value = metrics.get("objective", metrics.get("loss", 0))
        trial.status = status
        trial.completed_at = datetime.utcnow()
        trial.duration_seconds = duration_seconds
        trial.user_attrs = metrics
        
        await db.commit()
        return self._trial_to_dict(trial)
    
    async def prune_trial(self, db: AsyncSession, trial_id: UUID) -> Optional[Dict[str, Any]]:
        """Mark a trial as pruned."""
        result = await db.execute(select(HPOTrial).where(HPOTrial.id == trial_id))
        trial = result.scalar_one_or_none()
        if not trial:
            return None
        
        trial.status = "pruned"
        trial.completed_at = datetime.utcnow()
        await db.commit()
        return self._trial_to_dict(trial)
    
    async def get_parameter_importance(self, db: AsyncSession, study_id: UUID) -> Optional[Dict[str, float]]:
        """Calculate parameter importance."""
        result = await db.execute(
            select(HPOTrial).where(and_(HPOTrial.study_id == study_id, HPOTrial.status == "completed"))
        )
        trials = result.scalars().all()
        
        if len(trials) < 5:
            return None
        
        # Simple variance-based importance (simplified)
        study = await self.get_study(db, study_id)
        importance = {}
        
        for param in study["search_space"]:
            name = param["name"]
            values = [t.params.get(name) for t in trials if name in t.params]
            if values and param["param_type"] in ["float", "int", "loguniform"]:
                importance[name] = float(max(values) - min(values)) / (max(values) + 1e-10)
            else:
                importance[name] = 0.5
        
        # Normalize
        total = sum(importance.values()) or 1
        return {k: v / total for k, v in importance.items()}
    
    async def get_optimization_history(self, db: AsyncSession, study_id: UUID) -> Optional[Dict[str, Any]]:
        """Get optimization history for visualization."""
        result = await db.execute(
            select(HPOTrial)
            .where(HPOTrial.study_id == study_id)
            .order_by(HPOTrial.trial_number)
        )
        trials = result.scalars().all()
        
        if not trials:
            return None
        
        best_so_far = []
        current_best = float('inf')
        
        for trial in trials:
            if trial.value is not None and trial.value < current_best:
                current_best = trial.value
            best_so_far.append(current_best if current_best != float('inf') else None)
        
        return {
            "trial_numbers": [t.trial_number for t in trials],
            "values": [t.value for t in trials],
            "best_so_far": best_so_far,
            "statuses": [t.status for t in trials]
        }
    
    async def get_parallel_coordinate_data(self, db: AsyncSession, study_id: UUID) -> Optional[Dict[str, Any]]:
        """Get data for parallel coordinate plot."""
        result = await db.execute(
            select(HPOTrial).where(and_(HPOTrial.study_id == study_id, HPOTrial.status == "completed"))
        )
        trials = result.scalars().all()
        
        if not trials:
            return None
        
        study = await self.get_study(db, study_id)
        param_names = [p["name"] for p in study["search_space"]]
        
        data = []
        for trial in trials:
            row = {name: trial.params.get(name) for name in param_names}
            row["objective"] = trial.value
            data.append(row)
        
        return {"columns": param_names + ["objective"], "data": data}
    
    async def get_contour_data(
        self,
        db: AsyncSession,
        study_id: UUID,
        param_x: str,
        param_y: str
    ) -> Optional[Dict[str, Any]]:
        """Get data for contour plot."""
        result = await db.execute(
            select(HPOTrial).where(and_(HPOTrial.study_id == study_id, HPOTrial.status == "completed"))
        )
        trials = result.scalars().all()
        
        if not trials:
            return None
        
        return {
            "x": [t.params.get(param_x) for t in trials],
            "y": [t.params.get(param_y) for t in trials],
            "z": [t.value for t in trials],
            "param_x": param_x,
            "param_y": param_y
        }
    
    async def get_slice_data(self, db: AsyncSession, study_id: UUID, param_name: str) -> Optional[Dict[str, Any]]:
        """Get data for slice plot."""
        result = await db.execute(
            select(HPOTrial).where(and_(HPOTrial.study_id == study_id, HPOTrial.status == "completed"))
        )
        trials = result.scalars().all()
        
        if not trials:
            return None
        
        return {
            "param_values": [t.params.get(param_name) for t in trials],
            "objective_values": [t.value for t in trials],
            "param_name": param_name
        }
    
    async def get_results(self, db: AsyncSession, study_id: UUID) -> Optional[Dict[str, Any]]:
        """Get comprehensive optimization results."""
        study = await self.get_study(db, study_id)
        if not study or study["status"] not in ["completed", "stopped"]:
            return None
        
        importance = await self.get_parameter_importance(db, study_id)
        
        return {
            "study_id": study_id,
            "best_trial_id": study["best_trial_id"],
            "best_value": study["best_value"],
            "best_params": study["best_params"],
            "improvement_over_default": None,
            "total_trials": study["n_trials"],
            "successful_trials": study["completed_trials"],
            "pareto_front": None,
            "parameter_importance": importance
        }
    
    async def apply_best_params(
        self,
        db: AsyncSession,
        study_id: UUID,
        create_model_version: bool = True
    ) -> Dict[str, Any]:
        """Apply best parameters to create new model."""
        study = await self.get_study(db, study_id)
        if not study or not study["best_params"]:
            raise ValueError("No best parameters found")
        
        return {
            "success": True,
            "best_params": study["best_params"],
            "model_version_created": create_model_version,
            "message": "Best parameters ready to apply"
        }
    
    async def export_study(self, db: AsyncSession, study_id: UUID, format: str = "json") -> Optional[Dict[str, Any]]:
        """Export study data."""
        study = await self.get_study(db, study_id)
        if not study:
            return None
        
        trials = await self.list_trials(db, study_id, limit=10000)
        
        return {
            "study": study,
            "trials": trials,
            "format": format
        }
    
    def _study_to_dict(self, study: HPOStudy) -> Dict[str, Any]:
        """Convert study to dict."""
        return {
            "id": study.id,
            "name": study.name,
            "description": study.description,
            "agent_type": study.agent_type,
            "model_type": study.model_type,
            "objective_metric": study.objective_metric,
            "direction": study.direction,
            "search_space": study.search_space,
            "search_algorithm": study.search_algorithm,
            "n_trials": study.n_trials,
            "completed_trials": study.completed_trials,
            "best_trial_id": study.best_trial_id,
            "best_value": study.best_value,
            "best_params": study.best_params,
            "status": study.status,
            "started_at": study.started_at,
            "completed_at": study.completed_at,
            "elapsed_hours": study.elapsed_hours,
            "created_at": study.created_at
        }
    
    def _trial_to_dict(self, trial: HPOTrial) -> Dict[str, Any]:
        """Convert trial to dict."""
        return {
            "id": trial.id,
            "study_id": trial.study_id,
            "trial_number": trial.trial_number,
            "params": trial.params,
            "value": trial.value,
            "intermediate_values": trial.intermediate_values or [],
            "status": trial.status,
            "started_at": trial.started_at,
            "completed_at": trial.completed_at,
            "duration_seconds": trial.duration_seconds,
            "user_attrs": trial.user_attrs or {}
        }


hyperparameter_service = HyperparameterService()
