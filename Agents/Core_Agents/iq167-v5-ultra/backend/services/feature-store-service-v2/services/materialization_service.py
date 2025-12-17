"""
IQ-167 V5.0 ULTRA - Feature Store Service - Materialization Service

Business logic for feature materialization from offline to online store.
"""

import uuid
import asyncio
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func

from models import MaterializationJob, FeatureGroup, Feature, DataSource
from redis_client import FeatureStoreRedisClient
from config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


@dataclass
class MaterializationConfig:
    """Configuration for materialization job."""
    batch_size: int = 10000
    parallelism: int = 4
    timeout_seconds: int = 300
    max_retries: int = 3
    write_to_online: bool = True
    write_to_offline: bool = True
    incremental: bool = False
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None


@dataclass
class MaterializationProgress:
    """Progress tracking for materialization job."""
    job_id: str
    status: str
    progress: float
    rows_processed: int
    rows_written: int
    entities_updated: int
    started_at: Optional[datetime]
    estimated_completion: Optional[datetime]
    error: Optional[str]


class MaterializationService:
    """Service for feature materialization operations."""
    
    def __init__(self, db: AsyncSession, redis: FeatureStoreRedisClient):
        self.db = db
        self.redis = redis
    
    async def create_job(
        self,
        feature_group_id: str,
        job_type: str = "full",
        config: Optional[MaterializationConfig] = None,
        triggered_by: str = "api"
    ) -> Optional[MaterializationJob]:
        """
        Create a new materialization job.
        """
        try:
            fg_uuid = uuid.UUID(feature_group_id)
        except ValueError:
            logger.error(f"Invalid feature group ID: {feature_group_id}")
            return None
        
        # Check for existing running job
        result = await self.db.execute(
            select(MaterializationJob).where(
                and_(
                    MaterializationJob.feature_group_id == fg_uuid,
                    MaterializationJob.status.in_(["pending", "running"])
                )
            )
        )
        if result.scalar_one_or_none():
            logger.warning(f"Job already running for feature group {feature_group_id}")
            return None
        
        # Get feature group
        result = await self.db.execute(
            select(FeatureGroup).where(FeatureGroup.id == fg_uuid)
        )
        feature_group = result.scalar_one_or_none()
        
        if not feature_group:
            logger.error(f"Feature group not found: {feature_group_id}")
            return None
        
        config = config or MaterializationConfig()
        
        # Create job
        job = MaterializationJob(
            feature_group_id=fg_uuid,
            job_type=job_type,
            start_time=config.start_time,
            end_time=config.end_time,
            status="pending",
            scheduled_at=datetime.utcnow(),
            config={
                "batch_size": config.batch_size,
                "parallelism": config.parallelism,
                "write_to_online": config.write_to_online,
                "write_to_offline": config.write_to_offline,
                "incremental": config.incremental
            },
            triggered_by=triggered_by,
            max_retries=config.max_retries
        )
        
        self.db.add(job)
        await self.db.commit()
        await self.db.refresh(job)
        
        logger.info(f"Created materialization job {job.id} for feature group {feature_group_id}")
        
        return job
    
    async def execute_job(self, job_id: str) -> bool:
        """
        Execute a materialization job.
        
        This is the main entry point for running materialization.
        In production, this would be called by a background worker.
        """
        try:
            j_uuid = uuid.UUID(job_id)
        except ValueError:
            logger.error(f"Invalid job ID: {job_id}")
            return False
        
        result = await self.db.execute(
            select(MaterializationJob)
            .where(MaterializationJob.id == j_uuid)
        )
        job = result.scalar_one_or_none()
        
        if not job:
            logger.error(f"Job not found: {job_id}")
            return False
        
        if job.status != "pending":
            logger.warning(f"Job {job_id} is not pending, status: {job.status}")
            return False
        
        try:
            # Update status to running
            job.status = "running"
            job.started_at = datetime.utcnow()
            await self.db.commit()
            
            await self.redis.set_materialization_status(job_id, "running", progress=0.0)
            
            # Get feature group and features
            result = await self.db.execute(
                select(FeatureGroup).where(FeatureGroup.id == job.feature_group_id)
            )
            feature_group = result.scalar_one_or_none()
            
            result = await self.db.execute(
                select(Feature).where(Feature.feature_group_id == job.feature_group_id)
            )
            features = result.scalars().all()
            
            # Execute materialization
            success = await self._materialize(job, feature_group, features)
            
            if success:
                job.status = "completed"
                job.progress = 1.0
                
                # Update feature group
                feature_group.last_materialized_at = datetime.utcnow()
                feature_group.materialization_count += 1
                
                await self.redis.set_materialization_status(job_id, "completed", progress=1.0)
            else:
                job.status = "failed"
                await self.redis.set_materialization_status(job_id, "failed", error="Materialization failed")
            
            job.completed_at = datetime.utcnow()
            job.duration_seconds = (job.completed_at - job.started_at).total_seconds()
            
            await self.db.commit()
            
            logger.info(f"Job {job_id} completed with status: {job.status}")
            return success
            
        except Exception as e:
            logger.exception(f"Error executing job {job_id}: {e}")
            
            job.status = "failed"
            job.error_message = str(e)
            job.completed_at = datetime.utcnow()
            if job.started_at:
                job.duration_seconds = (job.completed_at - job.started_at).total_seconds()
            
            await self.db.commit()
            await self.redis.set_materialization_status(job_id, "failed", error=str(e))
            
            return False
    
    async def _materialize(
        self,
        job: MaterializationJob,
        feature_group: FeatureGroup,
        features: List[Feature]
    ) -> bool:
        """
        Perform the actual materialization.
        
        In production, this would:
        1. Query the data source
        2. Apply transformations
        3. Write to online store (Redis)
        4. Optionally write to offline store
        """
        config = job.config or {}
        batch_size = config.get("batch_size", settings.COMPUTATION_BATCH_SIZE)
        
        # Simulate data processing
        # In production, this would query the actual data source
        total_rows = 10000  # Simulated
        processed = 0
        
        try:
            while processed < total_rows:
                # Process batch
                batch_end = min(processed + batch_size, total_rows)
                
                # Simulate batch processing
                await asyncio.sleep(0.1)
                
                # Generate sample data for online store
                if config.get("write_to_online", True):
                    await self._write_batch_to_online(
                        feature_group,
                        features,
                        processed,
                        batch_end
                    )
                
                processed = batch_end
                progress = processed / total_rows
                
                # Update progress
                job.progress = progress
                job.rows_processed = processed
                
                await self.redis.set_materialization_status(
                    str(job.id),
                    "running",
                    progress=progress
                )
            
            job.rows_written = total_rows
            job.entities_updated = total_rows // 10  # Simulated
            
            return True
            
        except Exception as e:
            logger.exception(f"Materialization error: {e}")
            job.error_message = str(e)
            return False
    
    async def _write_batch_to_online(
        self,
        feature_group: FeatureGroup,
        features: List[Feature],
        start_idx: int,
        end_idx: int
    ):
        """Write a batch of feature values to online store."""
        # Generate sample entity IDs and feature values
        # In production, this would come from actual data processing
        
        for i in range(start_idx, end_idx, 100):
            batch_end = min(i + 100, end_idx)
            
            for entity_idx in range(i, batch_end):
                entity_id = f"entity_{entity_idx}"
                
                # Generate sample feature values
                feature_values = {}
                for feature in features:
                    if feature.value_type in ("float32", "float64"):
                        feature_values[feature.name] = float(entity_idx) * 0.1
                    elif feature.value_type in ("int32", "int64"):
                        feature_values[feature.name] = entity_idx
                    elif feature.value_type == "string":
                        feature_values[feature.name] = f"value_{entity_idx}"
                    elif feature.value_type == "bool":
                        feature_values[feature.name] = entity_idx % 2 == 0
                    else:
                        feature_values[feature.name] = entity_idx
                
                # Write to Redis
                await self.redis.set_feature_values(
                    feature_group.entity_type,
                    entity_id,
                    feature_values,
                    feature_group.ttl_seconds
                )
    
    async def get_job_progress(self, job_id: str) -> Optional[MaterializationProgress]:
        """Get the current progress of a materialization job."""
        try:
            j_uuid = uuid.UUID(job_id)
        except ValueError:
            return None
        
        # Check Redis first for live progress
        redis_status = await self.redis.get_materialization_status(job_id)
        
        result = await self.db.execute(
            select(MaterializationJob).where(MaterializationJob.id == j_uuid)
        )
        job = result.scalar_one_or_none()
        
        if not job:
            return None
        
        progress = job.progress
        if redis_status and job.status == "running":
            progress = float(redis_status.get("progress", progress))
        
        # Estimate completion time
        estimated_completion = None
        if job.status == "running" and job.started_at and progress > 0:
            elapsed = (datetime.utcnow() - job.started_at).total_seconds()
            estimated_total = elapsed / progress
            remaining = estimated_total - elapsed
            estimated_completion = datetime.utcnow() + timedelta(seconds=remaining)
        
        return MaterializationProgress(
            job_id=job_id,
            status=job.status,
            progress=progress,
            rows_processed=job.rows_processed,
            rows_written=job.rows_written,
            entities_updated=job.entities_updated,
            started_at=job.started_at,
            estimated_completion=estimated_completion,
            error=job.error_message
        )
    
    async def cancel_job(self, job_id: str) -> bool:
        """Cancel a running or pending job."""
        try:
            j_uuid = uuid.UUID(job_id)
        except ValueError:
            return False
        
        result = await self.db.execute(
            select(MaterializationJob).where(MaterializationJob.id == j_uuid)
        )
        job = result.scalar_one_or_none()
        
        if not job:
            return False
        
        if job.status not in ["pending", "running"]:
            return False
        
        job.status = "cancelled"
        job.completed_at = datetime.utcnow()
        if job.started_at:
            job.duration_seconds = (job.completed_at - job.started_at).total_seconds()
        
        await self.db.commit()
        await self.redis.set_materialization_status(job_id, "cancelled")
        
        return True
    
    async def retry_job(self, job_id: str) -> Optional[MaterializationJob]:
        """Retry a failed or cancelled job."""
        try:
            j_uuid = uuid.UUID(job_id)
        except ValueError:
            return None
        
        result = await self.db.execute(
            select(MaterializationJob).where(MaterializationJob.id == j_uuid)
        )
        job = result.scalar_one_or_none()
        
        if not job:
            return None
        
        if job.status not in ["failed", "cancelled"]:
            return None
        
        if job.retry_count >= job.max_retries:
            return None
        
        # Reset job for retry
        job.status = "pending"
        job.retry_count += 1
        job.error_message = None
        job.error_traceback = None
        job.progress = 0.0
        job.started_at = None
        job.completed_at = None
        job.duration_seconds = None
        job.rows_processed = 0
        job.rows_written = 0
        job.entities_updated = 0
        
        await self.db.commit()
        await self.db.refresh(job)
        
        return job
    
    async def get_job_statistics(self) -> Dict[str, Any]:
        """Get overall materialization statistics."""
        stats = {}
        
        # Count by status
        for status in ["pending", "running", "completed", "failed", "cancelled"]:
            result = await self.db.execute(
                select(func.count(MaterializationJob.id))
                .where(MaterializationJob.status == status)
            )
            stats[f"{status}_count"] = result.scalar()
        
        # Recent jobs (last 24 hours)
        cutoff = datetime.utcnow() - timedelta(hours=24)
        
        result = await self.db.execute(
            select(func.count(MaterializationJob.id))
            .where(
                and_(
                    MaterializationJob.status == "completed",
                    MaterializationJob.completed_at >= cutoff
                )
            )
        )
        stats["completed_24h"] = result.scalar()
        
        result = await self.db.execute(
            select(func.count(MaterializationJob.id))
            .where(
                and_(
                    MaterializationJob.status == "failed",
                    MaterializationJob.completed_at >= cutoff
                )
            )
        )
        stats["failed_24h"] = result.scalar()
        
        # Average duration
        result = await self.db.execute(
            select(func.avg(MaterializationJob.duration_seconds))
            .where(MaterializationJob.status == "completed")
        )
        stats["avg_duration_seconds"] = result.scalar() or 0
        
        return stats
