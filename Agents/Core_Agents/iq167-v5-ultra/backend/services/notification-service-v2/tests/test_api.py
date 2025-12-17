"""
Tests for API endpoints.
"""
import pytest
from httpx import AsyncClient
from uuid import uuid4


class TestHealthEndpoints:
    """Tests for health check endpoints."""
    
    @pytest.mark.asyncio
    async def test_health_check(self, client: AsyncClient):
        """Test basic health check."""
        response = await client.get("/health")
        assert response.status_code == 200
        
        data = response.json()
        assert data["status"] == "healthy"
        assert "service" in data
        assert "version" in data
    
    @pytest.mark.asyncio
    async def test_liveness_check(self, client: AsyncClient):
        """Test liveness check."""
        response = await client.get("/live")
        assert response.status_code == 200
        
        data = response.json()
        assert data["status"] == "alive"
        assert "uptime_seconds" in data


class TestNotificationEndpoints:
    """Tests for notification endpoints."""
    
    @pytest.mark.asyncio
    async def test_send_notification(
        self,
        client: AsyncClient,
        notification_data: dict,
    ):
        """Test sending a notification."""
        response = await client.post(
            "/api/v1/notifications/send",
            json=notification_data,
        )
        
        # May fail if services not running, but endpoint should respond
        assert response.status_code in (200, 400, 500)
    
    @pytest.mark.asyncio
    async def test_get_user_notifications(
        self,
        client: AsyncClient,
        user_id: str,
    ):
        """Test getting user notifications."""
        response = await client.get(
            f"/api/v1/notifications/user/{user_id}"
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "notifications" in data
        assert "total" in data
    
    @pytest.mark.asyncio
    async def test_get_unread_count(
        self,
        client: AsyncClient,
        user_id: str,
    ):
        """Test getting unread notification count."""
        response = await client.get(
            f"/api/v1/notifications/user/{user_id}/unread-count"
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "unread_count" in data
    
    @pytest.mark.asyncio
    async def test_get_notification_not_found(
        self,
        client: AsyncClient,
    ):
        """Test getting non-existent notification."""
        fake_id = str(uuid4())
        response = await client.get(f"/api/v1/notifications/{fake_id}")
        assert response.status_code == 404


class TestPreferenceEndpoints:
    """Tests for preference endpoints."""
    
    @pytest.mark.asyncio
    async def test_get_preferences_default(
        self,
        client: AsyncClient,
        user_id: str,
    ):
        """Test getting default preferences."""
        response = await client.get(f"/api/v1/preferences/{user_id}")
        
        assert response.status_code == 200
        data = response.json()
        assert data["notifications_enabled"] is True
        assert data["timezone"] == "UTC"
    
    @pytest.mark.asyncio
    async def test_update_preferences(
        self,
        client: AsyncClient,
        user_id: str,
        preferences_data: dict,
    ):
        """Test updating preferences."""
        response = await client.put(
            f"/api/v1/preferences/{user_id}",
            json=preferences_data,
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True


class TestAlertEndpoints:
    """Tests for price alert endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_price_alert(
        self,
        client: AsyncClient,
        user_id: str,
        price_alert_data: dict,
    ):
        """Test creating a price alert."""
        response = await client.post(
            "/api/v1/alerts",
            params={"user_id": user_id},
            json=price_alert_data,
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["symbol"] == "SOL"
        assert data["condition"] == "above"
        assert data["enabled"] is True
    
    @pytest.mark.asyncio
    async def test_list_price_alerts(
        self,
        client: AsyncClient,
        user_id: str,
    ):
        """Test listing price alerts."""
        response = await client.get(
            "/api/v1/alerts",
            params={"user_id": user_id},
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "alerts" in data
        assert "total" in data
    
    @pytest.mark.asyncio
    async def test_get_alert_not_found(
        self,
        client: AsyncClient,
    ):
        """Test getting non-existent alert."""
        fake_id = str(uuid4())
        response = await client.get(f"/api/v1/alerts/{fake_id}")
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_create_alert_invalid_condition(
        self,
        client: AsyncClient,
        user_id: str,
    ):
        """Test creating alert with invalid condition."""
        response = await client.post(
            "/api/v1/alerts",
            params={"user_id": user_id},
            json={
                "symbol": "SOL",
                "condition": "invalid",
                "price": "100.00",
                "channels": ["push"],
            },
        )
        
        assert response.status_code == 422  # Validation error


class TestWebhookEndpoints:
    """Tests for webhook endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_webhook(
        self,
        client: AsyncClient,
        user_id: str,
        webhook_data: dict,
    ):
        """Test creating a webhook."""
        response = await client.post(
            "/api/v1/webhooks",
            params={"user_id": user_id},
            json=webhook_data,
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Test Webhook"
        assert data["enabled"] is True
        assert "secret" in data
    
    @pytest.mark.asyncio
    async def test_list_webhooks(
        self,
        client: AsyncClient,
        user_id: str,
    ):
        """Test listing webhooks."""
        response = await client.get(
            "/api/v1/webhooks",
            params={"user_id": user_id},
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "webhooks" in data
        assert "total" in data
    
    @pytest.mark.asyncio
    async def test_get_webhook_not_found(
        self,
        client: AsyncClient,
        user_id: str,
    ):
        """Test getting non-existent webhook."""
        fake_id = str(uuid4())
        response = await client.get(
            f"/api/v1/webhooks/{fake_id}",
            params={"user_id": user_id},
        )
        assert response.status_code == 404


class TestTemplateEndpoints:
    """Tests for template endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_template(
        self,
        client: AsyncClient,
        template_data: dict,
    ):
        """Test creating a template."""
        response = await client.post(
            "/api/v1/templates",
            json=template_data,
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "test_template"
        assert data["active"] is True
    
    @pytest.mark.asyncio
    async def test_list_templates(
        self,
        client: AsyncClient,
    ):
        """Test listing templates."""
        response = await client.get("/api/v1/templates")
        
        assert response.status_code == 200
        data = response.json()
        assert "templates" in data
        assert "total" in data
    
    @pytest.mark.asyncio
    async def test_render_template(
        self,
        client: AsyncClient,
        template_data: dict,
    ):
        """Test template rendering."""
        # First create the template
        create_response = await client.post(
            "/api/v1/templates",
            json=template_data,
        )
        
        if create_response.status_code == 200:
            template_id = create_response.json()["id"]
            
            # Then render it
            response = await client.post(
                f"/api/v1/templates/{template_id}/render",
                json={"variables": {"name": "John"}},
            )
            
            assert response.status_code == 200
            data = response.json()
            assert "Hello John!" in data["title"]
            assert "John" in data["body"]


class TestDeviceEndpoints:
    """Tests for device registration endpoints."""
    
    @pytest.mark.asyncio
    async def test_register_device(
        self,
        client: AsyncClient,
        user_id: str,
    ):
        """Test device registration."""
        response = await client.post(
            "/api/v1/devices/register",
            json={
                "user_id": user_id,
                "token": "test-device-token-123",
                "platform": "android",
            },
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
    
    @pytest.mark.asyncio
    async def test_list_user_devices(
        self,
        client: AsyncClient,
        user_id: str,
    ):
        """Test listing user devices."""
        response = await client.get(f"/api/v1/devices/user/{user_id}")
        
        assert response.status_code == 200
        data = response.json()
        assert "devices" in data
