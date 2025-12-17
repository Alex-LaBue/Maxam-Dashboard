"""
IQ-167 V5.0 ULTRA - Model Registry Service
Service Layer Tests.
"""

import pytest
from uuid import uuid4
from sqlalchemy.ext.asyncio import AsyncSession

from services.model_service import ModelService
from services.version_service import VersionService
from services.deployment_service import DeploymentService
from services.artifact_service import ArtifactService


class TestModelService:
    """Test ModelService."""
    
    @pytest.mark.asyncio
    async def test_create_model(self, db_session: AsyncSession, sample_model_data):
        """Test creating a model."""
        service = ModelService(db_session)
        
        model = await service.create_model(**sample_model_data)
        
        assert model is not None
        assert model.name == sample_model_data["name"]
        assert model.framework == "pytorch"
        assert model.is_active is True
    
    @pytest.mark.asyncio
    async def test_get_model(self, db_session: AsyncSession, sample_model_data):
        """Test getting a model."""
        service = ModelService(db_session)
        
        created = await service.create_model(**sample_model_data)
        model = await service.get_model(created.id)
        
        assert model is not None
        assert model.id == created.id
    
    @pytest.mark.asyncio
    async def test_get_model_by_name(self, db_session: AsyncSession, sample_model_data):
        """Test getting model by name."""
        service = ModelService(db_session)
        
        created = await service.create_model(**sample_model_data)
        model = await service.get_model_by_name(created.name)
        
        assert model is not None
        assert model.name == created.name
    
    @pytest.mark.asyncio
    async def test_list_models(self, db_session: AsyncSession, sample_model_data):
        """Test listing models."""
        service = ModelService(db_session)
        
        await service.create_model(**sample_model_data)
        models = await service.list_models()
        
        assert len(models) >= 1
    
    @pytest.mark.asyncio
    async def test_update_model(self, db_session: AsyncSession, sample_model_data):
        """Test updating a model."""
        service = ModelService(db_session)
        
        created = await service.create_model(**sample_model_data)
        updated = await service.update_model(created.id, description="Updated description")
        
        assert updated is not None
        assert updated.description == "Updated description"
    
    @pytest.mark.asyncio
    async def test_archive_model(self, db_session: AsyncSession, sample_model_data):
        """Test archiving a model."""
        service = ModelService(db_session)
        
        created = await service.create_model(**sample_model_data)
        result = await service.archive_model(created.id)
        
        assert result is True
        
        model = await service.get_model(created.id)
        assert model.is_active is False
    
    @pytest.mark.asyncio
    async def test_restore_model(self, db_session: AsyncSession, sample_model_data):
        """Test restoring a model."""
        service = ModelService(db_session)
        
        created = await service.create_model(**sample_model_data)
        await service.archive_model(created.id)
        result = await service.restore_model(created.id)
        
        assert result is True
        
        model = await service.get_model(created.id)
        assert model.is_active is True
    
    @pytest.mark.asyncio
    async def test_invalid_framework(self, db_session: AsyncSession, sample_model_data):
        """Test invalid framework."""
        service = ModelService(db_session)
        sample_model_data["framework"] = "invalid"
        
        with pytest.raises(ValueError):
            await service.create_model(**sample_model_data)


class TestVersionService:
    """Test VersionService."""
    
    @pytest.mark.asyncio
    async def test_create_version(self, db_session: AsyncSession, sample_model_data, sample_version_data):
        """Test creating a version."""
        model_service = ModelService(db_session)
        version_service = VersionService(db_session)
        
        model = await model_service.create_model(**sample_model_data)
        version = await version_service.create_version(model.id, **sample_version_data)
        
        assert version is not None
        assert version.version == "v1"
        assert version.stage == "development"
    
    @pytest.mark.asyncio
    async def test_get_latest_version(self, db_session: AsyncSession, sample_model_data, sample_version_data):
        """Test getting latest version."""
        model_service = ModelService(db_session)
        version_service = VersionService(db_session)
        
        model = await model_service.create_model(**sample_model_data)
        await version_service.create_version(model.id, **sample_version_data)
        await version_service.create_version(model.id, description="v2")
        
        latest = await version_service.get_latest_version(model.id)
        
        assert latest is not None
        assert latest.version == "v2"
    
    @pytest.mark.asyncio
    async def test_transition_stage(self, db_session: AsyncSession, sample_model_data, sample_version_data):
        """Test stage transition."""
        model_service = ModelService(db_session)
        version_service = VersionService(db_session)
        
        model = await model_service.create_model(**sample_model_data)
        version = await version_service.create_version(model.id, **sample_version_data)
        
        updated = await version_service.transition_stage(version.id, "staging")
        
        assert updated is not None
        assert updated.stage == "staging"


class TestDeploymentService:
    """Test DeploymentService."""
    
    @pytest.mark.asyncio
    async def test_create_deployment(self, db_session: AsyncSession, sample_model_data, sample_version_data, sample_deployment_data):
        """Test creating a deployment."""
        model_service = ModelService(db_session)
        version_service = VersionService(db_session)
        deployment_service = DeploymentService(db_session)
        
        model = await model_service.create_model(**sample_model_data)
        version = await version_service.create_version(model.id, **sample_version_data)
        
        deployment = await deployment_service.create_deployment(
            version.id,
            **sample_deployment_data
        )
        
        assert deployment is not None
        assert deployment.status == "pending"
    
    @pytest.mark.asyncio
    async def test_deploy(self, db_session: AsyncSession, sample_model_data, sample_version_data, sample_deployment_data):
        """Test deploying."""
        model_service = ModelService(db_session)
        version_service = VersionService(db_session)
        deployment_service = DeploymentService(db_session)
        
        model = await model_service.create_model(**sample_model_data)
        version = await version_service.create_version(model.id, **sample_version_data)
        
        deployment = await deployment_service.create_deployment(
            version.id,
            **sample_deployment_data
        )
        
        deployed = await deployment_service.deploy(deployment.id)
        
        assert deployed is not None
        assert deployed.status == "running"
    
    @pytest.mark.asyncio
    async def test_scale(self, db_session: AsyncSession, sample_model_data, sample_version_data, sample_deployment_data):
        """Test scaling deployment."""
        model_service = ModelService(db_session)
        version_service = VersionService(db_session)
        deployment_service = DeploymentService(db_session)
        
        model = await model_service.create_model(**sample_model_data)
        version = await version_service.create_version(model.id, **sample_version_data)
        
        deployment = await deployment_service.create_deployment(
            version.id,
            **sample_deployment_data
        )
        
        result = await deployment_service.scale(deployment.id, 5)
        
        assert result is True
        
        updated = await deployment_service.get_deployment(deployment.id)
        assert updated.replicas == 5


class TestArtifactService:
    """Test ArtifactService."""
    
    @pytest.mark.asyncio
    async def test_compute_checksum(self, db_session: AsyncSession):
        """Test checksum computation."""
        service = ArtifactService(db_session)
        
        checksum = service.compute_checksum(b"test data")
        
        assert checksum is not None
        assert len(checksum) == 64  # SHA256
    
    @pytest.mark.asyncio
    async def test_get_artifact_type(self, db_session: AsyncSession):
        """Test artifact type detection."""
        service = ArtifactService(db_session)
        
        assert service.get_artifact_type("model.pt") == "pytorch_model"
        assert service.get_artifact_type("model.onnx") == "onnx_model"
        assert service.get_artifact_type("config.json") == "config"
        assert service.get_artifact_type("unknown.xyz") == "other"
    
    @pytest.mark.asyncio
    async def test_get_artifact_stats(self, db_session: AsyncSession):
        """Test artifact stats."""
        service = ArtifactService(db_session)
        
        stats = await service.get_artifact_stats()
        
        assert "total_artifacts" in stats
        assert "total_size_bytes" in stats
        assert "storage_type" in stats
