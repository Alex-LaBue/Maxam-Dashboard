"""
Test fixtures and configuration for backtesting service tests.
"""
import asyncio
from datetime import datetime, timedelta
from typing import AsyncGenerator
from uuid import uuid4

import numpy as np
import pandas as pd
import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from src.core.database import Base, get_session
from src.engine.backtest_engine import BacktestEngine, OHLCV
from main import app


# Test database URL
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def setup_database():
    """Setup test database."""
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield engine
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(setup_database) -> AsyncGenerator[AsyncSession, None]:
    """Get database session for tests."""
    async_session = async_sessionmaker(
        setup_database,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    
    async with async_session() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def client(db_session) -> AsyncGenerator[AsyncClient, None]:
    """Get test client with database override."""
    async def override_get_session():
        yield db_session
    
    app.dependency_overrides[get_session] = override_get_session
    
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac
    
    app.dependency_overrides.clear()


@pytest.fixture
def user_id() -> str:
    """Generate test user ID."""
    return str(uuid4())


@pytest.fixture
def sample_ohlcv_data() -> pd.DataFrame:
    """Generate sample OHLCV data."""
    n_bars = 500
    start_date = datetime(2024, 1, 1)
    
    np.random.seed(42)
    returns = np.random.normal(0.0001, 0.02, n_bars)
    prices = 100 * np.exp(np.cumsum(returns))
    
    data = []
    for i, price in enumerate(prices):
        timestamp = start_date + timedelta(hours=i)
        high_var = abs(np.random.normal(0, 0.01))
        low_var = abs(np.random.normal(0, 0.01))
        
        open_price = prices[i - 1] if i > 0 else 100
        close_price = price
        high_price = max(open_price, close_price) * (1 + high_var)
        low_price = min(open_price, close_price) * (1 - low_var)
        volume = np.random.exponential(1000000)
        
        data.append({
            "timestamp": timestamp,
            "open": open_price,
            "high": high_price,
            "low": low_price,
            "close": close_price,
            "volume": volume,
        })
    
    return pd.DataFrame(data)


@pytest.fixture
def backtest_engine() -> BacktestEngine:
    """Create backtest engine instance."""
    return BacktestEngine(
        initial_capital=100000.0,
        commission_rate=0.001,
        slippage_rate=0.0005,
    )


@pytest.fixture
def create_backtest_request() -> dict:
    """Sample backtest creation request."""
    return {
        "name": "Test Backtest",
        "description": "Test description",
        "strategy_type": "momentum",
        "strategy_name": "sma_crossover",
        "strategy_config": {
            "fast_period": 10,
            "slow_period": 30,
        },
        "symbols": ["BTCUSDT"],
        "exchange": "binance",
        "timeframe": "1h",
        "start_date": "2024-01-01T00:00:00",
        "end_date": "2024-03-01T00:00:00",
        "initial_capital": 100000.0,
        "commission_rate": 0.001,
        "slippage_rate": 0.0005,
    }


@pytest.fixture
def optimization_request() -> dict:
    """Sample optimization request."""
    return {
        "strategy_type": "momentum",
        "strategy_name": "sma_crossover",
        "base_config": {"position_size": 0.95},
        "symbols": ["BTCUSDT"],
        "exchange": "binance",
        "timeframe": "1h",
        "start_date": "2024-01-01T00:00:00",
        "end_date": "2024-02-01T00:00:00",
        "initial_capital": 100000.0,
        "optimization_metric": "sharpe_ratio",
        "optimization_method": "grid",
        "parameter_space": [
            {
                "name": "fast_period",
                "min_value": 5,
                "max_value": 20,
                "step": 5,
            },
            {
                "name": "slow_period",
                "min_value": 20,
                "max_value": 50,
                "step": 10,
            },
        ],
        "max_iterations": 16,
    }


@pytest.fixture
def strategy_request() -> dict:
    """Sample strategy save request."""
    return {
        "name": "My Custom Strategy",
        "description": "A custom momentum strategy",
        "strategy_type": "momentum",
        "config": {
            "lookback_period": 20,
            "momentum_threshold": 0.01,
        },
        "default_symbols": ["BTCUSDT", "ETHUSDT"],
        "default_timeframe": "1h",
        "default_stop_loss": 0.05,
        "default_take_profit": 0.1,
        "is_public": False,
        "tags": ["momentum", "crypto"],
    }
