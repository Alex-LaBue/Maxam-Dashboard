"""
IQ-167 V5.0 ULTRA - Authentication Service API Tests
"""

import pytest
from httpx import AsyncClient


class TestHealthEndpoints:
    """Test health check endpoints."""
    
    @pytest.mark.asyncio
    async def test_health_check(self, client: AsyncClient):
        """Test basic health check."""
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "auth-service"
    
    @pytest.mark.asyncio
    async def test_liveness_check(self, client: AsyncClient):
        """Test liveness probe."""
        response = await client.get("/live")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "alive"


class TestAuthEndpoints:
    """Test authentication endpoints."""
    
    @pytest.mark.asyncio
    async def test_login_invalid_credentials(self, client: AsyncClient):
        """Test login with invalid credentials."""
        response = await client.post(
            "/auth/login",
            json={
                "email": "nonexistent@example.com",
                "password": "wrongpassword"
            }
        )
        assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_password_validate_weak(self, client: AsyncClient):
        """Test password validation with weak password."""
        response = await client.post(
            "/auth/password/validate",
            json={"password": "weak"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is False
        assert len(data["errors"]) > 0
    
    @pytest.mark.asyncio
    async def test_password_validate_strong(self, client: AsyncClient):
        """Test password validation with strong password."""
        response = await client.post(
            "/auth/password/validate",
            json={"password": "StrongP@ssw0rd123!"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True
        assert data["strength"]["rating"] in ["good", "strong"]
    
    @pytest.mark.asyncio
    async def test_get_me_unauthorized(self, client: AsyncClient):
        """Test get current user without authentication."""
        response = await client.get("/auth/me")
        assert response.status_code == 401


class TestTokenEndpoints:
    """Test token management endpoints."""
    
    @pytest.mark.asyncio
    async def test_refresh_invalid_token(self, client: AsyncClient):
        """Test token refresh with invalid token."""
        response = await client.post(
            "/tokens/refresh",
            json={"refresh_token": "invalid_token"}
        )
        assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_verify_unauthorized(self, client: AsyncClient):
        """Test token verification without token."""
        response = await client.get("/tokens/verify")
        assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_jwks_endpoint(self, client: AsyncClient):
        """Test JWKS endpoint."""
        response = await client.get("/tokens/jwks")
        assert response.status_code == 200
        data = response.json()
        assert "keys" in data


class TestMFAEndpoints:
    """Test MFA endpoints."""
    
    @pytest.mark.asyncio
    async def test_mfa_status_unauthorized(self, client: AsyncClient):
        """Test MFA status without authentication."""
        response = await client.get("/mfa/status")
        assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_totp_remaining_time(self, client: AsyncClient):
        """Test TOTP remaining time endpoint."""
        response = await client.get("/mfa/totp/remaining-time")
        assert response.status_code == 200
        data = response.json()
        assert "remaining_seconds" in data
        assert "interval" in data


class TestSessionEndpoints:
    """Test session management endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_sessions_unauthorized(self, client: AsyncClient):
        """Test listing sessions without authentication."""
        response = await client.get("/sessions/")
        assert response.status_code == 401


class TestOAuthEndpoints:
    """Test OAuth2/OIDC endpoints."""
    
    @pytest.mark.asyncio
    async def test_openid_configuration(self, client: AsyncClient):
        """Test OpenID Connect discovery endpoint."""
        response = await client.get("/oauth/.well-known/openid-configuration")
        assert response.status_code == 200
        data = response.json()
        assert "issuer" in data
        assert "authorization_endpoint" in data
        assert "token_endpoint" in data
        assert "userinfo_endpoint" in data
    
    @pytest.mark.asyncio
    async def test_authorize_missing_params(self, client: AsyncClient):
        """Test authorization endpoint with missing params."""
        response = await client.get("/oauth/authorize")
        assert response.status_code == 422  # Validation error


class TestApiKeyEndpoints:
    """Test API key endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_api_keys_unauthorized(self, client: AsyncClient):
        """Test listing API keys without authentication."""
        response = await client.get("/api-keys/")
        assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_validate_api_key_missing(self, client: AsyncClient):
        """Test API key validation without key."""
        response = await client.post("/api-keys/validate")
        assert response.status_code == 401


class TestPermissionEndpoints:
    """Test permission endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_permissions_unauthorized(self, client: AsyncClient):
        """Test listing permissions without authentication."""
        response = await client.get("/permissions/all")
        assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_list_permission_actions(self, client: AsyncClient):
        """Test listing permission action types."""
        response = await client.get("/permissions/actions")
        assert response.status_code == 200
        data = response.json()
        assert "actions" in data


class TestMetricsEndpoint:
    """Test metrics endpoint."""
    
    @pytest.mark.asyncio
    async def test_metrics(self, client: AsyncClient):
        """Test Prometheus metrics endpoint."""
        response = await client.get("/metrics")
        assert response.status_code == 200
        assert "auth_requests_total" in response.text
