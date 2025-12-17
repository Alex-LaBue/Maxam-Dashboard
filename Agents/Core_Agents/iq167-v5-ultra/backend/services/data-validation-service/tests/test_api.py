"""
IQ-167 V5.0 ULTRA - Data Validation Service API Tests

Comprehensive tests for all API endpoints.
"""

import pytest
from httpx import AsyncClient


# =============================================================================
# Health Endpoints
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
        assert "service" in data
    
    @pytest.mark.asyncio
    async def test_liveness_probe(self, client: AsyncClient):
        """Test liveness probe."""
        response = await client.get("/health/live")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "alive"
    
    @pytest.mark.asyncio
    async def test_readiness_probe(self, client: AsyncClient):
        """Test readiness probe."""
        response = await client.get("/health/ready")
        assert response.status_code in [200, 503]


# =============================================================================
# Schema Endpoints
# =============================================================================

class TestSchemaEndpoints:
    """Tests for schema management endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_schema(self, client: AsyncClient, sample_schema):
        """Test schema creation."""
        response = await client.post("/schemas", json=sample_schema)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_schema["name"]
        assert "id" in data
    
    @pytest.mark.asyncio
    async def test_list_schemas(self, client: AsyncClient):
        """Test listing schemas."""
        response = await client.get("/schemas")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_list_schema_types(self, client: AsyncClient):
        """Test listing schema types."""
        response = await client.get("/schemas/types")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)


# =============================================================================
# Rule Endpoints
# =============================================================================

class TestRuleEndpoints:
    """Tests for validation rule endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_rules(self, client: AsyncClient):
        """Test listing rules."""
        response = await client.get("/rules")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_list_rule_types(self, client: AsyncClient):
        """Test listing rule types."""
        response = await client.get("/rules/types")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, (dict, list))


# =============================================================================
# Expectation Endpoints
# =============================================================================

class TestExpectationEndpoints:
    """Tests for expectation suite endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_suites(self, client: AsyncClient):
        """Test listing expectation suites."""
        response = await client.get("/expectations/suites")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_list_expectation_types(self, client: AsyncClient):
        """Test listing expectation types."""
        response = await client.get("/expectations/types")
        assert response.status_code == 200


# =============================================================================
# Job Endpoints
# =============================================================================

class TestJobEndpoints:
    """Tests for validation job endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_jobs(self, client: AsyncClient):
        """Test listing validation jobs."""
        response = await client.get("/jobs")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_list_job_statuses(self, client: AsyncClient):
        """Test listing job statuses."""
        response = await client.get("/jobs/statuses")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)
    
    @pytest.mark.asyncio
    async def test_get_job_stats(self, client: AsyncClient):
        """Test getting job statistics."""
        response = await client.get("/jobs/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_jobs" in data or "by_status" in data


# =============================================================================
# Profiling Endpoints
# =============================================================================

class TestProfilingEndpoints:
    """Tests for data profiling endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_profiles(self, client: AsyncClient):
        """Test listing profiles."""
        response = await client.get("/profiling")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_profiling_stats(self, client: AsyncClient):
        """Test getting profiling statistics."""
        response = await client.get("/profiling/stats")
        assert response.status_code == 200


# =============================================================================
# Anomaly Endpoints
# =============================================================================

class TestAnomalyEndpoints:
    """Tests for anomaly detection endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_detection_methods(self, client: AsyncClient):
        """Test listing detection methods."""
        response = await client.get("/anomalies/methods")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)
        assert "zscore" in data
        assert "iqr" in data
    
    @pytest.mark.asyncio
    async def test_detect_anomalies(self, client: AsyncClient, sample_numeric_values):
        """Test anomaly detection."""
        response = await client.post("/anomalies/detect", json={
            "field": "price",
            "values": sample_numeric_values,
            "method": "zscore",
            "threshold": 3.0
        })
        assert response.status_code == 200
        data = response.json()
        assert "total_values" in data
        assert "anomaly_count" in data
        assert "anomalies" in data
    
    @pytest.mark.asyncio
    async def test_detect_iqr_anomalies(self, client: AsyncClient, sample_numeric_values):
        """Test IQR anomaly detection."""
        response = await client.post("/anomalies/detect", json={
            "field": "price",
            "values": sample_numeric_values,
            "method": "iqr",
            "threshold": 1.5
        })
        assert response.status_code == 200
        data = response.json()
        assert data["method"] == "iqr"
    
    @pytest.mark.asyncio
    async def test_list_detectors(self, client: AsyncClient):
        """Test listing anomaly detectors."""
        response = await client.get("/anomalies/detectors")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_anomaly_stats(self, client: AsyncClient):
        """Test getting anomaly statistics."""
        response = await client.get("/anomalies/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_anomalies" in data


# =============================================================================
# Quality Endpoints
# =============================================================================

class TestQualityEndpoints:
    """Tests for data quality endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_quality_dimensions(self, client: AsyncClient):
        """Test listing quality dimensions."""
        response = await client.get("/quality/dimensions")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)
        assert "completeness" in data
        assert "accuracy" in data
    
    @pytest.mark.asyncio
    async def test_list_quality_scores(self, client: AsyncClient):
        """Test listing quality scores."""
        response = await client.get("/quality/scores")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_list_quality_rules(self, client: AsyncClient):
        """Test listing quality rules."""
        response = await client.get("/quality/rules")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_list_slas(self, client: AsyncClient):
        """Test listing quality SLAs."""
        response = await client.get("/quality/slas")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_quality_stats(self, client: AsyncClient):
        """Test getting quality statistics."""
        response = await client.get("/quality/stats")
        assert response.status_code == 200
        data = response.json()
        assert "average_score" in data or "total_scores" in data


# =============================================================================
# Alert Endpoints
# =============================================================================

class TestAlertEndpoints:
    """Tests for alert endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_alert_types(self, client: AsyncClient):
        """Test listing alert types."""
        response = await client.get("/alerts/types")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)
    
    @pytest.mark.asyncio
    async def test_list_channels(self, client: AsyncClient):
        """Test listing alert channels."""
        response = await client.get("/alerts/channels")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_create_channel(self, client: AsyncClient, sample_alert_channel):
        """Test creating alert channel."""
        response = await client.post("/alerts/channels", json=sample_alert_channel)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_alert_channel["name"]
        assert data["channel_type"] == "slack"
    
    @pytest.mark.asyncio
    async def test_list_alert_rules(self, client: AsyncClient):
        """Test listing alert rules."""
        response = await client.get("/alerts/rules")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_list_alerts(self, client: AsyncClient):
        """Test listing alerts."""
        response = await client.get("/alerts")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_get_alert_stats(self, client: AsyncClient):
        """Test getting alert statistics."""
        response = await client.get("/alerts/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_alerts" in data


# =============================================================================
# Schedule Endpoints
# =============================================================================

class TestScheduleEndpoints:
    """Tests for scheduled validation endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_schedules(self, client: AsyncClient):
        """Test listing schedules."""
        response = await client.get("/schedules")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_list_upcoming_runs(self, client: AsyncClient):
        """Test listing upcoming runs."""
        response = await client.get("/schedules/upcoming")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    @pytest.mark.asyncio
    async def test_validate_cron(self, client: AsyncClient):
        """Test cron validation."""
        response = await client.post("/schedules/validate-cron?cron_expression=0 */6 * * *")
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] == True
    
    @pytest.mark.asyncio
    async def test_validate_invalid_cron(self, client: AsyncClient):
        """Test invalid cron validation."""
        response = await client.post("/schedules/validate-cron?cron_expression=invalid")
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] == False
    
    @pytest.mark.asyncio
    async def test_get_schedule_stats(self, client: AsyncClient):
        """Test getting schedule statistics."""
        response = await client.get("/schedules/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_schedules" in data


# =============================================================================
# Root Endpoints
# =============================================================================

class TestRootEndpoints:
    """Tests for root endpoints."""
    
    @pytest.mark.asyncio
    async def test_root(self, client: AsyncClient):
        """Test root endpoint."""
        response = await client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "service" in data
        assert data["service"] == "data-validation-service"
    
    @pytest.mark.asyncio
    async def test_info(self, client: AsyncClient):
        """Test info endpoint."""
        response = await client.get("/info")
        assert response.status_code == 200
        data = response.json()
        assert "version" in data
