"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
API Tests.
"""

import pytest
from httpx import AsyncClient
from uuid import uuid4


class TestHealthEndpoints:
    """Test health check endpoints."""
    
    @pytest.mark.asyncio
    async def test_health(self, client: AsyncClient):
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] in ["healthy", "degraded"]
    
    @pytest.mark.asyncio
    async def test_liveness(self, client: AsyncClient):
        response = await client.get("/health/live")
        assert response.status_code == 200
        assert response.json()["status"] == "alive"
    
    @pytest.mark.asyncio
    async def test_root(self, client: AsyncClient):
        response = await client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "service" in data
        assert "version" in data


class TestProjectsAPI:
    """Test projects endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_project(self, client: AsyncClient, sample_project_data):
        response = await client.post("/api/v1/projects", json=sample_project_data)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_project_data["name"]
        assert "id" in data
    
    @pytest.mark.asyncio
    async def test_list_projects(self, client: AsyncClient):
        response = await client.get("/api/v1/projects")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_get_project_not_found(self, client: AsyncClient):
        response = await client.get(f"/api/v1/projects/{uuid4()}")
        assert response.status_code == 404


class TestExperimentsAPI:
    """Test experiments endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_experiments(self, client: AsyncClient):
        response = await client.get("/api/v1/experiments")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_experiment_types(self, client: AsyncClient):
        response = await client.get("/api/v1/experiments/types")
        assert response.status_code == 200
        data = response.json()
        assert "experiment_types" in data
        assert "training" in data["experiment_types"]
    
    @pytest.mark.asyncio
    async def test_get_experiment_not_found(self, client: AsyncClient):
        response = await client.get(f"/api/v1/experiments/{uuid4()}")
        assert response.status_code == 404


class TestRunsAPI:
    """Test runs endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_runs(self, client: AsyncClient):
        response = await client.get("/api/v1/runs")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_run_statuses(self, client: AsyncClient):
        response = await client.get("/api/v1/runs/statuses")
        assert response.status_code == 200
        data = response.json()
        assert "statuses" in data
        assert "running" in data["statuses"]
    
    @pytest.mark.asyncio
    async def test_get_run_not_found(self, client: AsyncClient):
        response = await client.get(f"/api/v1/runs/{uuid4()}")
        assert response.status_code == 404


class TestMetricsAPI:
    """Test metrics endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_aggregations(self, client: AsyncClient):
        response = await client.get("/api/v1/metrics/aggregations")
        assert response.status_code == 200
        data = response.json()
        assert "aggregations" in data


class TestParametersAPI:
    """Test parameters endpoints."""
    
    @pytest.mark.asyncio
    async def test_get_parameters_run_not_found(self, client: AsyncClient):
        response = await client.get(f"/api/v1/parameters/run/{uuid4()}")
        assert response.status_code == 200
        assert response.json() == []


class TestStudiesAPI:
    """Test hyperparameter studies endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_studies(self, client: AsyncClient):
        response = await client.get("/api/v1/studies")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_algorithms(self, client: AsyncClient):
        response = await client.get("/api/v1/studies/algorithms")
        assert response.status_code == 200
        data = response.json()
        assert "algorithms" in data
        assert "bayesian" in data["algorithms"]
    
    @pytest.mark.asyncio
    async def test_list_parameter_types(self, client: AsyncClient):
        response = await client.get("/api/v1/studies/parameter-types")
        assert response.status_code == 200
        data = response.json()
        assert "parameter_types" in data
    
    @pytest.mark.asyncio
    async def test_get_default_spaces(self, client: AsyncClient):
        response = await client.get("/api/v1/studies/default-spaces")
        assert response.status_code == 200
        data = response.json()
        assert "default_spaces" in data
        assert "learning_rate" in data["default_spaces"]


class TestTrialsAPI:
    """Test trials endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_trials(self, client: AsyncClient):
        response = await client.get("/api/v1/trials")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_trial_statuses(self, client: AsyncClient):
        response = await client.get("/api/v1/trials/statuses")
        assert response.status_code == 200
        data = response.json()
        assert "statuses" in data


class TestArtifactsAPI:
    """Test artifacts endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_artifacts(self, client: AsyncClient):
        response = await client.get("/api/v1/artifacts")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_artifact_stats(self, client: AsyncClient):
        response = await client.get("/api/v1/artifacts/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_artifacts" in data


class TestComparisonsAPI:
    """Test comparisons endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_comparisons(self, client: AsyncClient):
        response = await client.get("/api/v1/comparisons")
        assert response.status_code == 200
        assert isinstance(response.json(), list)


class TestCheckpointsAPI:
    """Test checkpoints endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_checkpoints(self, client: AsyncClient):
        response = await client.get("/api/v1/checkpoints")
        assert response.status_code == 200
        assert isinstance(response.json(), list)


class TestNotificationsAPI:
    """Test notifications endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_notifications(self, client: AsyncClient):
        response = await client.get("/api/v1/notifications")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_trigger_events(self, client: AsyncClient):
        response = await client.get("/api/v1/notifications/events")
        assert response.status_code == 200
        data = response.json()
        assert "events" in data
        assert "entity_types" in data
        assert "channel_types" in data


class TestErrorHandling:
    """Test error handling."""
    
    @pytest.mark.asyncio
    async def test_invalid_uuid(self, client: AsyncClient):
        response = await client.get("/api/v1/experiments/invalid-uuid")
        assert response.status_code == 422
    
    @pytest.mark.asyncio
    async def test_invalid_experiment_type(self, client: AsyncClient, sample_project_data):
        # First create a project
        project_response = await client.post("/api/v1/projects", json=sample_project_data)
        project_id = project_response.json()["id"]
        
        # Try to create experiment with invalid type
        experiment_data = {
            "project_id": project_id,
            "name": "test-experiment",
            "experiment_type": "invalid_type"
        }
        response = await client.post("/api/v1/experiments", json=experiment_data)
        assert response.status_code == 400
