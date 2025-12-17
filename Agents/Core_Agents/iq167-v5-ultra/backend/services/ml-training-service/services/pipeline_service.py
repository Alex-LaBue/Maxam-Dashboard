"""
IQ-167 V5.0 ULTRA - ML Training Service
Pipeline Service - Training pipeline orchestration
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete, func, and_, or_

from models import Pipeline, PipelineRun, PipelineStage, PipelineStageRun
from redis_client import redis_manager

logger = logging.getLogger(__name__)


class PipelineService:
    """Service for managing ML training pipelines."""
    
    # Pipeline templates by agent type
    TEMPLATES = {
        "sentiment_agent_pipeline": {
            "agent_type": "sentiment",
            "description": "Standard training pipeline for Sentiment Agent",
            "stages": [
                {"name": "data_collection", "stage_type": "data_prep", "config": {"sources": ["twitter", "reddit", "news"]}},
                {"name": "text_preprocessing", "stage_type": "data_prep", "config": {"tokenizer": "roberta"}},
                {"name": "feature_extraction", "stage_type": "feature_eng", "config": {"embeddings": "sentence-transformers"}},
                {"name": "model_training", "stage_type": "training", "config": {"model": "finbert", "epochs": 10}},
                {"name": "evaluation", "stage_type": "evaluation", "config": {"metrics": ["accuracy", "f1", "auc"]}},
                {"name": "deployment", "stage_type": "deployment", "config": {"canary": True}}
            ]
        },
        "technical_agent_pipeline": {
            "agent_type": "technical",
            "description": "Standard training pipeline for Technical Agent",
            "stages": [
                {"name": "ohlcv_collection", "stage_type": "data_prep", "config": {"timeframes": ["1m", "5m", "15m", "1h", "4h", "1d"]}},
                {"name": "indicator_calculation", "stage_type": "feature_eng", "config": {"indicators": 50}},
                {"name": "pattern_detection", "stage_type": "feature_eng", "config": {"patterns": ["head_shoulders", "double_top"]}},
                {"name": "model_training", "stage_type": "training", "config": {"model": "lstm_attention", "sequence_length": 100}},
                {"name": "backtesting", "stage_type": "evaluation", "config": {"period": "1Y"}},
                {"name": "deployment", "stage_type": "deployment", "config": {"ab_test": True}}
            ]
        }
    }
    
    async def create_pipeline(
        self,
        db: AsyncSession,
        name: str,
        agent_type: str,
        stages: List[Dict[str, Any]],
        description: Optional[str] = None,
        schedule: Optional[str] = None,
        config: Optional[Dict[str, Any]] = None,
        notifications: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Create a new training pipeline."""
        # Validate stages
        if not stages:
            raise ValueError("Pipeline must have at least one stage")
        
        # Validate stage dependencies
        stage_names = {s["name"] for s in stages}
        for stage in stages:
            for dep in stage.get("dependencies", []):
                if dep not in stage_names:
                    raise ValueError(f"Stage {stage['name']} depends on non-existent stage {dep}")
        
        pipeline = Pipeline(
            id=uuid4(),
            name=name,
            description=description,
            agent_type=agent_type,
            stages=stages,
            schedule=schedule,
            config=config or {},
            notifications=notifications,
            is_active=True,
            version=1,
            total_runs=0,
            successful_runs=0,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        db.add(pipeline)
        await db.commit()
        await db.refresh(pipeline)
        
        logger.info(f"Created pipeline {pipeline.id}: {name}")
        
        return self._pipeline_to_dict(pipeline)
    
    async def get_pipeline(self, db: AsyncSession, pipeline_id: UUID) -> Optional[Dict[str, Any]]:
        """Get pipeline by ID."""
        result = await db.execute(
            select(Pipeline).where(Pipeline.id == pipeline_id)
        )
        pipeline = result.scalar_one_or_none()
        
        if not pipeline:
            return None
        
        return self._pipeline_to_dict(pipeline)
    
    async def list_pipelines(
        self,
        db: AsyncSession,
        agent_type: Optional[str] = None,
        is_active: Optional[bool] = None,
        skip: int = 0,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """List pipelines with filters."""
        query = select(Pipeline)
        
        if agent_type:
            query = query.where(Pipeline.agent_type == agent_type)
        if is_active is not None:
            query = query.where(Pipeline.is_active == is_active)
        
        query = query.order_by(Pipeline.created_at.desc()).offset(skip).limit(limit)
        
        result = await db.execute(query)
        pipelines = result.scalars().all()
        
        return [self._pipeline_to_dict(p) for p in pipelines]
    
    async def update_pipeline(
        self,
        db: AsyncSession,
        pipeline_id: UUID,
        **kwargs
    ) -> Optional[Dict[str, Any]]:
        """Update a pipeline."""
        result = await db.execute(
            select(Pipeline).where(Pipeline.id == pipeline_id)
        )
        pipeline = result.scalar_one_or_none()
        
        if not pipeline:
            return None
        
        # Update fields
        for key, value in kwargs.items():
            if hasattr(pipeline, key) and value is not None:
                setattr(pipeline, key, value)
        
        # Increment version if stages changed
        if "stages" in kwargs:
            pipeline.version += 1
        
        pipeline.updated_at = datetime.utcnow()
        
        await db.commit()
        await db.refresh(pipeline)
        
        return self._pipeline_to_dict(pipeline)
    
    async def delete_pipeline(self, db: AsyncSession, pipeline_id: UUID) -> bool:
        """Delete a pipeline."""
        result = await db.execute(
            delete(Pipeline).where(Pipeline.id == pipeline_id)
        )
        await db.commit()
        return result.rowcount > 0
    
    async def create_run(
        self,
        db: AsyncSession,
        pipeline_id: UUID,
        parameters: Optional[Dict[str, Any]] = None,
        trigger_type: str = "manual",
        priority: int = 5
    ) -> Dict[str, Any]:
        """Create a new pipeline run."""
        # Get pipeline
        pipeline = await self.get_pipeline(db, pipeline_id)
        if not pipeline:
            raise ValueError(f"Pipeline {pipeline_id} not found")
        
        # Create run
        run = PipelineRun(
            id=uuid4(),
            pipeline_id=pipeline_id,
            status="pending",
            trigger_type=trigger_type,
            parameters=parameters or {},
            stages_completed=0,
            total_stages=len(pipeline["stages"]),
            progress_percent=0.0,
            metrics={},
            artifacts=[],
            priority=priority,
            created_at=datetime.utcnow()
        )
        
        db.add(run)
        
        # Create stage runs
        for i, stage in enumerate(pipeline["stages"]):
            stage_run = PipelineStageRun(
                id=uuid4(),
                run_id=run.id,
                stage_name=stage["name"],
                stage_type=stage["stage_type"],
                stage_order=i,
                status="pending",
                config=stage.get("config", {}),
                input_artifacts=[],
                output_artifacts=[],
                metrics={},
                created_at=datetime.utcnow()
            )
            db.add(stage_run)
        
        await db.commit()
        await db.refresh(run)
        
        logger.info(f"Created pipeline run {run.id} for pipeline {pipeline_id}")
        
        return self._run_to_dict(run, pipeline["name"])
    
    async def execute_run(self, db: AsyncSession, run_id: UUID):
        """Execute a pipeline run."""
        try:
            # Get run
            result = await db.execute(
                select(PipelineRun).where(PipelineRun.id == run_id)
            )
            run = result.scalar_one_or_none()
            
            if not run:
                logger.error(f"Run {run_id} not found")
                return
            
            # Update status
            run.status = "running"
            run.started_at = datetime.utcnow()
            await db.commit()
            
            # Get stages
            result = await db.execute(
                select(PipelineStageRun)
                .where(PipelineStageRun.run_id == run_id)
                .order_by(PipelineStageRun.stage_order)
            )
            stages = result.scalars().all()
            
            # Execute stages sequentially
            for i, stage in enumerate(stages):
                try:
                    # Update stage status
                    stage.status = "running"
                    stage.started_at = datetime.utcnow()
                    await db.commit()
                    
                    # Execute stage (simulated)
                    await self._execute_stage(stage, run)
                    
                    # Update stage completion
                    stage.status = "completed"
                    stage.completed_at = datetime.utcnow()
                    stage.duration_seconds = (stage.completed_at - stage.started_at).total_seconds()
                    
                    # Update run progress
                    run.stages_completed = i + 1
                    run.progress_percent = ((i + 1) / len(stages)) * 100
                    await db.commit()
                    
                except Exception as e:
                    logger.error(f"Stage {stage.stage_name} failed: {e}")
                    stage.status = "failed"
                    stage.error_message = str(e)
                    stage.completed_at = datetime.utcnow()
                    run.status = "failed"
                    run.error_message = f"Stage {stage.stage_name} failed: {e}"
                    run.completed_at = datetime.utcnow()
                    await db.commit()
                    return
            
            # Mark run as completed
            run.status = "completed"
            run.completed_at = datetime.utcnow()
            run.duration_seconds = (run.completed_at - run.started_at).total_seconds()
            
            # Update pipeline stats
            result = await db.execute(
                select(Pipeline).where(Pipeline.id == run.pipeline_id)
            )
            pipeline = result.scalar_one()
            pipeline.total_runs += 1
            pipeline.successful_runs += 1
            pipeline.last_run_at = datetime.utcnow()
            
            await db.commit()
            logger.info(f"Pipeline run {run_id} completed successfully")
            
        except Exception as e:
            logger.error(f"Pipeline run {run_id} failed: {e}")
            # Update run status
            result = await db.execute(
                select(PipelineRun).where(PipelineRun.id == run_id)
            )
            run = result.scalar_one_or_none()
            if run:
                run.status = "failed"
                run.error_message = str(e)
                run.completed_at = datetime.utcnow()
                await db.commit()
    
    async def _execute_stage(self, stage: PipelineStageRun, run: PipelineRun):
        """Execute a single pipeline stage."""
        stage_type = stage.stage_type
        
        # Simulate stage execution based on type
        if stage_type == "data_prep":
            await asyncio.sleep(2)  # Simulate data preparation
            stage.metrics = {"rows_processed": 10000, "duration_ms": 2000}
            
        elif stage_type == "feature_eng":
            await asyncio.sleep(3)  # Simulate feature engineering
            stage.metrics = {"features_created": 50, "duration_ms": 3000}
            
        elif stage_type == "training":
            await asyncio.sleep(5)  # Simulate training
            stage.metrics = {
                "epochs": 10,
                "final_loss": 0.05,
                "best_accuracy": 0.92,
                "duration_ms": 5000
            }
            
        elif stage_type == "evaluation":
            await asyncio.sleep(2)  # Simulate evaluation
            stage.metrics = {
                "accuracy": 0.91,
                "precision": 0.89,
                "recall": 0.93,
                "f1": 0.91,
                "duration_ms": 2000
            }
            
        elif stage_type == "deployment":
            await asyncio.sleep(1)  # Simulate deployment
            stage.metrics = {"deployment_time_ms": 1000, "endpoint_ready": True}
        
        # Update run metrics
        run.metrics[stage.stage_name] = stage.metrics
    
    async def get_run(self, db: AsyncSession, run_id: UUID) -> Optional[Dict[str, Any]]:
        """Get pipeline run by ID."""
        result = await db.execute(
            select(PipelineRun).where(PipelineRun.id == run_id)
        )
        run = result.scalar_one_or_none()
        
        if not run:
            return None
        
        # Get pipeline name
        result = await db.execute(
            select(Pipeline.name).where(Pipeline.id == run.pipeline_id)
        )
        pipeline_name = result.scalar_one_or_none() or "Unknown"
        
        return self._run_to_dict(run, pipeline_name)
    
    async def list_runs(
        self,
        db: AsyncSession,
        pipeline_id: UUID,
        status: Optional[str] = None,
        skip: int = 0,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """List runs for a pipeline."""
        query = select(PipelineRun).where(PipelineRun.pipeline_id == pipeline_id)
        
        if status:
            query = query.where(PipelineRun.status == status)
        
        query = query.order_by(PipelineRun.created_at.desc()).offset(skip).limit(limit)
        
        result = await db.execute(query)
        runs = result.scalars().all()
        
        # Get pipeline name
        result = await db.execute(
            select(Pipeline.name).where(Pipeline.id == pipeline_id)
        )
        pipeline_name = result.scalar_one_or_none() or "Unknown"
        
        return [self._run_to_dict(r, pipeline_name) for r in runs]
    
    async def get_run_stages(self, db: AsyncSession, run_id: UUID) -> List[Dict[str, Any]]:
        """Get stages for a pipeline run."""
        result = await db.execute(
            select(PipelineStageRun)
            .where(PipelineStageRun.run_id == run_id)
            .order_by(PipelineStageRun.stage_order)
        )
        stages = result.scalars().all()
        
        return [
            {
                "id": s.id,
                "stage_name": s.stage_name,
                "stage_type": s.stage_type,
                "status": s.status,
                "started_at": s.started_at,
                "completed_at": s.completed_at,
                "duration_seconds": s.duration_seconds,
                "input_artifacts": s.input_artifacts,
                "output_artifacts": s.output_artifacts,
                "metrics": s.metrics,
                "logs_url": s.logs_url,
                "error_message": s.error_message
            }
            for s in stages
        ]
    
    async def cancel_run(self, db: AsyncSession, run_id: UUID) -> Optional[Dict[str, Any]]:
        """Cancel a running pipeline."""
        result = await db.execute(
            select(PipelineRun).where(PipelineRun.id == run_id)
        )
        run = result.scalar_one_or_none()
        
        if not run:
            return None
        
        if run.status not in ["pending", "running"]:
            raise ValueError(f"Cannot cancel run with status {run.status}")
        
        run.status = "cancelled"
        run.completed_at = datetime.utcnow()
        
        await db.commit()
        await db.refresh(run)
        
        # Get pipeline name
        result = await db.execute(
            select(Pipeline.name).where(Pipeline.id == run.pipeline_id)
        )
        pipeline_name = result.scalar_one_or_none() or "Unknown"
        
        return self._run_to_dict(run, pipeline_name)
    
    async def retry_run(self, db: AsyncSession, run_id: UUID) -> Optional[Dict[str, Any]]:
        """Retry a failed run."""
        result = await db.execute(
            select(PipelineRun).where(PipelineRun.id == run_id)
        )
        run = result.scalar_one_or_none()
        
        if not run:
            return None
        
        if run.status != "failed":
            raise ValueError("Can only retry failed runs")
        
        # Create new run with same parameters
        return await self.create_run(
            db=db,
            pipeline_id=run.pipeline_id,
            parameters=run.parameters,
            trigger_type="retry"
        )
    
    async def create_from_template(
        self,
        db: AsyncSession,
        template_name: str,
        name: str,
        description: Optional[str] = None
    ) -> Dict[str, Any]:
        """Create pipeline from template."""
        if template_name not in self.TEMPLATES:
            raise ValueError(f"Unknown template: {template_name}")
        
        template = self.TEMPLATES[template_name]
        
        return await self.create_pipeline(
            db=db,
            name=name,
            description=description or template["description"],
            agent_type=template["agent_type"],
            stages=template["stages"]
        )
    
    async def get_analytics(
        self,
        db: AsyncSession,
        pipeline_id: UUID,
        days: int = 30
    ) -> Optional[Dict[str, Any]]:
        """Get analytics for a pipeline."""
        pipeline = await self.get_pipeline(db, pipeline_id)
        if not pipeline:
            return None
        
        since = datetime.utcnow() - timedelta(days=days)
        
        # Get run statistics
        result = await db.execute(
            select(
                func.count(PipelineRun.id).label("total_runs"),
                func.count(PipelineRun.id).filter(PipelineRun.status == "completed").label("successful"),
                func.count(PipelineRun.id).filter(PipelineRun.status == "failed").label("failed"),
                func.avg(PipelineRun.duration_seconds).label("avg_duration")
            )
            .where(
                and_(
                    PipelineRun.pipeline_id == pipeline_id,
                    PipelineRun.created_at >= since
                )
            )
        )
        stats = result.one()
        
        return {
            "pipeline_id": str(pipeline_id),
            "period_days": days,
            "total_runs": stats.total_runs or 0,
            "successful_runs": stats.successful or 0,
            "failed_runs": stats.failed or 0,
            "success_rate": (stats.successful / stats.total_runs * 100) if stats.total_runs else 0,
            "avg_duration_seconds": float(stats.avg_duration) if stats.avg_duration else None
        }
    
    async def get_overview_analytics(self, db: AsyncSession) -> Dict[str, Any]:
        """Get overview analytics for all pipelines."""
        # Total pipelines
        result = await db.execute(select(func.count(Pipeline.id)))
        total_pipelines = result.scalar()
        
        # Active pipelines
        result = await db.execute(
            select(func.count(Pipeline.id)).where(Pipeline.is_active == True)
        )
        active_pipelines = result.scalar()
        
        # Runs in last 24h
        since = datetime.utcnow() - timedelta(hours=24)
        result = await db.execute(
            select(func.count(PipelineRun.id)).where(PipelineRun.created_at >= since)
        )
        runs_24h = result.scalar()
        
        # Currently running
        result = await db.execute(
            select(func.count(PipelineRun.id)).where(PipelineRun.status == "running")
        )
        running = result.scalar()
        
        return {
            "total_pipelines": total_pipelines,
            "active_pipelines": active_pipelines,
            "runs_last_24h": runs_24h,
            "currently_running": running
        }
    
    def _pipeline_to_dict(self, pipeline: Pipeline) -> Dict[str, Any]:
        """Convert pipeline model to dict."""
        return {
            "id": pipeline.id,
            "name": pipeline.name,
            "description": pipeline.description,
            "agent_type": pipeline.agent_type,
            "stages": pipeline.stages,
            "schedule": pipeline.schedule,
            "config": pipeline.config,
            "is_active": pipeline.is_active,
            "version": pipeline.version,
            "total_runs": pipeline.total_runs,
            "successful_runs": pipeline.successful_runs,
            "avg_duration_seconds": pipeline.avg_duration_seconds,
            "last_run_at": pipeline.last_run_at,
            "created_at": pipeline.created_at,
            "updated_at": pipeline.updated_at
        }
    
    def _run_to_dict(self, run: PipelineRun, pipeline_name: str) -> Dict[str, Any]:
        """Convert run model to dict."""
        return {
            "id": run.id,
            "pipeline_id": run.pipeline_id,
            "pipeline_name": pipeline_name,
            "status": run.status,
            "trigger_type": run.trigger_type,
            "parameters": run.parameters,
            "stages_completed": run.stages_completed,
            "total_stages": run.total_stages,
            "current_stage": run.current_stage,
            "progress_percent": run.progress_percent,
            "started_at": run.started_at,
            "completed_at": run.completed_at,
            "duration_seconds": run.duration_seconds,
            "error_message": run.error_message,
            "metrics": run.metrics,
            "artifacts": run.artifacts,
            "created_at": run.created_at
        }


# Singleton instance
pipeline_service = PipelineService()
