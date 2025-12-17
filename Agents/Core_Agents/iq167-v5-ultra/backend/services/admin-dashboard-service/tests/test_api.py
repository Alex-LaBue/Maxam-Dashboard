"""
IQ-167 V5.0 ULTRA - Admin Dashboard Service API Tests

Tests for all API endpoints.
"""

import pytest
from fastapi.testclient import TestClient


class TestHealthEndpoints:
    """Tests for health check endpoints."""
    
    def test_health_check(self, client: TestClient):
        """Test main health endpoint."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "service" in data
        assert "version" in data
    
    def test_liveness_probe(self, client: TestClient):
        """Test liveness probe."""
        response = client.get("/health/live")
        assert response.status_code == 200
        assert response.json()["status"] == "alive"
    
    def test_readiness_probe(self, client: TestClient):
        """Test readiness probe."""
        response = client.get("/health/ready")
        assert response.status_code == 200
        assert response.json()["status"] == "ready"
    
    def test_startup_probe(self, client: TestClient):
        """Test startup probe."""
        response = client.get("/health/startup")
        assert response.status_code == 200
        assert "started_at" in response.json()


class TestRootEndpoints:
    """Tests for root endpoints."""
    
    def test_root(self, client: TestClient):
        """Test root endpoint."""
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "service" in data
        assert "version" in data
        assert "features" in data
    
    def test_api_info(self, client: TestClient):
        """Test API info endpoint."""
        response = client.get("/api/v1")
        assert response.status_code == 200
        data = response.json()
        assert data["version"] == "v1"
        assert "available_endpoints" in data


class TestDashboardEndpoints:
    """Tests for dashboard endpoints."""
    
    def test_dashboard_overview(self, client: TestClient):
        """Test dashboard overview."""
        response = client.get("/api/v1/dashboard/overview")
        assert response.status_code == 200
        data = response.json()
        assert "overview" in data
        assert "last_updated" in data
    
    def test_dashboard_summary(self, client: TestClient):
        """Test dashboard summary."""
        response = client.get("/api/v1/dashboard/summary")
        assert response.status_code == 200
        assert "summary" in response.json()
    
    def test_list_widgets(self, client: TestClient):
        """Test listing available widgets."""
        response = client.get("/api/v1/dashboard/widgets")
        assert response.status_code == 200
        data = response.json()
        assert "widgets" in data
        assert "total" in data


class TestUserEndpoints:
    """Tests for user management endpoints."""
    
    def test_list_users(self, client: TestClient):
        """Test listing users."""
        response = client.get("/api/v1/users")
        assert response.status_code == 200
        data = response.json()
        assert "users" in data
        assert "pagination" in data
    
    def test_list_roles(self, client: TestClient):
        """Test listing roles."""
        response = client.get("/api/v1/users/roles")
        assert response.status_code == 200
        assert "roles" in response.json()
    
    def test_list_permissions(self, client: TestClient):
        """Test listing permissions."""
        response = client.get("/api/v1/users/permissions")
        assert response.status_code == 200
        assert "permissions" in response.json()
    
    def test_create_user(self, client: TestClient):
        """Test creating a user."""
        user_data = {
            "username": "newuser",
            "email": "newuser@test.com",
            "password": "password123",
            "role": "viewer"
        }
        response = client.post("/api/v1/users", json=user_data)
        assert response.status_code == 200
        assert "user" in response.json()


class TestServiceEndpoints:
    """Tests for service management endpoints."""
    
    def test_list_services(self, client: TestClient):
        """Test listing services."""
        response = client.get("/api/v1/services")
        assert response.status_code == 200
        data = response.json()
        assert "services" in data
        assert "total" in data
    
    def test_list_categories(self, client: TestClient):
        """Test listing service categories."""
        response = client.get("/api/v1/services/categories")
        assert response.status_code == 200
        assert "categories" in response.json()
    
    def test_get_all_service_health(self, client: TestClient):
        """Test getting all service health."""
        response = client.get("/api/v1/services/health/all")
        assert response.status_code == 200
        data = response.json()
        assert "services" in data
        assert "summary" in data


class TestConfigEndpoints:
    """Tests for configuration endpoints."""
    
    def test_list_configs(self, client: TestClient):
        """Test listing configurations."""
        response = client.get("/api/v1/config")
        assert response.status_code == 200
        data = response.json()
        assert "configs" in data
        assert "pagination" in data
    
    def test_list_config_categories(self, client: TestClient):
        """Test listing config categories."""
        response = client.get("/api/v1/config/categories")
        assert response.status_code == 200
        assert "categories" in response.json()


class TestAuditEndpoints:
    """Tests for audit log endpoints."""
    
    def test_list_audit_logs(self, client: TestClient):
        """Test listing audit logs."""
        response = client.get("/api/v1/audit")
        assert response.status_code == 200
        data = response.json()
        assert "audit_logs" in data
        assert "pagination" in data
    
    def test_list_event_types(self, client: TestClient):
        """Test listing event types."""
        response = client.get("/api/v1/audit/event-types")
        assert response.status_code == 200
        assert "event_types" in response.json()
    
    def test_audit_stats(self, client: TestClient):
        """Test audit statistics."""
        response = client.get("/api/v1/audit/stats/summary")
        assert response.status_code == 200
        assert "stats" in response.json()


class TestApiKeyEndpoints:
    """Tests for API key endpoints."""
    
    def test_list_api_keys(self, client: TestClient):
        """Test listing API keys."""
        response = client.get("/api/v1/api-keys")
        assert response.status_code == 200
        data = response.json()
        assert "api_keys" in data
        assert "pagination" in data
    
    def test_create_api_key(self, client: TestClient):
        """Test creating an API key."""
        key_data = {
            "name": "Test Key",
            "permissions": ["services.read"]
        }
        response = client.post("/api/v1/api-keys?created_by=test-user", json=key_data)
        assert response.status_code == 200
        data = response.json()
        assert "api_key" in data
        assert "key" in data["api_key"]


class TestAlertEndpoints:
    """Tests for alert endpoints."""
    
    def test_list_alerts(self, client: TestClient):
        """Test listing alerts."""
        response = client.get("/api/v1/alerts")
        assert response.status_code == 200
        data = response.json()
        assert "alerts" in data
        assert "pagination" in data
    
    def test_list_active_alerts(self, client: TestClient):
        """Test listing active alerts."""
        response = client.get("/api/v1/alerts/active")
        assert response.status_code == 200
        assert "active_alerts" in response.json()
    
    def test_list_severities(self, client: TestClient):
        """Test listing severities."""
        response = client.get("/api/v1/alerts/severities")
        assert response.status_code == 200
        assert "severities" in response.json()


class TestReportEndpoints:
    """Tests for report endpoints."""
    
    def test_list_templates(self, client: TestClient):
        """Test listing report templates."""
        response = client.get("/api/v1/reports/templates")
        assert response.status_code == 200
        assert "templates" in response.json()
    
    def test_list_reports(self, client: TestClient):
        """Test listing reports."""
        response = client.get("/api/v1/reports")
        assert response.status_code == 200
        data = response.json()
        assert "reports" in data
        assert "pagination" in data
    
    def test_list_formats(self, client: TestClient):
        """Test listing report formats."""
        response = client.get("/api/v1/reports/formats")
        assert response.status_code == 200
        assert "formats" in response.json()


class TestBackupEndpoints:
    """Tests for backup endpoints."""
    
    def test_list_backups(self, client: TestClient):
        """Test listing backups."""
        response = client.get("/api/v1/backups")
        assert response.status_code == 200
        data = response.json()
        assert "backups" in data
        assert "pagination" in data
    
    def test_backup_schedule(self, client: TestClient):
        """Test getting backup schedule."""
        response = client.get("/api/v1/backups/schedule")
        assert response.status_code == 200
        assert "schedule" in response.json()


class TestFeatureFlagEndpoints:
    """Tests for feature flag endpoints."""
    
    def test_list_feature_flags(self, client: TestClient):
        """Test listing feature flags."""
        response = client.get("/api/v1/feature-flags")
        assert response.status_code == 200
        data = response.json()
        assert "feature_flags" in data
        assert "pagination" in data
    
    def test_list_enabled_flags(self, client: TestClient):
        """Test listing enabled flags."""
        response = client.get("/api/v1/feature-flags/enabled")
        assert response.status_code == 200
        assert "enabled_flags" in response.json()


class TestMetricsEndpoints:
    """Tests for metrics endpoints."""
    
    def test_metric_definitions(self, client: TestClient):
        """Test listing metric definitions."""
        response = client.get("/api/v1/metrics/definitions")
        assert response.status_code == 200
        assert "metrics" in response.json()
    
    def test_system_metrics(self, client: TestClient):
        """Test getting system metrics."""
        response = client.get("/api/v1/metrics/system")
        assert response.status_code == 200
        data = response.json()
        assert "metrics" in data
        assert "timestamp" in data
    
    def test_service_metrics(self, client: TestClient):
        """Test getting all service metrics."""
        response = client.get("/api/v1/metrics/services")
        assert response.status_code == 200
        assert "services" in response.json()
    
    def test_request_metrics(self, client: TestClient):
        """Test getting request metrics."""
        response = client.get("/api/v1/metrics/requests")
        assert response.status_code == 200
        assert "summary" in response.json()
    
    def test_error_metrics(self, client: TestClient):
        """Test getting error metrics."""
        response = client.get("/api/v1/metrics/errors")
        assert response.status_code == 200
        assert "summary" in response.json()
    
    def test_performance_metrics(self, client: TestClient):
        """Test getting performance metrics."""
        response = client.get("/api/v1/metrics/performance")
        assert response.status_code == 200
        assert "performance" in response.json()
