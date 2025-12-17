"""
IQ-167 V5.0 ULTRA - ML Training Service Tests
Service layer tests.
"""

import pytest
from uuid import uuid4
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession


class TestPipelineService:
    """Test pipeline service."""
    
    @pytest.mark.asyncio
    async def test_create_pipeline(self, db_session: AsyncSession, sample_pipeline_data):
        """Test creating a pipeline."""
        from services.pipeline_service import pipeline_service
        
        result = await pipeline_service.create_pipeline(
            db=db_session,
            name=sample_pipeline_data["name"],
            agent_type=sample_pipeline_data["agent_type"],
            stages=sample_pipeline_data["stages"],
            description=sample_pipeline_data["description"]
        )
        
        assert result["name"] == sample_pipeline_data["name"]
        assert result["agent_type"] == sample_pipeline_data["agent_type"]
        assert len(result["stages"]) == len(sample_pipeline_data["stages"])
        assert result["is_active"] == True
        assert result["version"] == 1
    
    @pytest.mark.asyncio
    async def test_list_pipelines(self, db_session: AsyncSession, sample_pipeline_data):
        """Test listing pipelines."""
        from services.pipeline_service import pipeline_service
        
        # Create a pipeline first
        await pipeline_service.create_pipeline(
            db=db_session,
            name=sample_pipeline_data["name"],
            agent_type=sample_pipeline_data["agent_type"],
            stages=sample_pipeline_data["stages"]
        )
        
        # List pipelines
        pipelines = await pipeline_service.list_pipelines(db=db_session)
        
        assert len(pipelines) >= 1
        assert pipelines[0]["name"] == sample_pipeline_data["name"]
    
    @pytest.mark.asyncio
    async def test_create_pipeline_run(self, db_session: AsyncSession, sample_pipeline_data):
        """Test creating a pipeline run."""
        from services.pipeline_service import pipeline_service
        
        # Create pipeline
        pipeline = await pipeline_service.create_pipeline(
            db=db_session,
            name=sample_pipeline_data["name"],
            agent_type=sample_pipeline_data["agent_type"],
            stages=sample_pipeline_data["stages"]
        )
        
        # Create run
        run = await pipeline_service.create_run(
            db=db_session,
            pipeline_id=pipeline["id"],
            parameters={"test": True},
            trigger_type="manual"
        )
        
        assert run["pipeline_id"] == pipeline["id"]
        assert run["status"] == "pending"
        assert run["total_stages"] == len(sample_pipeline_data["stages"])


class TestHyperparameterService:
    """Test hyperparameter service."""
    
    @pytest.mark.asyncio
    async def test_create_study(self, db_session: AsyncSession, sample_hpo_study_data):
        """Test creating HPO study."""
        from services.hyperparameter_service import hyperparameter_service
        
        result = await hyperparameter_service.create_study(
            db=db_session,
            name=sample_hpo_study_data["name"],
            agent_type=sample_hpo_study_data["agent_type"],
            model_type=sample_hpo_study_data["model_type"],
            search_space=sample_hpo_study_data["search_space"],
            objective_metric=sample_hpo_study_data["objective_metric"],
            direction=sample_hpo_study_data["direction"],
            n_trials=sample_hpo_study_data["n_trials"]
        )
        
        assert result["name"] == sample_hpo_study_data["name"]
        assert result["status"] == "created"
        assert result["completed_trials"] == 0
    
    @pytest.mark.asyncio
    async def test_list_studies(self, db_session: AsyncSession, sample_hpo_study_data):
        """Test listing HPO studies."""
        from services.hyperparameter_service import hyperparameter_service
        
        # Create study
        await hyperparameter_service.create_study(
            db=db_session,
            name=sample_hpo_study_data["name"],
            agent_type=sample_hpo_study_data["agent_type"],
            model_type=sample_hpo_study_data["model_type"],
            search_space=sample_hpo_study_data["search_space"]
        )
        
        # List studies
        studies = await hyperparameter_service.list_studies(db=db_session)
        
        assert len(studies) >= 1


class TestDatasetService:
    """Test dataset service."""
    
    @pytest.mark.asyncio
    async def test_create_dataset(self, db_session: AsyncSession, sample_dataset_data):
        """Test creating a dataset."""
        from services.dataset_service import dataset_service
        
        result = await dataset_service.create_dataset(
            db=db_session,
            name=sample_dataset_data["name"],
            agent_type=sample_dataset_data["agent_type"],
            data_type=sample_dataset_data["data_type"],
            source=sample_dataset_data["source"],
            schema_definition=sample_dataset_data["schema_definition"],
            tags=sample_dataset_data["tags"]
        )
        
        assert result["name"] == sample_dataset_data["name"]
        assert result["is_active"] == True
        assert result["current_version"] == 0
    
    @pytest.mark.asyncio
    async def test_create_dataset_version(self, db_session: AsyncSession, sample_dataset_data):
        """Test creating dataset version."""
        from services.dataset_service import dataset_service
        
        # Create dataset
        dataset = await dataset_service.create_dataset(
            db=db_session,
            name=sample_dataset_data["name"],
            agent_type=sample_dataset_data["agent_type"],
            data_type=sample_dataset_data["data_type"],
            source=sample_dataset_data["source"]
        )
        
        # Create version
        version = await dataset_service.create_version(
            db=db_session,
            dataset_id=dataset["id"],
            description="First version"
        )
        
        assert version["version"] == 1
        assert version["dataset_id"] == dataset["id"]


class TestEvaluationService:
    """Test evaluation service."""
    
    @pytest.mark.asyncio
    async def test_run_stress_test(self, db_session: AsyncSession):
        """Test running stress test."""
        from services.evaluation_service import evaluation_service
        
        result = await evaluation_service.run_stress_test(
            db=db_session,
            model_version_id=uuid4(),
            scenarios=["2020_covid", "flash_crash"]
        )
        
        assert "results" in result
        assert "2020_covid" in result["results"]
        assert result["risk_assessment"] in ["low", "moderate", "high"]
    
    @pytest.mark.asyncio
    async def test_run_cross_validation(self, db_session: AsyncSession):
        """Test running cross-validation."""
        from services.evaluation_service import evaluation_service
        
        result = await evaluation_service.run_cross_validation(
            db=db_session,
            model_version_id=uuid4(),
            dataset_id=uuid4(),
            n_folds=5
        )
        
        assert result["n_folds"] == 5
        assert len(result["fold_results"]) == 5
        assert "mean_accuracy" in result


class TestMetricsService:
    """Test metrics service."""
    
    @pytest.mark.asyncio
    async def test_get_overview(self, db_session: AsyncSession):
        """Test getting metrics overview."""
        from services.metrics_service import metrics_service
        
        result = await metrics_service.get_overview(db=db_session)
        
        assert "total_training_runs" in result
        assert "total_models" in result
    
    @pytest.mark.asyncio
    async def test_get_all_agents_performance(self, db_session: AsyncSession):
        """Test getting all agents performance."""
        from services.metrics_service import metrics_service
        
        result = await metrics_service.get_all_agents_performance(db=db_session)
        
        assert isinstance(result, list)
        # Should have entries for all 7 agent types
        agent_types = [r["agent_type"] for r in result]
        assert "sentiment" in agent_types
        assert "technical" in agent_types
