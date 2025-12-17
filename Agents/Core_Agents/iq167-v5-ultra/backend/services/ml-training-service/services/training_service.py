"""
IQ-167 V5.0 ULTRA - Training Service
Manages ML training job lifecycle, execution, and monitoring.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID, uuid4

from sqlalchemy import select, update, and_, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from models import (
    TrainingJob, ExperimentRun, JobStatus, JobType,
    RunStatus, ModelFramework
)
from redis_client import redis_manager

logger = logging.getLogger(__name__)


class TrainingService:
    """Service for managing training jobs."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ============================================================
    # Job Creation
    # ============================================================
    
    async def create_training_job(
        self,
        job_name: str,
        framework: ModelFramework,
        entry_point: str,
        run_id: UUID = None,
        job_type: JobType = JobType.TRAINING,
        arguments: Dict[str, Any] = None,
        environment: Dict[str, str] = None,
        cpu_limit: float = None,
        memory_limit_gb: float = None,
        gpu_count: int = 0,
        gpu_type: str = None,
        timeout_seconds: int = None,
        is_distributed: bool = False,
        num_workers: int = 1,
        hpo_config: Dict[str, Any] = None
    ) -> TrainingJob:
        """Create a new training job."""
        # Validate resource limits
        cpu_limit = min(cpu_limit or settings.DEFAULT_CPU_LIMIT, settings.MAX_CPU_LIMIT)
        memory_limit_gb = min(
            memory_limit_gb or settings.DEFAULT_MEMORY_LIMIT_GB,
            settings.MAX_MEMORY_LIMIT_GB
        )
        gpu_count = min(gpu_count, settings.MAX_GPU_COUNT)
        timeout_seconds = min(
            timeout_seconds or settings.DEFAULT_TRAINING_TIMEOUT,
            settings.MAX_TRAINING_TIMEOUT
        )
        
        job = TrainingJob(
            id=uuid4(),
            job_name=job_name,
            job_type=job_type,
            status=JobStatus.PENDING,
            run_id=run_id,
            framework=framework,
            entry_point=entry_point,
            arguments=arguments or {},
            environment=environment or {},
            cpu_request=cpu_limit * 0.5,
            cpu_limit=cpu_limit,
            memory_request_gb=memory_limit_gb * 0.5,
            memory_limit_gb=memory_limit_gb,
            gpu_count=gpu_count,
            gpu_type=gpu_type,
            timeout_seconds=timeout_seconds,
            is_distributed=is_distributed,
            num_workers=num_workers,
            is_hpo=job_type == JobType.HPO,
            hpo_config=hpo_config or {},
            created_at=datetime.utcnow()
        )
        
        self.db.add(job)
        await self.db.flush()
        
        # Enqueue job
        await redis_manager.enqueue_job(
            str(job.id),
            {
                "job_name": job_name,
                "framework": framework.value,
                "entry_point": entry_point,
                "arguments": arguments,
                "environment": environment
            },
            priority=self._calculate_priority(job)
        )
        
        logger.info(f"Created training job: {job.id}")
        return job
    
    def _calculate_priority(self, job: TrainingJob) -> int:
        """Calculate job queue priority (lower = higher priority)."""
        priority = 100
        
        # HPO jobs get lower priority
        if job.is_hpo:
            priority += 50
        
        # Distributed jobs get lower priority (use more resources)
        if job.is_distributed:
            priority += 25
        
        # GPU jobs get higher priority (expensive resources)
        if job.gpu_count > 0:
            priority -= 30
        
        return priority
    
    # ============================================================
    # Job Retrieval
    # ============================================================
    
    async def get_job(self, job_id: UUID) -> Optional[TrainingJob]:
        """Get training job by ID."""
        result = await self.db.execute(
            select(TrainingJob).where(TrainingJob.id == job_id)
        )
        return result.scalar_one_or_none()
    
    async def get_job_by_name(self, job_name: str) -> Optional[TrainingJob]:
        """Get training job by name."""
        result = await self.db.execute(
            select(TrainingJob).where(TrainingJob.job_name == job_name)
        )
        return result.scalar_one_or_none()
    
    async def list_jobs(
        self,
        status: JobStatus = None,
        job_type: JobType = None,
        run_id: UUID = None,
        framework: ModelFramework = None,
        limit: int = 50,
        offset: int = 0
    ) -> Tuple[List[TrainingJob], int]:
        """List training jobs with filters."""
        query = select(TrainingJob)
        count_query = select(func.count(TrainingJob.id))
        
        if status:
            query = query.where(TrainingJob.status == status)
            count_query = count_query.where(TrainingJob.status == status)
        
        if job_type:
            query = query.where(TrainingJob.job_type == job_type)
            count_query = count_query.where(TrainingJob.job_type == job_type)
        
        if run_id:
            query = query.where(TrainingJob.run_id == run_id)
            count_query = count_query.where(TrainingJob.run_id == run_id)
        
        if framework:
            query = query.where(TrainingJob.framework == framework)
            count_query = count_query.where(TrainingJob.framework == framework)
        
        # Get total count
        total_result = await self.db.execute(count_query)
        total = total_result.scalar()
        
        # Get paginated results
        query = query.order_by(TrainingJob.created_at.desc())
        query = query.limit(limit).offset(offset)
        
        result = await self.db.execute(query)
        jobs = result.scalars().all()
        
        return list(jobs), total
    
    async def get_active_job_count(self) -> int:
        """Get count of active jobs."""
        result = await self.db.execute(
            select(func.count(TrainingJob.id))
            .where(TrainingJob.status.in_([
                JobStatus.PENDING,
                JobStatus.QUEUED,
                JobStatus.INITIALIZING,
                JobStatus.RUNNING
            ]))
        )
        return result.scalar() or 0
    
    # ============================================================
    # Job Lifecycle Management
    # ============================================================
    
    async def start_job(self, job_id: UUID) -> TrainingJob:
        """Start a pending job."""
        job = await self.get_job(job_id)
        if not job:
            raise ValueError(f"Job {job_id} not found")
        
        if job.status not in [JobStatus.PENDING, JobStatus.QUEUED]:
            raise ValueError(f"Job {job_id} cannot be started (status: {job.status})")
        
        job.status = JobStatus.INITIALIZING
        job.started_at = datetime.utcnow()
        
        await self.db.flush()
        
        # Track as active
        await redis_manager.add_active_job(str(job_id))
        await redis_manager.set_job_state(str(job_id), "initializing")
        
        # Update associated run
        if job.run_id:
            await self.db.execute(
                update(ExperimentRun)
                .where(ExperimentRun.id == job.run_id)
                .values(status=RunStatus.RUNNING, started_at=datetime.utcnow())
            )
        
        logger.info(f"Started job: {job_id}")
        return job
    
    async def update_job_status(
        self,
        job_id: UUID,
        status: JobStatus,
        error_message: str = None,
        error_code: str = None
    ) -> TrainingJob:
        """Update job status."""
        job = await self.get_job(job_id)
        if not job:
            raise ValueError(f"Job {job_id} not found")
        
        job.status = status
        
        if error_message:
            job.error_message = error_message
        if error_code:
            job.error_code = error_code
        
        # Handle terminal states
        if status in [JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED, JobStatus.TIMEOUT]:
            job.ended_at = datetime.utcnow()
            await redis_manager.remove_active_job(str(job_id))
            
            # Update associated run
            if job.run_id:
                run_status = RunStatus.COMPLETED if status == JobStatus.COMPLETED else RunStatus.FAILED
                if status == JobStatus.CANCELLED:
                    run_status = RunStatus.CANCELLED
                elif status == JobStatus.TIMEOUT:
                    run_status = RunStatus.TIMEOUT
                
                await self.db.execute(
                    update(ExperimentRun)
                    .where(ExperimentRun.id == job.run_id)
                    .values(
                        status=run_status,
                        ended_at=datetime.utcnow(),
                        error_message=error_message
                    )
                )
        
        await self.db.flush()
        await redis_manager.set_job_state(str(job_id), status.value)
        
        logger.info(f"Updated job {job_id} status to {status}")
        return job
    
    async def cancel_job(self, job_id: UUID, reason: str = None) -> TrainingJob:
        """Cancel a running job."""
        job = await self.get_job(job_id)
        if not job:
            raise ValueError(f"Job {job_id} not found")
        
        if job.status in [JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED]:
            raise ValueError(f"Job {job_id} already finished")
        
        # Signal cancellation
        await redis_manager.publish_event("job_control", {
            "job_id": str(job_id),
            "action": "cancel",
            "reason": reason
        })
        
        return await self.update_job_status(
            job_id,
            JobStatus.CANCELLED,
            error_message=reason or "Job cancelled by user"
        )
    
    # ============================================================
    # Progress Tracking
    # ============================================================
    
    async def update_job_progress(
        self,
        job_id: UUID,
        progress: float,
        current_epoch: int = None,
        total_epochs: int = None,
        current_step: int = None,
        total_steps: int = None,
        metrics: Dict[str, float] = None
    ):
        """Update job training progress."""
        job = await self.get_job(job_id)
        if not job:
            raise ValueError(f"Job {job_id} not found")
        
        job.progress = progress
        if current_epoch is not None:
            job.current_epoch = current_epoch
        if total_epochs is not None:
            job.total_epochs = total_epochs
        if current_step is not None:
            job.current_step = current_step
        if total_steps is not None:
            job.total_steps = total_steps
        
        await self.db.flush()
        
        # Update Redis cache
        await redis_manager.update_job_progress(
            str(job_id),
            progress,
            current_epoch,
            total_epochs,
            current_step,
            total_steps,
            metrics
        )
        
        # Update heartbeat
        await redis_manager.update_job_heartbeat(str(job_id))
    
    async def get_job_progress(self, job_id: UUID) -> Dict[str, Any]:
        """Get job progress from cache."""
        # Try cache first
        progress = await redis_manager.get_job_progress(str(job_id))
        if progress:
            return progress
        
        # Fallback to database
        job = await self.get_job(job_id)
        if job:
            return {
                "progress": job.progress or 0,
                "current_epoch": job.current_epoch,
                "total_epochs": job.total_epochs,
                "current_step": job.current_step,
                "total_steps": job.total_steps
            }
        return None
    
    # ============================================================
    # Job Monitoring
    # ============================================================
    
    async def check_stale_jobs(self):
        """Check for jobs that haven't reported heartbeat."""
        stale_job_ids = await redis_manager.get_stale_jobs(
            settings.JOB_HEARTBEAT_INTERVAL * 3
        )
        
        for job_id in stale_job_ids:
            try:
                job = await self.get_job(UUID(job_id))
                if job and job.status == JobStatus.RUNNING:
                    # Check retry count
                    if job.retry_count < job.max_retries:
                        job.retry_count += 1
                        job.status = JobStatus.QUEUED
                        await redis_manager.enqueue_job(job_id, {}, priority=0)
                        logger.warning(f"Requeuing stale job {job_id} (retry {job.retry_count})")
                    else:
                        await self.update_job_status(
                            UUID(job_id),
                            JobStatus.FAILED,
                            error_message="Job became unresponsive"
                        )
                        logger.error(f"Failed stale job {job_id} after max retries")
            except Exception as e:
                logger.error(f"Error checking stale job {job_id}: {e}")
    
    async def cleanup_old_jobs(self, age_days: int = None):
        """Clean up old completed jobs."""
        age_days = age_days or settings.JOB_CLEANUP_AGE_DAYS
        cutoff = datetime.utcnow() - timedelta(days=age_days)
        
        result = await self.db.execute(
            select(TrainingJob)
            .where(and_(
                TrainingJob.status.in_([
                    JobStatus.COMPLETED,
                    JobStatus.FAILED,
                    JobStatus.CANCELLED
                ]),
                TrainingJob.ended_at < cutoff
            ))
        )
        old_jobs = result.scalars().all()
        
        for job in old_jobs:
            await self.db.delete(job)
        
        await self.db.flush()
        logger.info(f"Cleaned up {len(old_jobs)} old jobs")
        return len(old_jobs)
    
    # ============================================================
    # Resource Estimation
    # ============================================================
    
    async def estimate_completion_time(self, job_id: UUID) -> Optional[datetime]:
        """Estimate job completion time based on progress."""
        progress = await self.get_job_progress(job_id)
        if not progress or progress["progress"] <= 0:
            return None
        
        job = await self.get_job(job_id)
        if not job or not job.started_at:
            return None
        
        elapsed = (datetime.utcnow() - job.started_at).total_seconds()
        total_estimated = elapsed / (progress["progress"] / 100)
        remaining = total_estimated - elapsed
        
        return datetime.utcnow() + timedelta(seconds=remaining)
    
    async def get_resource_usage(self, job_id: UUID) -> Dict[str, Any]:
        """Get resource usage for a job."""
        job = await self.get_job(job_id)
        if not job:
            return None
        
        duration_hours = 0
        if job.started_at:
            end_time = job.ended_at or datetime.utcnow()
            duration_hours = (end_time - job.started_at).total_seconds() / 3600
        
        return {
            "cpu_hours": job.cpu_limit * duration_hours,
            "memory_gb_hours": job.memory_limit_gb * duration_hours,
            "gpu_hours": job.gpu_count * duration_hours,
            "duration_hours": duration_hours
        }


# Global instance helper
training_service: TrainingService = None


def get_training_service(db: AsyncSession) -> TrainingService:
    """Get training service instance."""
    return TrainingService(db)
