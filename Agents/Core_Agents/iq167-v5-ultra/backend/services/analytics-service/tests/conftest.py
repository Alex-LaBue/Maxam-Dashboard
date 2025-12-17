"""
Test configuration and fixtures for analytics service.
"""
import asyncio
import os
from datetime import datetime, date, timedelta
from typing import AsyncGenerator, Generator
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

# Set test environment
os.environ["ENVIRONMENT"] = "test"
os.environ["DEBUG"] = "true"
os.environ["DATABASE_URL"] = "postgresql://postgres:postgres@localhost:5432/analytics_test"
os.environ["REDIS_URL"] = "redis://localhost:6379/15"


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create event loop for session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def setup_database():
    """Setup test database."""
    from src.core.database import Base, engine
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def db_session(setup_database) -> AsyncGenerator[AsyncSession, None]:
    """Get database session for tests."""
    from src.core.database import async_session_factory
    
    async with async_session_factory() as session:
        yield session


@pytest.fixture
def client() -> TestClient:
    """Get test client."""
    from main import app
    return TestClient(app)


@pytest_asyncio.fixture
async def async_client() -> AsyncGenerator[AsyncClient, None]:
    """Get async test client."""
    from main import app
    
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac


@pytest.fixture
def user_id() -> str:
    """Generate test user ID."""
    return str(uuid4())


@pytest.fixture
def sample_equity_data():
    """Generate sample equity curve data."""
    import random
    
    base_equity = 100000
    data = []
    current_equity = base_equity
    
    for i in range(100):
        # Random walk with slight upward bias
        change = random.gauss(0.001, 0.02)
        current_equity = current_equity * (1 + change)
        
        data.append({
            "timestamp": datetime.utcnow() - timedelta(days=100-i),
            "equity": current_equity,
            "cash": current_equity * 0.1,
            "positions_value": current_equity * 0.9,
        })
    
    return data


@pytest.fixture
def sample_trades():
    """Generate sample trade data."""
    import random
    
    symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    trades = []
    
    for i in range(50):
        symbol = random.choice(symbols)
        side = random.choice(["buy", "sell"])
        pnl = random.gauss(100, 500)
        
        trades.append({
            "trade_id": str(uuid4()),
            "symbol": symbol,
            "side": side,
            "entry_time": datetime.utcnow() - timedelta(hours=random.randint(1, 1000)),
            "exit_time": datetime.utcnow() - timedelta(hours=random.randint(0, 500)),
            "pnl": pnl,
            "pnl_pct": pnl / 10000,
            "fees": abs(pnl) * 0.001,
        })
    
    return trades


@pytest.fixture
def performance_request():
    """Sample performance request data."""
    return {
        "user_id": str(uuid4()),
        "period_days": 30,
    }


@pytest.fixture
def create_report_request():
    """Sample create report request."""
    return {
        "name": "Test Performance Report",
        "report_type": "performance",
        "format": "pdf",
        "period_start": str(date.today() - timedelta(days=30)),
        "period_end": str(date.today()),
        "config": {"include_charts": True},
    }


@pytest.fixture
def create_alert_request():
    """Sample create alert request."""
    return {
        "name": "High Drawdown Alert",
        "metric_name": "current_drawdown",
        "condition": "above",
        "threshold": 0.10,
        "notify_channels": ["in_app", "email"],
        "cooldown_minutes": 60,
    }
