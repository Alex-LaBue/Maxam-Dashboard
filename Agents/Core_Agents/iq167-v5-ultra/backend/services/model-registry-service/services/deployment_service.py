"""
IQ-167 V5.0 ULTRA - Model Registry Service
Deployment Service - Model deployment management business logic.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func

from models import Model, ModelVersion, ModelDeployment
from config import settings


class DeploymentService:
    """Service for model deployment operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create_deployment(
        self,
        version_id: UUID,
        name: str,
        target: str = "kubernetes",
        environment: str = "staging",
        replicas: int = 2,
        resources: Dict[str, Any] = None,
        scaling: Optional[Dict[str, Any]] = None,
        serving_protocol: str = "rest",
        batch_size: int = 32,
        timeout_ms: int = 5000,
        config: Dict[str, Any] = None,
        labels: Dict[str, str] = None,
        description: Optional[str] = None
    ) -> ModelDeployment:
        """Create a new deployment."""
        # Validate target
        if target not in settings.DEPLOYMENT_TARGETS:
            raise ValueError(f"Invalid target: {target}")
        
        # Validate protocol
        if serving_protocol not in settings.SERVING_PROTOCOLS:
            raise ValueError(f"Invalid protocol: {serving_protocol}")
        
        # Get version
        version_result = await self.db.execute(
            select(ModelVersion).where(ModelVersion.id == version_id)
        )
        version = version_result.scalar_one_or_none()
        
        if not version:
            raise ValueError("Version not found")
        
        if environment == "production" and version.stage != "production":
            raise ValueError("Only production-stage versions can be deployed to production")
        
        # Check deployment limit
        count_result = await self.db.execute(
            select(func.count(ModelDeployment.id))
            .where(ModelDeployment.version_id == version_id)
        )
        current_count = count_result.scalar()
        
        if current_count >= settings.MAX_DEPLOYMENTS_PER_MODEL:
            raise ValueError(f"Maximum deployments ({settings.MAX_DEPLOYMENTS_PER_MODEL}) reached")
        
        # Check name uniqueness
        existing = await self.db.execute(
            select(ModelDeployment).where(ModelDeployment.name == name)
        )
        if existing.scalar_one_or_none():
            raise ValueError(f"Deployment '{name}' already exists")
        
        deployment = ModelDeployment(
            id=uuid4(),
            version_id=version_id,
            model_id=version.model_id,
            name=name,
            description=description,
            target=target,
            environment=environment,
            status="pending",
            replicas=replicas,
            ready_replicas=0,
            resources=resources or {},
            scaling=scaling,
            serving_protocol=serving_protocol,
            batch_size=batch_size,
            timeout_ms=timeout_ms,
            config=config or {},
            labels=labels or {},
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        self.db.add(deployment)
        await self.db.commit()
        await self.db.refresh(deployment)
        
        return deployment
    
    async def get_deployment(self, deployment_id: UUID) -> Optional[ModelDeployment]:
        """Get deployment by ID."""
        result = await self.db.execute(
            select(ModelDeployment).where(ModelDeployment.id == deployment_id)
        )
        return result.scalar_one_or_none()
    
    async def list_deployments(
        self,
        model_id: Optional[UUID] = None,
        version_id: Optional[UUID] = None,
        target: Optional[str] = None,
        environment: Optional[str] = None,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 50
    ) -> List[ModelDeployment]:
        """List deployments with filters."""
        query = select(ModelDeployment)
        
        if model_id:
            query = query.where(ModelDeployment.model_id == model_id)
        if version_id:
            query = query.where(ModelDeployment.version_id == version_id)
        if target:
            query = query.where(ModelDeployment.target == target)
        if environment:
            query = query.where(ModelDeployment.environment == environment)
        if status:
            query = query.where(ModelDeployment.status == status)
        
        query = query.order_by(ModelDeployment.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
    
    async def deploy(self, deployment_id: UUID) -> Optional[ModelDeployment]:
        """Deploy the model."""
        deployment = await self.get_deployment(deployment_id)
        if not deployment:
            return None
        
        if deployment.status not in ["pending", "stopped", "failed"]:
            raise ValueError(f"Cannot deploy from status: {deployment.status}")
        
        deployment.status = "deploying"
        deployment.updated_at = datetime.utcnow()
        
        await self.db.commit()
        
        # In production: trigger actual deployment
        
        # Simulate completion
        deployment.status = "running"
        deployment.ready_replicas = deployment.replicas
        deployment.deployed_at = datetime.utcnow()
        deployment.endpoint_url = f"http://{deployment.name}.models.svc.cluster.local"
        deployment.updated_at = datetime.utcnow()
        
        await self.db.commit()
        await self.db.refresh(deployment)
        
        return deployment
    
    async def stop(self, deployment_id: UUID) -> bool:
        """Stop a deployment."""
        deployment = await self.get_deployment(deployment_id)
        if not deployment:
            return False
        
        if deployment.status != "running":
            raise ValueError("Deployment is not running")
        
        deployment.status = "stopped"
        deployment.ready_replicas = 0
        deployment.updated_at = datetime.utcnow()
        
        await self.db.commit()
        return True
    
    async def scale(self, deployment_id: UUID, replicas: int) -> bool:
        """Scale deployment replicas."""
        deployment = await self.get_deployment(deployment_id)
        if not deployment:
            return False
        
        deployment.replicas = replicas
        deployment.ready_replicas = replicas if deployment.status == "running" else 0
        deployment.updated_at = datetime.utcnow()
        
        await self.db.commit()
        return True
    
    async def rollout(
        self,
        deployment_id: UUID,
        version_id: UUID,
        strategy: str = "rolling"
    ) -> bool:
        """Rollout to new version."""
        deployment = await self.get_deployment(deployment_id)
        if not deployment:
            return False
        
        # Verify new version
        version_result = await self.db.execute(
            select(ModelVersion).where(ModelVersion.id == version_id)
        )
        version = version_result.scalar_one_or_none()
        
        if not version:
            raise ValueError("Version not found")
        
        deployment.version_id = version_id
        deployment.status = "updating"
        deployment.updated_at = datetime.utcnow()
        
        await self.db.commit()
        
        # Simulate completion
        deployment.status = "running"
        deployment.updated_at = datetime.utcnow()
        
        await self.db.commit()
        return True
    
    async def get_deployment_stats(self) -> Dict[str, Any]:
        """Get deployment statistics."""
        # Count by status
        status_result = await self.db.execute(
            select(ModelDeployment.status, func.count(ModelDeployment.id))
            .group_by(ModelDeployment.status)
        )
        by_status = dict(status_result.all())
        
        # Count by target
        target_result = await self.db.execute(
            select(ModelDeployment.target, func.count(ModelDeployment.id))
            .group_by(ModelDeployment.target)
        )
        by_target = dict(target_result.all())
        
        return {
            "total_deployments": sum(by_status.values()),
            "by_status": by_status,
            "by_target": by_target
        }
