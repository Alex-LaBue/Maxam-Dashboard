"""
IQ-167 V5.0 ULTRA - Feature Store Service
Materialization Service - Populates online/offline stores from source data.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, update

from models import (
    MaterializationJob, FeatureView, FeatureSet, Feature
)
from redis_client import redis_manager
from config import settings

logger = logging.getLogger(__name__)


class MaterializationService:
    """Service for materializing features to online/offline stores."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ================================================================
    # Job Management
    # ================================================================
    
    async def create_job(
        self,
        feature_view_id: UUID,
        target_store: str,
        start_time: datetime,
        end_time: datetime,
        config: Optional[Dict[str, Any]] = None
    ) -> MaterializationJob:
        """Create a new materialization job."""
        if target_store not in ["online", "offline", "both"]:
            raise ValueError("target_store must be 'online', 'offline', or 'both'")
        
        # Verify feature view exists
        result = await self.db.execute(
            select(FeatureView).where(FeatureView.id == feature_view_id)
        )
        view = result.scalar_one_or_none()
        if not view:
            raise ValueError(f"Feature view {feature_view_id} not found")
        
        job = MaterializationJob(
            id=uuid4(),
            feature_view_id=feature_view_id,
            target_store=target_store,
            start_time=start_time,
            end_time=end_time,
            status="pending",
            progress_percentage=0.0,
            config=config or {},
            created_at=datetime.utcnow()
        )
        
        self.db.add(job)
        await self.db.commit()
        await self.db.refresh(job)
        
        return job
    
    async def get_job(self, job_id: UUID) -> Optional[MaterializationJob]:
        """Get a materialization job by ID."""
        result = await self.db.execute(
            select(MaterializationJob).where(MaterializationJob.id == job_id)
        )
        return result.scalar_one_or_none()
    
    async def list_jobs(
        self,
        feature_view_id: Optional[UUID] = None,
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[MaterializationJob]:
        """List materialization jobs with filters."""
        query = select(MaterializationJob)
        
        if feature_view_id:
            query = query.where(MaterializationJob.feature_view_id == feature_view_id)
        if status:
            query = query.where(MaterializationJob.status == status)
        
        query = query.order_by(MaterializationJob.created_at.desc())
        query = query.offset(offset).limit(limit)
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
    
    async def update_job_status(
        self,
        job_id: UUID,
        status: str,
        progress: Optional[float] = None,
        error_message: Optional[str] = None
    ) -> MaterializationJob:
        """Update job status."""
        job = await self.get_job(job_id)
        if not job:
            raise ValueError(f"Job {job_id} not found")
        
        job.status = status
        if progress is not None:
            job.progress_percentage = progress
        if error_message:
            job.error_message = error_message
        
        if status == "running" and not job.started_at:
            job.started_at = datetime.utcnow()
        elif status in ["completed", "failed"]:
            job.completed_at = datetime.utcnow()
            if job.started_at:
                job.duration_seconds = (job.completed_at - job.started_at).total_seconds()
        
        await self.db.commit()
        await self.db.refresh(job)
        return job
    
    async def cancel_job(self, job_id: UUID) -> MaterializationJob:
        """Cancel a pending or running job."""
        job = await self.get_job(job_id)
        if not job:
            raise ValueError(f"Job {job_id} not found")
        
        if job.status not in ["pending", "running"]:
            raise ValueError(f"Cannot cancel job in status: {job.status}")
        
        job.status = "cancelled"
        job.completed_at = datetime.utcnow()
        
        await self.db.commit()
        await self.db.refresh(job)
        return job
    
    # ================================================================
    # Materialization Execution
    # ================================================================
    
    async def run_materialization(
        self,
        job_id: UUID,
        batch_size: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Execute a materialization job.
        This would typically run in a background worker.
        """
        job = await self.get_job(job_id)
        if not job:
            raise ValueError(f"Job {job_id} not found")
        
        # Update status to running
        await self.update_job_status(job_id, "running", progress=0.0)
        
        try:
            # Get feature view
            result = await self.db.execute(
                select(FeatureView).where(FeatureView.id == job.feature_view_id)
            )
            view = result.scalar_one_or_none()
            
            if not view:
                raise ValueError("Feature view not found")
            
            batch_size = batch_size or settings.MATERIALIZATION_BATCH_SIZE
            
            # Simulate materialization process
            total_rows = 0
            total_bytes = 0
            
            # In production, this would:
            # 1. Query source data for the time range
            # 2. Apply transformations
            # 3. Write to online/offline store
            
            # Simulate processing batches
            num_batches = 10
            for i in range(num_batches):
                # Simulate batch processing
                batch_rows = batch_size
                batch_bytes = batch_rows * 100  # Approximate
                
                total_rows += batch_rows
                total_bytes += batch_bytes
                
                progress = ((i + 1) / num_batches) * 100
                await self.update_job_status(job_id, "running", progress=progress)
                
                # Update job metrics
                job.rows_processed = total_rows
                job.rows_written = total_rows
                job.bytes_written = total_bytes
                await self.db.commit()
                
                # Small delay to simulate work
                await asyncio.sleep(0.1)
            
            # Write to online store if target includes online
            if job.target_store in ["online", "both"]:
                await self._materialize_to_online(view, job.start_time, job.end_time)
            
            # Mark as completed
            await self.update_job_status(job_id, "completed", progress=100.0)
            
            # Update feature view last materialized timestamp
            view.last_materialized_at = datetime.utcnow()
            await self.db.commit()
            
            return {
                "job_id": str(job_id),
                "status": "completed",
                "rows_processed": total_rows,
                "rows_written": total_rows,
                "bytes_written": total_bytes
            }
            
        except Exception as e:
            logger.error(f"Materialization failed for job {job_id}: {e}")
            await self.update_job_status(job_id, "failed", error_message=str(e))
            raise
    
    async def _materialize_to_online(
        self,
        view: FeatureView,
        start_time: datetime,
        end_time: datetime
    ) -> int:
        """Materialize features to online store."""
        # In production, this would query source and write to Redis
        # For now, simulate the process
        
        rows_written = 0
        
        # Get feature set
        fs_result = await self.db.execute(
            select(FeatureSet).where(FeatureSet.id == view.feature_set_id)
        )
        feature_set = fs_result.scalar_one_or_none()
        
        if not feature_set:
            return 0
        
        # Simulate writing some sample entities
        sample_entities = [f"entity_{i}" for i in range(100)]
        
        for entity_key in sample_entities:
            # Generate sample feature values
            features = {}
            for f in feature_set.features:
                if f.dtype == "float64":
                    features[f.name] = 0.0
                elif f.dtype == "int64":
                    features[f.name] = 0
                elif f.dtype == "string":
                    features[f.name] = ""
                else:
                    features[f.name] = None
            
            # Write to online store
            success = await redis_manager.set_online_features(
                str(view.id),
                entity_key,
                features,
                end_time,
                view.feature_set.ttl_seconds if view.feature_set else None
            )
            
            if success:
                rows_written += 1
        
        return rows_written
    
    # ================================================================
    # Incremental Materialization
    # ================================================================
    
    async def run_incremental(
        self,
        feature_view_id: UUID,
        target_store: str = "online"
    ) -> Dict[str, Any]:
        """
        Run incremental materialization from last checkpoint.
        """
        result = await self.db.execute(
            select(FeatureView).where(FeatureView.id == feature_view_id)
        )
        view = result.scalar_one_or_none()
        
        if not view:
            raise ValueError("Feature view not found")
        
        # Determine time range
        start_time = view.last_materialized_at or (datetime.utcnow() - timedelta(days=1))
        end_time = datetime.utcnow()
        
        # Create and run job
        job = await self.create_job(
            feature_view_id=feature_view_id,
            target_store=target_store,
            start_time=start_time,
            end_time=end_time,
            config={"incremental": True}
        )
        
        return await self.run_materialization(job.id)
    
    # ================================================================
    # Scheduled Materialization
    # ================================================================
    
    async def get_views_needing_materialization(self) -> List[FeatureView]:
        """Get feature views that need materialization based on their interval."""
        query = select(FeatureView).where(
            and_(
                FeatureView.is_active == True,
                FeatureView.materialize_online == True,
                FeatureView.materialization_interval_seconds.isnot(None)
            )
        )
        
        result = await self.db.execute(query)
        views = result.scalars().all()
        
        needs_materialization = []
        now = datetime.utcnow()
        
        for view in views:
            if view.last_materialized_at is None:
                needs_materialization.append(view)
            else:
                time_since_last = (now - view.last_materialized_at).total_seconds()
                if time_since_last >= view.materialization_interval_seconds:
                    needs_materialization.append(view)
        
        return needs_materialization
    
    async def run_scheduled_materializations(self) -> List[Dict[str, Any]]:
        """Run all scheduled materializations."""
        views = await self.get_views_needing_materialization()
        results = []
        
        for view in views:
            try:
                result = await self.run_incremental(view.id)
                results.append(result)
            except Exception as e:
                logger.error(f"Scheduled materialization failed for view {view.id}: {e}")
                results.append({
                    "view_id": str(view.id),
                    "status": "failed",
                    "error": str(e)
                })
        
        return results
    
    # ================================================================
    # Statistics
    # ================================================================
    
    async def get_materialization_stats(
        self,
        feature_view_id: Optional[UUID] = None,
        days: int = 7
    ) -> Dict[str, Any]:
        """Get materialization statistics."""
        since = datetime.utcnow() - timedelta(days=days)
        
        query = select(MaterializationJob).where(
            MaterializationJob.created_at >= since
        )
        
        if feature_view_id:
            query = query.where(MaterializationJob.feature_view_id == feature_view_id)
        
        result = await self.db.execute(query)
        jobs = result.scalars().all()
        
        total_jobs = len(jobs)
        completed_jobs = len([j for j in jobs if j.status == "completed"])
        failed_jobs = len([j for j in jobs if j.status == "failed"])
        total_rows = sum(j.rows_written or 0 for j in jobs)
        total_bytes = sum(j.bytes_written or 0 for j in jobs)
        
        avg_duration = 0
        completed_with_duration = [j for j in jobs if j.duration_seconds]
        if completed_with_duration:
            avg_duration = sum(j.duration_seconds for j in completed_with_duration) / len(completed_with_duration)
        
        return {
            "period_days": days,
            "total_jobs": total_jobs,
            "completed_jobs": completed_jobs,
            "failed_jobs": failed_jobs,
            "success_rate": completed_jobs / total_jobs if total_jobs > 0 else 0,
            "total_rows_written": total_rows,
            "total_bytes_written": total_bytes,
            "avg_duration_seconds": avg_duration
        }
