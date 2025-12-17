"""
IQ-167 V5.0 ULTRA - Model Registry Service
API Endpoint Tests.
"""

import pytest
from httpx import AsyncClient


class TestHealthEndpoints:
    """Test health check endpoints."""
    
    @pytest.mark.asyncio
    async def test_health_check(self, client: AsyncClient):
        """Test main health endpoint."""
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data
    
    @pytest.mark.asyncio
    async def test_liveness_check(self, client: AsyncClient):
        """Test liveness endpoint."""
        response = await client.get("/health/live")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "alive"
    
    @pytest.mark.asyncio
    async def test_root_endpoint(self, client: AsyncClient):
        """Test root endpoint."""
        response = await client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "service" in data
        assert data["service"] == "model-registry-service"


class TestModelsAPI:
    """Test models endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_model(self, client: AsyncClient, sample_model_data):
        """Test model creation."""
        response = await client.post("/api/v1/models", json=sample_model_data)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_model_data["name"]
        assert data["framework"] == "pytorch"
        assert data["is_active"] is True
    
    @pytest.mark.asyncio
    async def test_list_models(self, client: AsyncClient):
        """Test listing models."""
        response = await client.get("/api/v1/models")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_frameworks(self, client: AsyncClient):
        """Test getting supported frameworks."""
        response = await client.get("/api/v1/models/frameworks")
        assert response.status_code == 200
        data = response.json()
        assert "frameworks" in data
        assert "pytorch" in data["frameworks"]
    
    @pytest.mark.asyncio
    async def test_get_model_types(self, client: AsyncClient):
        """Test getting model types."""
        response = await client.get("/api/v1/models/types")
        assert response.status_code == 200
        data = response.json()
        assert "agent_model_types" in data
        assert "stages" in data
    
    @pytest.mark.asyncio
    async def test_model_not_found(self, client: AsyncClient):
        """Test getting non-existent model."""
        response = await client.get("/api/v1/models/00000000-0000-0000-0000-000000000000")
        assert response.status_code == 404


class TestVersionsAPI:
    """Test versions endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_versions(self, client: AsyncClient):
        """Test listing versions."""
        response = await client.get("/api/v1/versions")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_version_not_found(self, client: AsyncClient):
        """Test getting non-existent version."""
        response = await client.get("/api/v1/versions/00000000-0000-0000-0000-000000000000")
        assert response.status_code == 404


class TestArtifactsAPI:
    """Test artifacts endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_artifacts(self, client: AsyncClient):
        """Test listing artifacts."""
        response = await client.get("/api/v1/artifacts")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_artifact_stats(self, client: AsyncClient):
        """Test getting artifact stats."""
        response = await client.get("/api/v1/artifacts/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_artifacts" in data
        assert "total_size_bytes" in data


class TestDeploymentsAPI:
    """Test deployments endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_deployments(self, client: AsyncClient):
        """Test listing deployments."""
        response = await client.get("/api/v1/deployments")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_deployment_not_found(self, client: AsyncClient):
        """Test getting non-existent deployment."""
        response = await client.get("/api/v1/deployments/00000000-0000-0000-0000-000000000000")
        assert response.status_code == 404


class TestEndpointsAPI:
    """Test endpoints endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_endpoints(self, client: AsyncClient):
        """Test listing endpoints."""
        response = await client.get("/api/v1/endpoints")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)


class TestABTestsAPI:
    """Test A/B tests endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_ab_tests(self, client: AsyncClient):
        """Test listing A/B tests."""
        response = await client.get("/api/v1/ab-tests")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)


class TestServingAPI:
    """Test serving endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_serving_configs(self, client: AsyncClient):
        """Test listing serving configs."""
        response = await client.get("/api/v1/serving/configs")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_list_runtimes(self, client: AsyncClient):
        """Test listing runtimes."""
        response = await client.get("/api/v1/serving/runtimes")
        assert response.status_code == 200
        data = response.json()
        assert "runtimes" in data
    
    @pytest.mark.asyncio
    async def test_serving_health(self, client: AsyncClient):
        """Test serving health."""
        response = await client.get("/api/v1/serving/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"


class TestLineageAPI:
    """Test lineage endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_lineage(self, client: AsyncClient):
        """Test listing lineage."""
        response = await client.get("/api/v1/lineage")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)


class TestAlertsAPI:
    """Test alerts endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_alerts(self, client: AsyncClient):
        """Test listing alerts."""
        response = await client.get("/api/v1/alerts")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_list_alert_rules(self, client: AsyncClient):
        """Test listing alert rules."""
        response = await client.get("/api/v1/alerts/rules")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_alert_summary(self, client: AsyncClient):
        """Test getting alert summary."""
        response = await client.get("/api/v1/alerts/stats/summary")
        assert response.status_code == 200
        data = response.json()
        assert "total_alerts" in data


class TestMetricsAPI:
    """Test metrics endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_metric_types(self, client: AsyncClient):
        """Test listing metric types."""
        response = await client.get("/api/v1/metrics/types")
        assert response.status_code == 200
        data = response.json()
        assert "metric_types" in data
        assert "categories" in data


class TestErrorHandling:
    """Test error handling."""
    
    @pytest.mark.asyncio
    async def test_invalid_uuid(self, client: AsyncClient):
        """Test invalid UUID handling."""
        response = await client.get("/api/v1/models/invalid-uuid")
        assert response.status_code == 422
    
    @pytest.mark.asyncio
    async def test_invalid_framework(self, client: AsyncClient, sample_model_data):
        """Test invalid framework."""
        sample_model_data["framework"] = "invalid_framework"
        response = await client.post("/api/v1/models", json=sample_model_data)
        assert response.status_code == 400
    
    @pytest.mark.asyncio
    async def test_missing_required_field(self, client: AsyncClient):
        """Test missing required field."""
        response = await client.post("/api/v1/models", json={"name": "test"})
        assert response.status_code == 422
