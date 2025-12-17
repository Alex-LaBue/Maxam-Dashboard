"""
IQ-167 V5.0 ULTRA - Feature Store Service
API endpoint tests.
"""

import pytest
from httpx import AsyncClient
from uuid import uuid4


# ============================================================
# Health Endpoint Tests
# ============================================================

class TestHealthEndpoints:
    """Test health check endpoints."""
    
    @pytest.mark.asyncio
    async def test_health_check(self, client: AsyncClient):
        """Test basic health endpoint."""
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "feature-store-service"
    
    @pytest.mark.asyncio
    async def test_liveness_check(self, client: AsyncClient):
        """Test liveness endpoint."""
        response = await client.get("/live")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "alive"
    
    @pytest.mark.asyncio
    async def test_root_endpoint(self, client: AsyncClient):
        """Test root endpoint."""
        response = await client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert data["service"] == "IQ-167 V5.0 ULTRA - Feature Store Service"
        assert "endpoints" in data


# ============================================================
# Features API Tests
# ============================================================

class TestFeaturesAPI:
    """Test features endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_feature(self, client: AsyncClient, sample_feature_data):
        """Test feature creation."""
        response = await client.post("/features", json=sample_feature_data)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_feature_data["name"]
        assert data["dtype"] == sample_feature_data["dtype"]
        assert data["is_active"] is True
    
    @pytest.mark.asyncio
    async def test_list_features(self, client: AsyncClient):
        """Test listing features."""
        response = await client.get("/features")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_feature_types(self, client: AsyncClient):
        """Test getting feature types."""
        response = await client.get("/features/types")
        assert response.status_code == 200
        data = response.json()
        assert "types" in data
        assert "float64" in data["types"].values()
    
    @pytest.mark.asyncio
    async def test_get_feature_not_found(self, client: AsyncClient):
        """Test getting non-existent feature."""
        fake_id = uuid4()
        response = await client.get(f"/features/{fake_id}")
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_search_features(self, client: AsyncClient, sample_feature_data):
        """Test feature search."""
        # Create a feature first
        await client.post("/features", json=sample_feature_data)
        
        # Search for it
        response = await client.get("/features/search", params={"q": "test"})
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)


# ============================================================
# Feature Sets API Tests
# ============================================================

class TestFeatureSetsAPI:
    """Test feature sets endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_feature_set(self, client: AsyncClient, sample_feature_set_data):
        """Test feature set creation."""
        response = await client.post("/feature-sets", json=sample_feature_set_data)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_feature_set_data["name"]
        assert data["is_active"] is True
    
    @pytest.mark.asyncio
    async def test_list_feature_sets(self, client: AsyncClient):
        """Test listing feature sets."""
        response = await client.get("/feature-sets")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_feature_set_not_found(self, client: AsyncClient):
        """Test getting non-existent feature set."""
        fake_id = uuid4()
        response = await client.get(f"/feature-sets/{fake_id}")
        assert response.status_code == 404


# ============================================================
# Feature Views API Tests
# ============================================================

class TestFeatureViewsAPI:
    """Test feature views endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_feature_views(self, client: AsyncClient):
        """Test listing feature views."""
        response = await client.get("/feature-views")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_feature_view_not_found(self, client: AsyncClient):
        """Test getting non-existent feature view."""
        fake_id = uuid4()
        response = await client.get(f"/feature-views/{fake_id}")
        assert response.status_code == 404


# ============================================================
# Online Store API Tests
# ============================================================

class TestOnlineStoreAPI:
    """Test online store endpoints."""
    
    @pytest.mark.asyncio
    async def test_get_online_store_status(self, client: AsyncClient):
        """Test online store status."""
        response = await client.get("/online/store/status")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
    
    @pytest.mark.asyncio
    async def test_get_online_store_size(self, client: AsyncClient):
        """Test getting online store size."""
        response = await client.get("/online/store/size")
        assert response.status_code == 200
        data = response.json()
        assert "entry_count" in data


# ============================================================
# Offline Store API Tests
# ============================================================

class TestOfflineStoreAPI:
    """Test offline store endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_jobs(self, client: AsyncClient):
        """Test listing offline jobs."""
        response = await client.get("/offline/jobs")
        assert response.status_code == 200
        data = response.json()
        assert "jobs" in data
    
    @pytest.mark.asyncio
    async def test_list_training_datasets(self, client: AsyncClient):
        """Test listing training datasets."""
        response = await client.get("/offline/datasets")
        assert response.status_code == 200
        data = response.json()
        assert "datasets" in data


# ============================================================
# Transformations API Tests
# ============================================================

class TestTransformationsAPI:
    """Test transformations endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_transformations(self, client: AsyncClient):
        """Test listing transformations."""
        response = await client.get("/transformations")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_builtin_transformations(self, client: AsyncClient):
        """Test getting built-in transformations."""
        response = await client.get("/transformations/builtin")
        assert response.status_code == 200
        data = response.json()
        assert "normalize_zscore" in data
        assert "rolling_mean" in data
    
    @pytest.mark.asyncio
    async def test_create_transformation(self, client: AsyncClient, sample_transformation_data):
        """Test transformation creation."""
        response = await client.post("/transformations", json=sample_transformation_data)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_transformation_data["name"]


# ============================================================
# Materialization API Tests
# ============================================================

class TestMaterializationAPI:
    """Test materialization endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_jobs(self, client: AsyncClient):
        """Test listing materialization jobs."""
        response = await client.get("/materialization/jobs")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_stats(self, client: AsyncClient):
        """Test getting materialization statistics."""
        response = await client.get("/materialization/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_jobs" in data


# ============================================================
# Lineage API Tests
# ============================================================

class TestLineageAPI:
    """Test lineage endpoints."""
    
    @pytest.mark.asyncio
    async def test_get_upstream(self, client: AsyncClient):
        """Test getting upstream lineage."""
        response = await client.get(
            "/lineage/upstream",
            params={"entity_type": "feature", "entity_id": str(uuid4())}
        )
        assert response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_get_downstream(self, client: AsyncClient):
        """Test getting downstream lineage."""
        response = await client.get(
            "/lineage/downstream",
            params={"entity_type": "feature", "entity_id": str(uuid4())}
        )
        assert response.status_code == 200


# ============================================================
# Statistics API Tests
# ============================================================

class TestStatisticsAPI:
    """Test statistics endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_alerts(self, client: AsyncClient):
        """Test listing drift alerts."""
        response = await client.get("/statistics/alerts")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_overview(self, client: AsyncClient):
        """Test getting statistics overview."""
        response = await client.get("/statistics/overview")
        assert response.status_code == 200
        data = response.json()
        assert "total_features" in data


# ============================================================
# Error Handling Tests
# ============================================================

class TestErrorHandling:
    """Test error handling."""
    
    @pytest.mark.asyncio
    async def test_invalid_uuid(self, client: AsyncClient):
        """Test handling of invalid UUID."""
        response = await client.get("/features/not-a-uuid")
        assert response.status_code == 422
    
    @pytest.mark.asyncio
    async def test_duplicate_feature_name(self, client: AsyncClient, sample_feature_data):
        """Test duplicate feature name error."""
        # Create first feature
        await client.post("/features", json=sample_feature_data)
        
        # Try to create duplicate
        response = await client.post("/features", json=sample_feature_data)
        assert response.status_code == 409
    
    @pytest.mark.asyncio
    async def test_invalid_feature_dtype(self, client: AsyncClient, sample_feature_data):
        """Test invalid dtype error."""
        sample_feature_data["dtype"] = "invalid_type"
        response = await client.post("/features", json=sample_feature_data)
        assert response.status_code == 400
