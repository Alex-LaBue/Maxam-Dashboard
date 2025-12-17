"""
IQ-167 V5.0 ULTRA - Feature Store Service API Tests

Comprehensive tests for all Feature Store Service endpoints.
"""

import uuid
import pytest
from httpx import AsyncClient


# =============================================================================
# Health Check Tests
# =============================================================================

class TestHealthEndpoints:
    """Tests for health check endpoints."""
    
    @pytest.mark.asyncio
    async def test_health_check(self, client: AsyncClient):
        """Test main health endpoint."""
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "database" in data["components"]
        assert "redis" in data["components"]
    
    @pytest.mark.asyncio
    async def test_liveness_probe(self, client: AsyncClient):
        """Test Kubernetes liveness probe."""
        response = await client.get("/health/live")
        assert response.status_code == 200
        assert response.json()["status"] == "alive"
    
    @pytest.mark.asyncio
    async def test_readiness_probe(self, client: AsyncClient):
        """Test Kubernetes readiness probe."""
        response = await client.get("/health/ready")
        assert response.status_code == 200


# =============================================================================
# Data Source Tests
# =============================================================================

class TestDataSourceEndpoints:
    """Tests for data source management endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_data_source(self, client: AsyncClient, sample_data_source):
        """Test creating a data source."""
        response = await client.post("/data-sources", json=sample_data_source)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_data_source["name"]
        assert data["source_type"] == "database"
    
    @pytest.mark.asyncio
    async def test_list_data_sources(self, client: AsyncClient, sample_data_source):
        """Test listing data sources."""
        # Create a data source first
        await client.post("/data-sources", json=sample_data_source)
        
        response = await client.get("/data-sources")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_list_data_source_types(self, client: AsyncClient):
        """Test listing available data source types."""
        response = await client.get("/data-sources/types")
        assert response.status_code == 200
        data = response.json()
        assert "database" in data
        assert "kafka" in data
    
    @pytest.mark.asyncio
    async def test_invalid_data_source_type(self, client: AsyncClient, sample_data_source):
        """Test creating data source with invalid type."""
        sample_data_source["source_type"] = "invalid_type"
        response = await client.post("/data-sources", json=sample_data_source)
        assert response.status_code == 400


# =============================================================================
# Feature Group Tests
# =============================================================================

class TestFeatureGroupEndpoints:
    """Tests for feature group management endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_feature_group(self, client: AsyncClient, sample_feature_group):
        """Test creating a feature group."""
        response = await client.post("/feature-groups", json=sample_feature_group)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_feature_group["name"]
        assert data["group_type"] == "batch"
    
    @pytest.mark.asyncio
    async def test_list_feature_groups(self, client: AsyncClient, sample_feature_group):
        """Test listing feature groups."""
        await client.post("/feature-groups", json=sample_feature_group)
        
        response = await client.get("/feature-groups")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_list_feature_group_types(self, client: AsyncClient):
        """Test listing available feature group types."""
        response = await client.get("/feature-groups/types")
        assert response.status_code == 200
        data = response.json()
        assert "batch" in data
        assert "streaming" in data
    
    @pytest.mark.asyncio
    async def test_list_entity_types(self, client: AsyncClient):
        """Test listing available entity types."""
        response = await client.get("/feature-groups/entity-types")
        assert response.status_code == 200
        data = response.json()
        assert "asset" in data
        assert "protocol" in data


# =============================================================================
# Feature Tests
# =============================================================================

class TestFeatureEndpoints:
    """Tests for feature management endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_feature(self, client: AsyncClient, sample_feature_group, sample_feature):
        """Test creating a feature."""
        # Create feature group first
        fg_response = await client.post("/feature-groups", json=sample_feature_group)
        fg_id = fg_response.json()["id"]
        
        sample_feature["feature_group_id"] = fg_id
        response = await client.post("/features", json=sample_feature)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_feature["name"]
        assert data["value_type"] == "float64"
    
    @pytest.mark.asyncio
    async def test_list_features(self, client: AsyncClient):
        """Test listing features."""
        response = await client.get("/features")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_value_types(self, client: AsyncClient):
        """Test listing available feature value types."""
        response = await client.get("/features/types")
        assert response.status_code == 200
        data = response.json()
        assert "float64" in data
        assert "string" in data


# =============================================================================
# Transformation Tests
# =============================================================================

class TestTransformationEndpoints:
    """Tests for transformation management endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_transformation(self, client: AsyncClient, sample_transformation):
        """Test creating a transformation."""
        response = await client.post("/transformations", json=sample_transformation)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_transformation["name"]
        assert data["transformation_type"] == "standardize"
    
    @pytest.mark.asyncio
    async def test_list_transformations(self, client: AsyncClient):
        """Test listing transformations."""
        response = await client.get("/transformations")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_transformation_types(self, client: AsyncClient):
        """Test listing available transformation types."""
        response = await client.get("/transformations/types")
        assert response.status_code == 200
        data = response.json()
        assert "standardize" in data
        assert "normalize" in data
    
    @pytest.mark.asyncio
    async def test_fit_transformation(self, client: AsyncClient, sample_transformation):
        """Test fitting a transformation."""
        response = await client.post("/transformations", json=sample_transformation)
        trans_id = response.json()["id"]
        
        fit_data = {"data_sample": [1.0, 2.0, 3.0, 4.0, 5.0]}
        response = await client.post(f"/transformations/{trans_id}/fit", json=fit_data)
        assert response.status_code == 200
        data = response.json()
        assert "fitted_params" in data


# =============================================================================
# Feature View Tests
# =============================================================================

class TestFeatureViewEndpoints:
    """Tests for feature view management endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_feature_view_types(self, client: AsyncClient):
        """Test listing available feature view types."""
        response = await client.get("/feature-views/types")
        assert response.status_code == 200
        data = response.json()
        assert "standard" in data
        assert "on_demand" in data


# =============================================================================
# Serving Tests
# =============================================================================

class TestServingEndpoints:
    """Tests for feature serving endpoints."""
    
    @pytest.mark.asyncio
    async def test_get_online_features(self, client: AsyncClient, entity_id):
        """Test getting features from online store."""
        response = await client.get(f"/serving/online/asset/{entity_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["entity_type"] == "asset"
        assert data["entity_id"] == entity_id
        assert "latency_ms" in data
    
    @pytest.mark.asyncio
    async def test_write_online_features(self, client: AsyncClient, entity_id, feature_values):
        """Test writing features to online store."""
        request_data = {
            "entity_type": "asset",
            "entity_id": entity_id,
            "features": feature_values
        }
        response = await client.post("/serving/online/write", json=request_data)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert data["features_written"] == len(feature_values)
    
    @pytest.mark.asyncio
    async def test_batch_get_online_features(self, client: AsyncClient):
        """Test batch getting features from online store."""
        request_data = {
            "entity_type": "asset",
            "entity_ids": ["SOL", "BTC", "ETH"]
        }
        response = await client.post("/serving/online/batch", json=request_data)
        assert response.status_code == 200
        data = response.json()
        assert data["entity_type"] == "asset"
        assert data["total_entities"] == 3
    
    @pytest.mark.asyncio
    async def test_serving_stats(self, client: AsyncClient):
        """Test getting serving statistics."""
        response = await client.get("/serving/stats")
        assert response.status_code == 200
        data = response.json()
        assert "online_store" in data
        assert "configuration" in data


# =============================================================================
# Materialization Tests
# =============================================================================

class TestMaterializationEndpoints:
    """Tests for materialization job endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_materialization_jobs(self, client: AsyncClient):
        """Test listing materialization jobs."""
        response = await client.get("/materialization/jobs")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_job_statuses(self, client: AsyncClient):
        """Test listing valid job statuses."""
        response = await client.get("/materialization/jobs/statuses")
        assert response.status_code == 200
        data = response.json()
        assert "pending" in data
        assert "completed" in data
    
    @pytest.mark.asyncio
    async def test_materialization_stats(self, client: AsyncClient):
        """Test getting materialization statistics."""
        response = await client.get("/materialization/stats")
        assert response.status_code == 200
        data = response.json()
        assert "by_status" in data
        assert "configuration" in data


# =============================================================================
# Statistics Tests
# =============================================================================

class TestStatisticsEndpoints:
    """Tests for feature statistics endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_statistics_types(self, client: AsyncClient):
        """Test listing available statistics types."""
        response = await client.get("/statistics/types")
        assert response.status_code == 200
        data = response.json()
        assert "count" in data
        assert "mean" in data
    
    @pytest.mark.asyncio
    async def test_list_drift_methods(self, client: AsyncClient):
        """Test listing available drift detection methods."""
        response = await client.get("/statistics/drift-methods")
        assert response.status_code == 200
        data = response.json()
        assert "psi" in data
        assert "ks_test" in data


# =============================================================================
# Entity Tests
# =============================================================================

class TestEntityEndpoints:
    """Tests for entity type management endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_entities(self, client: AsyncClient):
        """Test listing entity types."""
        response = await client.get("/entities")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_get_default_entities(self, client: AsyncClient):
        """Test getting default entity types."""
        response = await client.get("/entities/defaults")
        assert response.status_code == 200
        data = response.json()
        assert "asset" in data
        assert "protocol" in data
    
    @pytest.mark.asyncio
    async def test_create_entity(self, client: AsyncClient):
        """Test creating an entity type."""
        entity_data = {
            "name": f"test-entity-{uuid.uuid4().hex[:8]}",
            "description": "Test entity",
            "id_column": "entity_id",
            "id_type": "string"
        }
        response = await client.post("/entities", json=entity_data)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == entity_data["name"]


# =============================================================================
# Training Dataset Tests
# =============================================================================

class TestTrainingDatasetEndpoints:
    """Tests for training dataset endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_training_datasets(self, client: AsyncClient):
        """Test listing training datasets."""
        response = await client.get("/training-datasets")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_create_training_dataset(self, client: AsyncClient, sample_training_dataset):
        """Test creating a training dataset."""
        response = await client.post("/training-datasets", json=sample_training_dataset)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_training_dataset["name"]
        assert data["status"] == "created"


# =============================================================================
# Scheduled Job Tests
# =============================================================================

class TestScheduledJobEndpoints:
    """Tests for scheduled job endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_scheduled_jobs(self, client: AsyncClient):
        """Test listing scheduled jobs."""
        response = await client.get("/scheduled-jobs")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_validate_cron(self, client: AsyncClient):
        """Test cron expression validation."""
        response = await client.post("/scheduled-jobs/validate-cron?expression=0 */15 * * *")
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True
        assert len(data["next_runs"]) == 5
    
    @pytest.mark.asyncio
    async def test_invalid_cron(self, client: AsyncClient):
        """Test invalid cron expression."""
        response = await client.post("/scheduled-jobs/validate-cron?expression=invalid")
        assert response.status_code == 400


# =============================================================================
# Root Endpoint Tests
# =============================================================================

class TestRootEndpoints:
    """Tests for root endpoints."""
    
    @pytest.mark.asyncio
    async def test_root(self, client: AsyncClient):
        """Test root endpoint."""
        response = await client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert data["service"] == "feature-store-service"
        assert "version" in data
    
    @pytest.mark.asyncio
    async def test_info(self, client: AsyncClient):
        """Test info endpoint."""
        response = await client.get("/info")
        assert response.status_code == 200
        data = response.json()
        assert "service" in data
        assert "online_store" in data
