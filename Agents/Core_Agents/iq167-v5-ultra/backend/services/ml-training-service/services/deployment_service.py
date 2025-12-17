"""
IQ-167 V5.0 ULTRA - Deployment Service
Manages model deployments, scaling, and A/B testing.
"""

import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID, uuid4
import math

from sqlalchemy import select, update, and_, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from models import (
    Deployment, DeploymentStatus, ModelVersion, ModelStage,
    ABTest, ABTestStatus, ABTestMetric
)
from redis_client import redis_manager

logger = logging.getLogger(__name__)


class DeploymentService:
    """Service for model deployment operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ============================================================
    # Deployment Management
    # ============================================================
    
    async def create_deployment(
        self,
        name: str,
        model_version_id: UUID,
        replicas: int = None,
        cpu_limit: float = None,
        memory_limit_gb: float = None,
        gpu_count: int = 0,
        autoscale_enabled: bool = True,
        min_replicas: int = None,
        max_replicas: int = None,
        autoscale_target: int = None,
        environment: Dict[str, str] = None,
        tags: List[str] = None,
        metadata: Dict[str, Any] = None,
        owner_id: UUID = None
    ) -> Deployment:
        """Create a new deployment."""
        # Check for existing deployment with same name
        existing = await self.get_deployment_by_name(name)
        if existing:
            raise ValueError(f"Deployment '{name}' already exists")
        
        # Verify model version exists
        version = await self.db.execute(
            select(ModelVersion).where(ModelVersion.id == model_version_id)
        )
        if not version.scalar_one_or_none():
            raise ValueError(f"Model version {model_version_id} not found")
        
        deployment = Deployment(
            id=uuid4(),
            name=name,
            model_version_id=model_version_id,
            status=DeploymentStatus.PENDING,
            replicas=replicas or settings.DEFAULT_REPLICAS,
            min_replicas=min_replicas or settings.AUTOSCALE_MIN_REPLICAS,
            max_replicas=max_replicas or settings.AUTOSCALE_MAX_REPLICAS,
            cpu_request=cpu_limit * 0.5 if cpu_limit else 0.25,
            cpu_limit=cpu_limit or 1.0,
            memory_request_gb=memory_limit_gb * 0.5 if memory_limit_gb else 0.5,
            memory_limit_gb=memory_limit_gb or 2.0,
            gpu_count=gpu_count,
            autoscale_enabled=autoscale_enabled,
            autoscale_target=autoscale_target or settings.AUTOSCALE_TARGET_CPU,
            environment=environment or {},
            tags=tags or [],
            metadata=metadata or {},
            owner_id=owner_id,
            created_at=datetime.utcnow()
        )
        
        self.db.add(deployment)
        await self.db.flush()
        
        logger.info(f"Created deployment: {deployment.id} - {name}")
        return deployment
    
    async def get_deployment(self, deployment_id: UUID) -> Optional[Deployment]:
        """Get deployment by ID."""
        result = await self.db.execute(
            select(Deployment).where(Deployment.id == deployment_id)
        )
        return result.scalar_one_or_none()
    
    async def get_deployment_by_name(self, name: str) -> Optional[Deployment]:
        """Get deployment by name."""
        result = await self.db.execute(
            select(Deployment).where(Deployment.name == name)
        )
        return result.scalar_one_or_none()
    
    async def list_deployments(
        self,
        status: DeploymentStatus = None,
        model_version_id: UUID = None,
        owner_id: UUID = None,
        tags: List[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> Tuple[List[Deployment], int]:
        """List deployments with filters."""
        query = select(Deployment)
        count_query = select(func.count(Deployment.id))
        
        if status:
            query = query.where(Deployment.status == status)
            count_query = count_query.where(Deployment.status == status)
        
        if model_version_id:
            query = query.where(Deployment.model_version_id == model_version_id)
            count_query = count_query.where(Deployment.model_version_id == model_version_id)
        
        if owner_id:
            query = query.where(Deployment.owner_id == owner_id)
            count_query = count_query.where(Deployment.owner_id == owner_id)
        
        if tags:
            query = query.where(Deployment.tags.overlap(tags))
            count_query = count_query.where(Deployment.tags.overlap(tags))
        
        total_result = await self.db.execute(count_query)
        total = total_result.scalar()
        
        query = query.order_by(Deployment.created_at.desc())
        query = query.limit(limit).offset(offset)
        
        result = await self.db.execute(query)
        deployments = result.scalars().all()
        
        return list(deployments), total
    
    async def update_deployment_status(
        self,
        deployment_id: UUID,
        status: DeploymentStatus,
        error_message: str = None,
        endpoint_url: str = None
    ) -> Deployment:
        """Update deployment status."""
        deployment = await self.get_deployment(deployment_id)
        if not deployment:
            raise ValueError(f"Deployment {deployment_id} not found")
        
        deployment.status = status
        
        if error_message:
            deployment.error_message = error_message
        if endpoint_url:
            deployment.endpoint_url = endpoint_url
        
        if status == DeploymentStatus.RUNNING:
            deployment.deployed_at = datetime.utcnow()
        
        deployment.updated_at = datetime.utcnow()
        await self.db.flush()
        
        logger.info(f"Updated deployment {deployment_id} status to {status}")
        return deployment
    
    async def scale_deployment(
        self,
        deployment_id: UUID,
        replicas: int
    ) -> Deployment:
        """Scale deployment to specific replica count."""
        deployment = await self.get_deployment(deployment_id)
        if not deployment:
            raise ValueError(f"Deployment {deployment_id} not found")
        
        if deployment.status != DeploymentStatus.RUNNING:
            raise ValueError("Can only scale running deployments")
        
        # Enforce limits
        replicas = max(deployment.min_replicas, min(replicas, deployment.max_replicas))
        
        deployment.replicas = replicas
        deployment.status = DeploymentStatus.SCALING
        deployment.updated_at = datetime.utcnow()
        
        await self.db.flush()
        
        logger.info(f"Scaling deployment {deployment_id} to {replicas} replicas")
        return deployment
    
    async def stop_deployment(
        self,
        deployment_id: UUID
    ) -> Deployment:
        """Stop a running deployment."""
        deployment = await self.get_deployment(deployment_id)
        if not deployment:
            raise ValueError(f"Deployment {deployment_id} not found")
        
        deployment.status = DeploymentStatus.STOPPED
        deployment.updated_at = datetime.utcnow()
        
        await self.db.flush()
        
        logger.info(f"Stopped deployment: {deployment_id}")
        return deployment
    
    async def delete_deployment(self, deployment_id: UUID):
        """Delete a deployment."""
        deployment = await self.get_deployment(deployment_id)
        if not deployment:
            raise ValueError(f"Deployment {deployment_id} not found")
        
        if deployment.status == DeploymentStatus.RUNNING:
            raise ValueError("Cannot delete running deployment, stop it first")
        
        await self.db.delete(deployment)
        await self.db.flush()
        
        logger.info(f"Deleted deployment: {deployment_id}")
    
    # ============================================================
    # Traffic Management
    # ============================================================
    
    async def update_traffic(
        self,
        deployment_id: UUID,
        traffic_percent: int
    ) -> Deployment:
        """Update traffic percentage for deployment."""
        deployment = await self.get_deployment(deployment_id)
        if not deployment:
            raise ValueError(f"Deployment {deployment_id} not found")
        
        if traffic_percent < 0 or traffic_percent > 100:
            raise ValueError("Traffic percent must be between 0 and 100")
        
        deployment.traffic_percent = traffic_percent
        deployment.updated_at = datetime.utcnow()
        
        await self.db.flush()
        
        return deployment
    
    # ============================================================
    # A/B Testing
    # ============================================================
    
    async def create_ab_test(
        self,
        name: str,
        control_deployment_id: UUID,
        treatment_deployment_id: UUID,
        primary_metric: str,
        treatment_traffic_percent: int = 50,
        secondary_metrics: List[str] = None,
        min_sample_size: int = None,
        confidence_level: float = None,
        minimum_detectable_effect: float = None,
        max_duration_days: int = None,
        description: str = None,
        owner_id: UUID = None
    ) -> ABTest:
        """Create a new A/B test."""
        # Verify deployments exist and are running
        control = await self.get_deployment(control_deployment_id)
        treatment = await self.get_deployment(treatment_deployment_id)
        
        if not control or not treatment:
            raise ValueError("Control and treatment deployments must exist")
        
        if control.status != DeploymentStatus.RUNNING or treatment.status != DeploymentStatus.RUNNING:
            raise ValueError("Both deployments must be running")
        
        ab_test = ABTest(
            id=uuid4(),
            name=name,
            description=description,
            status=ABTestStatus.DRAFT,
            control_deployment_id=control_deployment_id,
            treatment_deployment_id=treatment_deployment_id,
            treatment_traffic_percent=treatment_traffic_percent,
            primary_metric=primary_metric,
            secondary_metrics=secondary_metrics or [],
            min_sample_size=min_sample_size or settings.AB_TEST_MIN_SAMPLE_SIZE,
            confidence_level=confidence_level or settings.AB_TEST_CONFIDENCE_LEVEL,
            minimum_detectable_effect=minimum_detectable_effect or 0.05,
            max_duration_days=max_duration_days or settings.AB_TEST_MAX_DURATION_DAYS,
            owner_id=owner_id,
            created_at=datetime.utcnow()
        )
        
        self.db.add(ab_test)
        await self.db.flush()
        
        logger.info(f"Created A/B test: {ab_test.id} - {name}")
        return ab_test
    
    async def get_ab_test(self, ab_test_id: UUID) -> Optional[ABTest]:
        """Get A/B test by ID."""
        result = await self.db.execute(
            select(ABTest).where(ABTest.id == ab_test_id)
        )
        return result.scalar_one_or_none()
    
    async def list_ab_tests(
        self,
        status: ABTestStatus = None,
        owner_id: UUID = None,
        limit: int = 50,
        offset: int = 0
    ) -> Tuple[List[ABTest], int]:
        """List A/B tests."""
        query = select(ABTest)
        count_query = select(func.count(ABTest.id))
        
        if status:
            query = query.where(ABTest.status == status)
            count_query = count_query.where(ABTest.status == status)
        
        if owner_id:
            query = query.where(ABTest.owner_id == owner_id)
            count_query = count_query.where(ABTest.owner_id == owner_id)
        
        total_result = await self.db.execute(count_query)
        total = total_result.scalar()
        
        query = query.order_by(ABTest.created_at.desc())
        query = query.limit(limit).offset(offset)
        
        result = await self.db.execute(query)
        tests = result.scalars().all()
        
        return list(tests), total
    
    async def start_ab_test(self, ab_test_id: UUID) -> ABTest:
        """Start an A/B test."""
        ab_test = await self.get_ab_test(ab_test_id)
        if not ab_test:
            raise ValueError(f"A/B test {ab_test_id} not found")
        
        if ab_test.status != ABTestStatus.DRAFT:
            raise ValueError("Can only start tests in draft status")
        
        ab_test.status = ABTestStatus.RUNNING
        ab_test.started_at = datetime.utcnow()
        
        # Update traffic split
        control = await self.get_deployment(ab_test.control_deployment_id)
        treatment = await self.get_deployment(ab_test.treatment_deployment_id)
        
        if control:
            control.traffic_percent = 100 - ab_test.treatment_traffic_percent
        if treatment:
            treatment.traffic_percent = ab_test.treatment_traffic_percent
        
        await self.db.flush()
        
        logger.info(f"Started A/B test: {ab_test_id}")
        return ab_test
    
    async def record_ab_metric(
        self,
        ab_test_id: UUID,
        variant: str,  # "control" or "treatment"
        metric_name: str,
        metric_value: float,
        request_id: UUID = None,
        user_id: UUID = None
    ):
        """Record a metric for A/B test."""
        ab_test = await self.get_ab_test(ab_test_id)
        if not ab_test or ab_test.status != ABTestStatus.RUNNING:
            return
        
        metric = ABTestMetric(
            id=uuid4(),
            ab_test_id=ab_test_id,
            variant=variant,
            metric_name=metric_name,
            metric_value=metric_value,
            request_id=request_id,
            user_id=user_id,
            recorded_at=datetime.utcnow()
        )
        
        self.db.add(metric)
        await self.db.flush()
    
    async def analyze_ab_test(self, ab_test_id: UUID) -> Dict[str, Any]:
        """Analyze A/B test results."""
        ab_test = await self.get_ab_test(ab_test_id)
        if not ab_test:
            raise ValueError(f"A/B test {ab_test_id} not found")
        
        # Get metrics for primary metric
        control_metrics = await self.db.execute(
            select(ABTestMetric.metric_value)
            .where(and_(
                ABTestMetric.ab_test_id == ab_test_id,
                ABTestMetric.variant == "control",
                ABTestMetric.metric_name == ab_test.primary_metric
            ))
        )
        control_values = [row[0] for row in control_metrics]
        
        treatment_metrics = await self.db.execute(
            select(ABTestMetric.metric_value)
            .where(and_(
                ABTestMetric.ab_test_id == ab_test_id,
                ABTestMetric.variant == "treatment",
                ABTestMetric.metric_name == ab_test.primary_metric
            ))
        )
        treatment_values = [row[0] for row in treatment_metrics]
        
        analysis = {
            "ab_test_id": str(ab_test_id),
            "primary_metric": ab_test.primary_metric,
            "control": {
                "sample_size": len(control_values),
                "mean": sum(control_values) / len(control_values) if control_values else 0,
            },
            "treatment": {
                "sample_size": len(treatment_values),
                "mean": sum(treatment_values) / len(treatment_values) if treatment_values else 0,
            },
            "sufficient_sample": (
                len(control_values) >= ab_test.min_sample_size and
                len(treatment_values) >= ab_test.min_sample_size
            )
        }
        
        # Calculate relative lift
        if analysis["control"]["mean"] > 0:
            analysis["relative_lift"] = (
                (analysis["treatment"]["mean"] - analysis["control"]["mean"]) /
                analysis["control"]["mean"]
            )
        else:
            analysis["relative_lift"] = 0
        
        # Simple statistical significance check (z-test approximation)
        if control_values and treatment_values:
            control_mean = analysis["control"]["mean"]
            treatment_mean = analysis["treatment"]["mean"]
            
            # Calculate standard errors
            if len(control_values) > 1:
                control_var = sum((x - control_mean) ** 2 for x in control_values) / (len(control_values) - 1)
                control_se = math.sqrt(control_var / len(control_values))
            else:
                control_se = 0
            
            if len(treatment_values) > 1:
                treatment_var = sum((x - treatment_mean) ** 2 for x in treatment_values) / (len(treatment_values) - 1)
                treatment_se = math.sqrt(treatment_var / len(treatment_values))
            else:
                treatment_se = 0
            
            pooled_se = math.sqrt(control_se ** 2 + treatment_se ** 2) if (control_se or treatment_se) else 1
            z_score = (treatment_mean - control_mean) / pooled_se if pooled_se > 0 else 0
            
            # Approximate p-value (two-tailed)
            # Using normal approximation
            p_value = 2 * (1 - self._normal_cdf(abs(z_score)))
            
            analysis["z_score"] = z_score
            analysis["p_value"] = p_value
            analysis["is_significant"] = p_value < (1 - ab_test.confidence_level)
            
            # Determine winner
            if analysis["is_significant"] and analysis["sufficient_sample"]:
                if treatment_mean > control_mean:
                    analysis["winner"] = "treatment"
                else:
                    analysis["winner"] = "control"
            else:
                analysis["winner"] = "inconclusive"
        else:
            analysis["winner"] = "inconclusive"
        
        return analysis
    
    def _normal_cdf(self, x: float) -> float:
        """Approximate normal CDF using error function."""
        return 0.5 * (1 + math.erf(x / math.sqrt(2)))
    
    async def complete_ab_test(
        self,
        ab_test_id: UUID,
        winner: str = None
    ) -> ABTest:
        """Complete an A/B test."""
        ab_test = await self.get_ab_test(ab_test_id)
        if not ab_test:
            raise ValueError(f"A/B test {ab_test_id} not found")
        
        if ab_test.status != ABTestStatus.RUNNING:
            raise ValueError("Can only complete running tests")
        
        # Analyze results
        analysis = await self.analyze_ab_test(ab_test_id)
        
        ab_test.status = ABTestStatus.COMPLETED
        ab_test.ended_at = datetime.utcnow()
        ab_test.results = analysis
        ab_test.winner = winner or analysis.get("winner", "inconclusive")
        
        # Restore traffic
        control = await self.get_deployment(ab_test.control_deployment_id)
        treatment = await self.get_deployment(ab_test.treatment_deployment_id)
        
        if ab_test.winner == "treatment" and treatment:
            treatment.traffic_percent = 100
            if control:
                control.traffic_percent = 0
        elif control:
            control.traffic_percent = 100
            if treatment:
                treatment.traffic_percent = 0
        
        await self.db.flush()
        
        logger.info(f"Completed A/B test: {ab_test_id}, winner: {ab_test.winner}")
        return ab_test
    
    async def cancel_ab_test(self, ab_test_id: UUID) -> ABTest:
        """Cancel an A/B test."""
        ab_test = await self.get_ab_test(ab_test_id)
        if not ab_test:
            raise ValueError(f"A/B test {ab_test_id} not found")
        
        ab_test.status = ABTestStatus.CANCELLED
        ab_test.ended_at = datetime.utcnow()
        
        # Restore traffic to control
        control = await self.get_deployment(ab_test.control_deployment_id)
        treatment = await self.get_deployment(ab_test.treatment_deployment_id)
        
        if control:
            control.traffic_percent = 100
        if treatment:
            treatment.traffic_percent = 0
        
        await self.db.flush()
        
        logger.info(f"Cancelled A/B test: {ab_test_id}")
        return ab_test


# Global instance helper
deployment_service: DeploymentService = None


def get_deployment_service(db: AsyncSession) -> DeploymentService:
    """Get deployment service instance."""
    return DeploymentService(db)
