"""
IQ-167 V5.0 ULTRA - Experiment Service
Manages ML experiments, runs, and tracking.
"""

import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID, uuid4

from sqlalchemy import select, update, and_, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from models import (
    Experiment, ExperimentRun, ExperimentStatus, RunStatus,
    TrainingJob, JobStatus
)
from redis_client import redis_manager

logger = logging.getLogger(__name__)


class ExperimentService:
    """Service for managing ML experiments."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ============================================================
    # Experiment Management
    # ============================================================
    
    async def create_experiment(
        self,
        name: str,
        description: str = None,
        objective: str = "minimize",
        primary_metric: str = "val_loss",
        tags: List[str] = None,
        metadata: Dict[str, Any] = None,
        owner_id: UUID = None,
        team_id: UUID = None
    ) -> Experiment:
        """Create a new experiment."""
        # Check for duplicate name
        existing = await self.get_experiment_by_name(name)
        if existing:
            raise ValueError(f"Experiment '{name}' already exists")
        
        experiment = Experiment(
            id=uuid4(),
            name=name,
            description=description,
            status=ExperimentStatus.ACTIVE,
            objective=objective,
            primary_metric=primary_metric,
            tags=tags or [],
            metadata=metadata or {},
            owner_id=owner_id,
            team_id=team_id,
            created_at=datetime.utcnow()
        )
        
        self.db.add(experiment)
        await self.db.flush()
        
        logger.info(f"Created experiment: {experiment.id} - {name}")
        return experiment
    
    async def get_experiment(self, experiment_id: UUID) -> Optional[Experiment]:
        """Get experiment by ID."""
        # Try cache first
        cached = await redis_manager.get_cached_experiment(str(experiment_id))
        if cached:
            # Reconstitute from cache for read operations
            pass
        
        result = await self.db.execute(
            select(Experiment).where(Experiment.id == experiment_id)
        )
        return result.scalar_one_or_none()
    
    async def get_experiment_by_name(self, name: str) -> Optional[Experiment]:
        """Get experiment by name."""
        result = await self.db.execute(
            select(Experiment).where(Experiment.name == name)
        )
        return result.scalar_one_or_none()
    
    async def list_experiments(
        self,
        status: ExperimentStatus = None,
        owner_id: UUID = None,
        team_id: UUID = None,
        tags: List[str] = None,
        search: str = None,
        limit: int = 50,
        offset: int = 0
    ) -> Tuple[List[Experiment], int]:
        """List experiments with filters."""
        query = select(Experiment)
        count_query = select(func.count(Experiment.id))
        
        if status:
            query = query.where(Experiment.status == status)
            count_query = count_query.where(Experiment.status == status)
        
        if owner_id:
            query = query.where(Experiment.owner_id == owner_id)
            count_query = count_query.where(Experiment.owner_id == owner_id)
        
        if team_id:
            query = query.where(Experiment.team_id == team_id)
            count_query = count_query.where(Experiment.team_id == team_id)
        
        if tags:
            query = query.where(Experiment.tags.overlap(tags))
            count_query = count_query.where(Experiment.tags.overlap(tags))
        
        if search:
            search_filter = or_(
                Experiment.name.ilike(f"%{search}%"),
                Experiment.description.ilike(f"%{search}%")
            )
            query = query.where(search_filter)
            count_query = count_query.where(search_filter)
        
        # Get total
        total_result = await self.db.execute(count_query)
        total = total_result.scalar()
        
        # Get paginated results
        query = query.order_by(Experiment.created_at.desc())
        query = query.limit(limit).offset(offset)
        
        result = await self.db.execute(query)
        experiments = result.scalars().all()
        
        return list(experiments), total
    
    async def update_experiment(
        self,
        experiment_id: UUID,
        name: str = None,
        description: str = None,
        status: ExperimentStatus = None,
        tags: List[str] = None,
        metadata: Dict[str, Any] = None
    ) -> Experiment:
        """Update experiment."""
        experiment = await self.get_experiment(experiment_id)
        if not experiment:
            raise ValueError(f"Experiment {experiment_id} not found")
        
        if name:
            experiment.name = name
        if description is not None:
            experiment.description = description
        if status:
            experiment.status = status
        if tags is not None:
            experiment.tags = tags
        if metadata is not None:
            experiment.metadata = metadata
        
        experiment.updated_at = datetime.utcnow()
        await self.db.flush()
        
        # Invalidate cache
        await redis_manager.invalidate_experiment_cache(str(experiment_id))
        
        return experiment
    
    async def delete_experiment(self, experiment_id: UUID):
        """Delete experiment and all runs."""
        experiment = await self.get_experiment(experiment_id)
        if not experiment:
            raise ValueError(f"Experiment {experiment_id} not found")
        
        # Check for running jobs
        active_runs = await self.db.execute(
            select(func.count(ExperimentRun.id))
            .where(and_(
                ExperimentRun.experiment_id == experiment_id,
                ExperimentRun.status == RunStatus.RUNNING
            ))
        )
        if active_runs.scalar() > 0:
            raise ValueError("Cannot delete experiment with running jobs")
        
        await self.db.delete(experiment)
        await self.db.flush()
        
        await redis_manager.invalidate_experiment_cache(str(experiment_id))
        logger.info(f"Deleted experiment: {experiment_id}")
    
    # ============================================================
    # Run Management
    # ============================================================
    
    async def create_run(
        self,
        experiment_id: UUID,
        run_name: str = None,
        hyperparameters: Dict[str, Any] = None,
        config: Dict[str, Any] = None,
        tags: List[str] = None,
        source_type: str = None,
        source_name: str = None,
        source_version: str = None,
        parent_run_id: UUID = None
    ) -> ExperimentRun:
        """Create a new experiment run."""
        experiment = await self.get_experiment(experiment_id)
        if not experiment:
            raise ValueError(f"Experiment {experiment_id} not found")
        
        # Get next run number
        run_number = await self._get_next_run_number(experiment_id)
        
        if not run_name:
            run_name = f"run-{run_number}"
        
        run = ExperimentRun(
            id=uuid4(),
            experiment_id=experiment_id,
            run_name=run_name,
            run_number=run_number,
            status=RunStatus.QUEUED,
            hyperparameters=hyperparameters or {},
            config=config or {},
            tags=tags or [],
            source_type=source_type,
            source_name=source_name,
            source_version=source_version,
            parent_run_id=parent_run_id,
            created_at=datetime.utcnow()
        )
        
        self.db.add(run)
        await self.db.flush()
        
        logger.info(f"Created run: {run.id} for experiment {experiment_id}")
        return run
    
    async def _get_next_run_number(self, experiment_id: UUID) -> int:
        """Get next run number for experiment."""
        result = await self.db.execute(
            select(func.max(ExperimentRun.run_number))
            .where(ExperimentRun.experiment_id == experiment_id)
        )
        max_num = result.scalar()
        return (max_num or 0) + 1
    
    async def get_run(self, run_id: UUID) -> Optional[ExperimentRun]:
        """Get run by ID."""
        result = await self.db.execute(
            select(ExperimentRun).where(ExperimentRun.id == run_id)
        )
        return result.scalar_one_or_none()
    
    async def list_runs(
        self,
        experiment_id: UUID = None,
        status: RunStatus = None,
        parent_run_id: UUID = None,
        tags: List[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> Tuple[List[ExperimentRun], int]:
        """List runs with filters."""
        query = select(ExperimentRun)
        count_query = select(func.count(ExperimentRun.id))
        
        if experiment_id:
            query = query.where(ExperimentRun.experiment_id == experiment_id)
            count_query = count_query.where(ExperimentRun.experiment_id == experiment_id)
        
        if status:
            query = query.where(ExperimentRun.status == status)
            count_query = count_query.where(ExperimentRun.status == status)
        
        if parent_run_id:
            query = query.where(ExperimentRun.parent_run_id == parent_run_id)
            count_query = count_query.where(ExperimentRun.parent_run_id == parent_run_id)
        
        if tags:
            query = query.where(ExperimentRun.tags.overlap(tags))
            count_query = count_query.where(ExperimentRun.tags.overlap(tags))
        
        total_result = await self.db.execute(count_query)
        total = total_result.scalar()
        
        query = query.order_by(ExperimentRun.created_at.desc())
        query = query.limit(limit).offset(offset)
        
        result = await self.db.execute(query)
        runs = result.scalars().all()
        
        return list(runs), total
    
    async def update_run_status(
        self,
        run_id: UUID,
        status: RunStatus,
        error_message: str = None,
        error_traceback: str = None
    ) -> ExperimentRun:
        """Update run status."""
        run = await self.get_run(run_id)
        if not run:
            raise ValueError(f"Run {run_id} not found")
        
        run.status = status
        
        if status == RunStatus.RUNNING and not run.started_at:
            run.started_at = datetime.utcnow()
        
        if status in [RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED, RunStatus.TIMEOUT]:
            run.ended_at = datetime.utcnow()
        
        if error_message:
            run.error_message = error_message
        if error_traceback:
            run.error_traceback = error_traceback
        
        await self.db.flush()
        return run
    
    # ============================================================
    # Metrics Logging
    # ============================================================
    
    async def log_metrics(
        self,
        run_id: UUID,
        metrics: Dict[str, float],
        step: int = None
    ):
        """Log metrics for a run."""
        run = await self.get_run(run_id)
        if not run:
            raise ValueError(f"Run {run_id} not found")
        
        # Update final metrics
        if run.metrics is None:
            run.metrics = {}
        run.metrics.update(metrics)
        
        # Add to metric history
        if run.metric_history is None:
            run.metric_history = {}
        
        for name, value in metrics.items():
            if name not in run.metric_history:
                run.metric_history[name] = []
            run.metric_history[name].append({
                "step": step,
                "value": value,
                "timestamp": datetime.utcnow().isoformat()
            })
        
        await self.db.flush()
    
    async def log_artifact(
        self,
        run_id: UUID,
        artifact_name: str,
        artifact_path: str,
        artifact_type: str = "file"
    ):
        """Log artifact for a run."""
        run = await self.get_run(run_id)
        if not run:
            raise ValueError(f"Run {run_id} not found")
        
        if run.artifacts is None:
            run.artifacts = {}
        
        run.artifacts[artifact_name] = {
            "path": artifact_path,
            "type": artifact_type,
            "logged_at": datetime.utcnow().isoformat()
        }
        
        await self.db.flush()
    
    async def get_run_metrics(
        self,
        run_id: UUID,
        metric_names: List[str] = None
    ) -> Dict[str, Any]:
        """Get metrics for a run."""
        run = await self.get_run(run_id)
        if not run:
            return None
        
        metrics = run.metrics or {}
        
        if metric_names:
            metrics = {k: v for k, v in metrics.items() if k in metric_names}
        
        return metrics
    
    async def get_metric_history(
        self,
        run_id: UUID,
        metric_name: str
    ) -> List[Dict[str, Any]]:
        """Get metric history for a run."""
        run = await self.get_run(run_id)
        if not run or not run.metric_history:
            return []
        
        return run.metric_history.get(metric_name, [])
    
    # ============================================================
    # Experiment Analysis
    # ============================================================
    
    async def get_best_run(
        self,
        experiment_id: UUID,
        metric: str = None
    ) -> Optional[ExperimentRun]:
        """Get best run for experiment based on primary metric."""
        experiment = await self.get_experiment(experiment_id)
        if not experiment:
            return None
        
        metric = metric or experiment.primary_metric
        minimize = experiment.objective == "minimize"
        
        # Get completed runs
        result = await self.db.execute(
            select(ExperimentRun)
            .where(and_(
                ExperimentRun.experiment_id == experiment_id,
                ExperimentRun.status == RunStatus.COMPLETED
            ))
        )
        runs = result.scalars().all()
        
        if not runs:
            return None
        
        # Find best run
        best_run = None
        best_value = float('inf') if minimize else float('-inf')
        
        for run in runs:
            if run.metrics and metric in run.metrics:
                value = run.metrics[metric]
                if minimize and value < best_value:
                    best_value = value
                    best_run = run
                elif not minimize and value > best_value:
                    best_value = value
                    best_run = run
        
        return best_run
    
    async def compare_runs(
        self,
        run_ids: List[UUID],
        metrics: List[str] = None
    ) -> Dict[str, Any]:
        """Compare multiple runs."""
        comparison = {
            "runs": [],
            "metrics": {}
        }
        
        for run_id in run_ids:
            run = await self.get_run(run_id)
            if run:
                run_data = {
                    "id": str(run.id),
                    "name": run.run_name,
                    "status": run.status.value,
                    "hyperparameters": run.hyperparameters,
                    "metrics": run.metrics or {}
                }
                comparison["runs"].append(run_data)
                
                # Aggregate metrics
                for name, value in (run.metrics or {}).items():
                    if metrics is None or name in metrics:
                        if name not in comparison["metrics"]:
                            comparison["metrics"][name] = []
                        comparison["metrics"][name].append({
                            "run_id": str(run.id),
                            "value": value
                        })
        
        return comparison
    
    async def get_experiment_stats(self, experiment_id: UUID) -> Dict[str, Any]:
        """Get statistics for an experiment."""
        runs, total = await self.list_runs(experiment_id=experiment_id, limit=10000)
        
        status_counts = {}
        total_duration = 0
        completed_count = 0
        
        for run in runs:
            status = run.status.value
            status_counts[status] = status_counts.get(status, 0) + 1
            
            if run.started_at and run.ended_at:
                total_duration += (run.ended_at - run.started_at).total_seconds()
                completed_count += 1
        
        return {
            "total_runs": total,
            "status_counts": status_counts,
            "avg_duration_seconds": total_duration / completed_count if completed_count > 0 else 0,
            "success_rate": status_counts.get("completed", 0) / total if total > 0 else 0
        }


# Global instance helper
experiment_service: ExperimentService = None


def get_experiment_service(db: AsyncSession) -> ExperimentService:
    """Get experiment service instance."""
    return ExperimentService(db)
