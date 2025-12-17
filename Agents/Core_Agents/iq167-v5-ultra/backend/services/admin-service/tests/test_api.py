"""
IQ-167 V5.0 ULTRA - Admin Service API Tests
"""

import pytest
from fastapi.testclient import TestClient


class TestHealthEndpoints:
    """Test health check endpoints."""
    
    def test_health_check(self, client: TestClient):
        """Test basic health check."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "admin-service"
    
    def test_liveness_check(self, client: TestClient):
        """Test liveness endpoint."""
        response = client.get("/live")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "alive"


class TestConfigEndpoints:
    """Test configuration endpoints."""
    
    def test_list_configs(self, client: TestClient, admin_headers: dict):
        """Test listing configurations."""
        response = client.get("/api/v1/config", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
    
    def test_list_categories(self, client: TestClient, admin_headers: dict):
        """Test listing configuration categories."""
        response = client.get("/api/v1/config/categories", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "categories" in data


class TestUserEndpoints:
    """Test user management endpoints."""
    
    def test_list_users(self, client: TestClient, admin_headers: dict):
        """Test listing users."""
        response = client.get("/api/v1/users", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data


class TestRoleEndpoints:
    """Test role management endpoints."""
    
    def test_list_roles(self, client: TestClient, admin_headers: dict):
        """Test listing roles."""
        response = client.get("/api/v1/roles", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
    
    def test_list_permissions(self, client: TestClient, admin_headers: dict):
        """Test listing permissions."""
        response = client.get("/api/v1/roles/permissions/all", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "permissions" in data


class TestAgentEndpoints:
    """Test agent configuration endpoints."""
    
    def test_list_agents(self, client: TestClient, admin_headers: dict):
        """Test listing agent configurations."""
        response = client.get("/api/v1/agents", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
    
    def test_list_agent_types(self, client: TestClient, admin_headers: dict):
        """Test listing agent types."""
        response = client.get("/api/v1/agents/types", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "agent_types" in data
        assert "predefined_types" in data


class TestExchangeEndpoints:
    """Test exchange management endpoints."""
    
    def test_list_exchanges(self, client: TestClient, admin_headers: dict):
        """Test listing exchanges."""
        response = client.get("/api/v1/exchanges", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data


class TestAuditEndpoints:
    """Test audit logging endpoints."""
    
    def test_get_audit_logs(self, client: TestClient, admin_headers: dict):
        """Test getting audit logs."""
        response = client.get("/api/v1/audit", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
    
    def test_list_event_types(self, client: TestClient, admin_headers: dict):
        """Test listing event types."""
        response = client.get("/api/v1/audit/event-types", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "event_types" in data
    
    def test_list_severities(self, client: TestClient, admin_headers: dict):
        """Test listing severity levels."""
        response = client.get("/api/v1/audit/severities", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "severities" in data


class TestFeatureFlagEndpoints:
    """Test feature flag endpoints."""
    
    def test_list_feature_flags(self, client: TestClient, admin_headers: dict):
        """Test listing feature flags."""
        response = client.get("/api/v1/features", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
    
    def test_list_categories(self, client: TestClient, admin_headers: dict):
        """Test listing feature flag categories."""
        response = client.get("/api/v1/features/categories", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "categories" in data


class TestMaintenanceEndpoints:
    """Test maintenance endpoints."""
    
    def test_list_maintenance_windows(self, client: TestClient, admin_headers: dict):
        """Test listing maintenance windows."""
        response = client.get("/api/v1/maintenance/windows", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
    
    def test_get_maintenance_mode(self, client: TestClient, admin_headers: dict):
        """Test getting maintenance mode status."""
        response = client.get("/api/v1/maintenance/mode", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "enabled" in data
    
    def test_list_service_health(self, client: TestClient, admin_headers: dict):
        """Test listing service health."""
        response = client.get("/api/v1/maintenance/health", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data


class TestSecretEndpoints:
    """Test secret management endpoints."""
    
    def test_list_secrets(self, client: TestClient, admin_headers: dict):
        """Test listing secrets."""
        response = client.get("/api/v1/secrets", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
    
    def test_list_expiring_secrets(self, client: TestClient, admin_headers: dict):
        """Test listing expiring secrets."""
        response = client.get("/api/v1/secrets/expiring", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data


class TestMetricsEndpoint:
    """Test Prometheus metrics endpoint."""
    
    def test_metrics(self, client: TestClient):
        """Test metrics endpoint."""
        response = client.get("/metrics")
        assert response.status_code == 200
        assert "admin_requests_total" in response.text
