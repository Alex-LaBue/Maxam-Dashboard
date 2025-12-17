"""
IQ-167 V5.0 ULTRA - ML Training Service API Tests
"""

import pytest
from httpx import AsyncClient
from uuid import uuid4


class TestHealthEndpoints:
    """Test health check endpoints."""
    
    @pytest.mark.asyncio
    async def test_health_endpoint(self, client: AsyncClient):
        """Test /health endpoint."""
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
    
    @pytest.mark.asyncio
    async def test_ready_endpoint(self, client: AsyncClient):
        """Test /ready endpoint."""
        response = await client.get("/ready")
        assert response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_root_endpoint(self, client: AsyncClient):
        """Test root endpoint."""
        response = await client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "service" in data
        assert data["version"] == "5.0.0"


class TestExperimentsAPI:
    """Test experiments endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_experiment(self, client: AsyncClient, sample_experiment_data):
        """Test creating an experiment."""
        response = await client.post("/experiments", json=sample_experiment_data)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_experiment_data["name"]
        assert "id" in data
    
    @pytest.mark.asyncio
    async def test_list_experiments(self, client: AsyncClient):
        """Test listing experiments."""
        response = await client.get("/experiments")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_experiment_not_found(self, client: AsyncClient):
        """Test getting non-existent experiment."""
        response = await client.get(f"/experiments/{uuid4()}")
        assert response.status_code == 404


class TestModelsAPI:
    """Test models endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_models(self, client: AsyncClient):
        """Test listing models."""
        response = await client.get("/models")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_model_not_found(self, client: AsyncClient):
        """Test getting non-existent model."""
        response = await client.get(f"/models/{uuid4()}")
        assert response.status_code == 404


class TestTrainingAPI:
    """Test training endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_training_runs(self, client: AsyncClient):
        """Test listing training runs."""
        response = await client.get("/training/runs")
        assert response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_get_training_run_not_found(self, client: AsyncClient):
        """Test getting non-existent training run."""
        response = await client.get(f"/training/runs/{uuid4()}")
        assert response.status_code == 404


class TestPipelinesAPI:
    """Test pipelines endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_pipeline(self, client: AsyncClient, sample_pipeline_data):
        """Test creating a pipeline."""
        response = await client.post("/pipelines", json=sample_pipeline_data)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_pipeline_data["name"]
    
    @pytest.mark.asyncio
    async def test_list_pipelines(self, client: AsyncClient):
        """Test listing pipelines."""
        response = await client.get("/pipelines")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_pipeline_templates(self, client: AsyncClient):
        """Test getting pipeline templates."""
        response = await client.get("/pipelines/templates")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0


class TestHyperparametersAPI:
    """Test hyperparameter optimization endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_hpo_study(self, client: AsyncClient, sample_hpo_study_data):
        """Test creating HPO study."""
        response = await client.post("/hyperparameters/studies", json=sample_hpo_study_data)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_hpo_study_data["name"]
    
    @pytest.mark.asyncio
    async def test_list_hpo_studies(self, client: AsyncClient):
        """Test listing HPO studies."""
        response = await client.get("/hyperparameters/studies")
        assert response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_get_search_templates(self, client: AsyncClient):
        """Test getting search space templates."""
        response = await client.get("/hyperparameters/templates")
        assert response.status_code == 200
        data = response.json()
        assert "transformer" in data
        assert "gradient_boosting" in data
    
    @pytest.mark.asyncio
    async def test_get_algorithms(self, client: AsyncClient):
        """Test getting search algorithms."""
        response = await client.get("/hyperparameters/algorithms")
        assert response.status_code == 200
        data = response.json()
        assert "tpe" in data
        assert "random" in data


class TestDatasetsAPI:
    """Test datasets endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_dataset(self, client: AsyncClient, sample_dataset_data):
        """Test creating a dataset."""
        response = await client.post("/datasets", json=sample_dataset_data)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_dataset_data["name"]
    
    @pytest.mark.asyncio
    async def test_list_datasets(self, client: AsyncClient):
        """Test listing datasets."""
        response = await client.get("/datasets")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_dataset_templates(self, client: AsyncClient):
        """Test getting dataset templates."""
        response = await client.get("/datasets/templates")
        assert response.status_code == 200
        data = response.json()
        assert "sentiment_agent" in data


class TestEvaluationAPI:
    """Test evaluation endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_evaluations(self, client: AsyncClient):
        """Test listing evaluations."""
        response = await client.get("/evaluation/evaluate")
        assert response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_list_backtests(self, client: AsyncClient):
        """Test listing backtests."""
        response = await client.get("/evaluation/backtest")
        assert response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_get_stress_scenarios(self, client: AsyncClient):
        """Test getting stress test scenarios."""
        response = await client.get("/evaluation/stress-test/scenarios")
        assert response.status_code == 200
        data = response.json()
        assert "2020_covid" in data
    
    @pytest.mark.asyncio
    async def test_get_evaluation_templates(self, client: AsyncClient):
        """Test getting evaluation templates."""
        response = await client.get("/evaluation/templates")
        assert response.status_code == 200
        data = response.json()
        assert "sentiment_agent" in data


class TestDeploymentsAPI:
    """Test deployments endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_deployments(self, client: AsyncClient):
        """Test listing deployments."""
        response = await client.get("/deployments")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_deployments_overview(self, client: AsyncClient):
        """Test getting deployments overview."""
        response = await client.get("/deployments/analytics/overview")
        assert response.status_code == 200


class TestMetricsAPI:
    """Test metrics endpoints."""
    
    @pytest.mark.asyncio
    async def test_get_metrics_overview(self, client: AsyncClient):
        """Test getting metrics overview."""
        response = await client.get("/ml-metrics/analytics/overview")
        assert response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_get_all_agents_performance(self, client: AsyncClient):
        """Test getting all agents performance."""
        response = await client.get("/ml-metrics/agents/performance")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_list_benchmarks(self, client: AsyncClient):
        """Test listing benchmarks."""
        response = await client.get("/ml-metrics/benchmarks")
        assert response.status_code == 200


class TestFeaturesAPI:
    """Test features endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_feature_sets(self, client: AsyncClient):
        """Test listing feature sets."""
        response = await client.get("/features")
        assert response.status_code == 200
