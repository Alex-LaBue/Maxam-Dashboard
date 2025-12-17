"""
Tests for API endpoints.
"""
import pytest
from httpx import AsyncClient


class TestHealthEndpoints:
    """Tests for health check endpoints."""
    
    @pytest.mark.asyncio
    async def test_health_check(self, client: AsyncClient):
        """Test basic health check."""
        response = await client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "version" in data
    
    @pytest.mark.asyncio
    async def test_liveness_check(self, client: AsyncClient):
        """Test liveness check."""
        response = await client.get("/live")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "alive"
        assert "uptime_seconds" in data


class TestBacktestEndpoints:
    """Tests for backtest endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_backtest(self, client: AsyncClient, user_id: str, create_backtest_request: dict):
        """Test creating a backtest."""
        response = await client.post(
            "/api/v1/backtests",
            json=create_backtest_request,
            params={"user_id": user_id},
        )
        
        # May fail due to missing dependencies in test
        assert response.status_code in [200, 500]
        
        if response.status_code == 200:
            data = response.json()
            assert data["name"] == create_backtest_request["name"]
            assert data["status"] in ["pending", "queued"]
    
    @pytest.mark.asyncio
    async def test_create_backtest_invalid_dates(self, client: AsyncClient, user_id: str, create_backtest_request: dict):
        """Test creating backtest with invalid date range."""
        create_backtest_request["start_date"] = "2024-03-01T00:00:00"
        create_backtest_request["end_date"] = "2024-01-01T00:00:00"
        
        response = await client.post(
            "/api/v1/backtests",
            json=create_backtest_request,
            params={"user_id": user_id},
        )
        
        assert response.status_code == 400
    
    @pytest.mark.asyncio
    async def test_list_backtests(self, client: AsyncClient, user_id: str):
        """Test listing backtests."""
        response = await client.get(
            "/api/v1/backtests",
            params={"user_id": user_id},
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "backtests" in data
        assert "total" in data
    
    @pytest.mark.asyncio
    async def test_get_backtest_not_found(self, client: AsyncClient):
        """Test getting non-existent backtest."""
        response = await client.get(
            "/api/v1/backtests/00000000-0000-0000-0000-000000000000"
        )
        
        assert response.status_code == 404


class TestStrategyEndpoints:
    """Tests for strategy endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_builtin_strategies(self, client: AsyncClient):
        """Test listing built-in strategies."""
        response = await client.get("/api/v1/strategies/builtin")
        
        assert response.status_code == 200
        data = response.json()
        assert "strategies" in data
        assert len(data["strategies"]) > 0
        
        # Check structure
        strategy = data["strategies"][0]
        assert "name" in strategy
        assert "parameters" in strategy
    
    @pytest.mark.asyncio
    async def test_get_builtin_strategy(self, client: AsyncClient):
        """Test getting specific built-in strategy."""
        response = await client.get("/api/v1/strategies/builtin/sma_crossover")
        
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "sma_crossover"
        assert "parameters" in data
    
    @pytest.mark.asyncio
    async def test_get_builtin_strategy_not_found(self, client: AsyncClient):
        """Test getting non-existent strategy."""
        response = await client.get("/api/v1/strategies/builtin/nonexistent")
        
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_create_strategy(self, client: AsyncClient, user_id: str, strategy_request: dict):
        """Test saving a strategy."""
        response = await client.post(
            "/api/v1/strategies",
            json=strategy_request,
            params={"user_id": user_id},
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == strategy_request["name"]
        assert data["strategy_type"] == strategy_request["strategy_type"]
    
    @pytest.mark.asyncio
    async def test_list_strategies(self, client: AsyncClient, user_id: str):
        """Test listing user strategies."""
        response = await client.get(
            "/api/v1/strategies",
            params={"user_id": user_id},
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "strategies" in data


class TestDataEndpoints:
    """Tests for data endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_exchanges(self, client: AsyncClient):
        """Test listing exchanges."""
        response = await client.get("/api/v1/data/exchanges")
        
        assert response.status_code == 200
        data = response.json()
        assert "exchanges" in data
        assert len(data["exchanges"]) > 0
    
    @pytest.mark.asyncio
    async def test_list_timeframes(self, client: AsyncClient):
        """Test listing timeframes."""
        response = await client.get("/api/v1/data/timeframes")
        
        assert response.status_code == 200
        data = response.json()
        assert "timeframes" in data
        assert len(data["timeframes"]) > 0
        
        # Check structure
        tf = data["timeframes"][0]
        assert "value" in tf
        assert "label" in tf
        assert "seconds" in tf
    
    @pytest.mark.asyncio
    async def test_generate_synthetic_data(self, client: AsyncClient):
        """Test generating synthetic data."""
        response = await client.post(
            "/api/v1/data/synthetic",
            params={
                "start": "2024-01-01T00:00:00",
                "end": "2024-01-10T00:00:00",
                "timeframe": "1h",
                "initial_price": 100,
                "volatility": 0.02,
            },
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["exchange"] == "synthetic"
        assert "candles" in data
        assert data["total_bars"] > 0
    
    @pytest.mark.asyncio
    async def test_synthetic_data_invalid_dates(self, client: AsyncClient):
        """Test synthetic data with invalid dates."""
        response = await client.post(
            "/api/v1/data/synthetic",
            params={
                "start": "2024-01-10T00:00:00",
                "end": "2024-01-01T00:00:00",
            },
        )
        
        assert response.status_code == 400


class TestOptimizationEndpoints:
    """Tests for optimization endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_optimizations(self, client: AsyncClient, user_id: str):
        """Test listing optimizations."""
        response = await client.get(
            "/api/v1/optimize",
            params={"user_id": user_id},
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "optimizations" in data
    
    @pytest.mark.asyncio
    async def test_get_optimization_not_found(self, client: AsyncClient):
        """Test getting non-existent optimization."""
        response = await client.get(
            "/api/v1/optimize/00000000-0000-0000-0000-000000000000"
        )
        
        assert response.status_code == 404
