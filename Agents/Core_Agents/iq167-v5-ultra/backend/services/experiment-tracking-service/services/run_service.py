"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Run Service - Business logic for runs.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from models import Experiment, Run, Project
from config import settings
from redis_client import redis_client


class RunService:
    """Service for run operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create_run(
        self,
        experiment_id: UUID,
        run_name: Optional[str] = None,
        source_type: Optional[str] = None,
        source_name: Optional[str] = None,
        user_id: Optional[str] = None,
        user_name: Optional[str] = None,
        git_commit: Optional[str] = None,
        git_branch: Optional[str] = None,
        tags: List[str] = None,
        metadata: Dict[str, Any] = None,
        parent_run_id: Optional[UUID] = None
    ) -> Run:
        """Create a new run."""
        # Get experiment
        exp_result = await self.db.execute(
            select(Experiment).where(Experiment.id == experiment_id)
        )
        experiment = exp_result.scalar_one_or_none()
        
        if not experiment:
            raise ValueError("Experiment not found")
        
        # Check run limit
        if experiment.run_count >= settings.MAX_RUNS_PER_EXPERIMENT:
            raise ValueError(f"Maximum runs ({settings.MAX_RUNS_PER_EXPERIMENT}) reached")
        
        # Generate run number
        run_number = experiment.run_count + 1
        run_name = run_name or f"run-{run_number}"
        
        run = Run(
            id=uuid4(),
            experiment_id=experiment_id,
            run_name=run_name,
            run_number=run_number,
            status="scheduled",
            source_type=source_type,
            source_name=source_name,
            user_id=user_id,
            user_name=user_name,
            git_commit=git_commit,
            git_branch=git_branch,
            tags=tags or [],
            metadata=metadata or {},
            parent_run_id=parent_run_id,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        self.db.add(run)
        
        # Update experiment
        experiment.run_count = run_number
        experiment.updated_at = datetime.utcnow()
        
        # Update project
        await self.db.execute(
            update(Project)
            .where(Project.id == experiment.project_id)
            .values(run_count=Project.run_count + 1, updated_at=datetime.utcnow())
        )
        
        await self.db.commit()
        await self.db.refresh(run)
        
        return run
    
    async def get_run(self, run_id: UUID) -> Optional[Run]:
        """Get run by ID."""
        result = await self.db.execute(
            select(Run).where(Run.id == run_id)
        )
        return result.scalar_one_or_none()
    
    async def start_run(self, run_id: UUID) -> Run:
        """Start a run."""
        run = await self.get_run(run_id)
        if not run:
            raise ValueError("Run not found")
        
        if run.status != "scheduled":
            raise ValueError(f"Cannot start run in status: {run.status}")
        
        run.status = "running"
        run.start_time = datetime.utcnow()
        run.updated_at = datetime.utcnow()
        
        await self.db.commit()
        
        # Track in Redis
        await redis_client.set_active_run(run_id, run.experiment_id)
        await redis_client.set_run_status(run_id, "running")
        
        return run
    
    async def end_run(
        self,
        run_id: UUID,
        status: str = "completed",
        error_message: Optional[str] = None,
        error_traceback: Optional[str] = None
    ) -> Run:
        """End a run."""
        run = await self.get_run(run_id)
        if not run:
            raise ValueError("Run not found")
        
        valid_statuses = ["completed", "failed", "killed", "timeout"]
        if status not in valid_statuses:
            raise ValueError(f"Invalid end status: {status}")
        
        run.status = status
        run.end_time = datetime.utcnow()
        
        if run.start_time:
            run.duration_seconds = (run.end_time - run.start_time).total_seconds()
        
        if error_message:
            run.error_message = error_message
        if error_traceback:
            run.error_traceback = error_traceback
        
        run.updated_at = datetime.utcnow()
        
        await self.db.commit()
        
        # Remove from active runs
        await redis_client.remove_active_run(run_id)
        await redis_client.set_run_status(run_id, status)
        
        # Update experiment completed count
        if status == "completed":
            await self.db.execute(
                update(Experiment)
                .where(Experiment.id == run.experiment_id)
                .values(
                    completed_runs=Experiment.completed_runs + 1,
                    updated_at=datetime.utcnow()
                )
            )
            await self.db.commit()
        
        return run
    
    async def get_stale_runs(self, hours: int = None) -> List[Run]:
        """Get runs that have been running too long."""
        hours = hours or settings.STALE_RUN_HOURS
        cutoff = datetime.utcnow() - timedelta(hours=hours)
        
        result = await self.db.execute(
            select(Run)
            .where(
                Run.status == "running",
                Run.start_time < cutoff
            )
        )
        return list(result.scalars().all())
    
    async def cleanup_stale_runs(self) -> int:
        """Mark stale runs as timeout."""
        if not settings.AUTO_END_STALE_RUNS:
            return 0
        
        stale_runs = await self.get_stale_runs()
        count = 0
        
        for run in stale_runs:
            await self.end_run(
                run.id,
                status="timeout",
                error_message="Run exceeded maximum duration"
            )
            count += 1
        
        return count
    
    async def get_run_metrics_summary(self, run_id: UUID) -> Dict[str, Any]:
        """Get summary of run metrics."""
        metrics = await redis_client.get_latest_metrics(run_id)
        return {"run_id": str(run_id), "metrics": metrics}
