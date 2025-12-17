"""
Test Configuration and Fixtures

Pytest configuration for risk service tests.
"""

import asyncio
from datetime import datetime
from decimal import Decimal
from typing import AsyncGenerator, Dict, List
from uuid import uuid4

import numpy as np
import pytest
import pytest_asyncio

from src.models import Position, VaRResult


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def sample_positions() -> List[Position]:
    """Create sample positions for testing."""
    return [
        Position(
            id=uuid4(),
            portfolio_id="test-portfolio-1",
            symbol="SOL/USDT",
            asset_class="crypto",
            quantity=Decimal("1000"),
            entry_price=Decimal("140"),
            current_price=Decimal("150"),
            market_value=Decimal("150000"),
            unrealized_pnl=Decimal("10000"),
            weight_pct=0.30,
            sector="l1",
            exchange="binance",
        ),
        Position(
            id=uuid4(),
            portfolio_id="test-portfolio-1",
            symbol="BTC/USDT",
            asset_class="crypto",
            quantity=Decimal("2"),
            entry_price=Decimal("45000"),
            current_price=Decimal("50000"),
            market_value=Decimal("100000"),
            unrealized_pnl=Decimal("10000"),
            weight_pct=0.20,
            sector="store_of_value",
            exchange="coinbase",
        ),
        Position(
            id=uuid4(),
            portfolio_id="test-portfolio-1",
            symbol="ETH/USDT",
            asset_class="crypto",
            quantity=Decimal("30"),
            entry_price=Decimal("2800"),
            current_price=Decimal("3000"),
            market_value=Decimal("90000"),
            unrealized_pnl=Decimal("6000"),
            weight_pct=0.18,
            sector="smart_contract",
            exchange="binance",
        ),
        Position(
            id=uuid4(),
            portfolio_id="test-portfolio-1",
            symbol="GLD",
            asset_class="commodity",
            quantity=Decimal("500"),
            entry_price=Decimal("180"),
            current_price=Decimal("185"),
            market_value=Decimal("92500"),
            unrealized_pnl=Decimal("2500"),
            weight_pct=0.185,
            sector="precious_metals",
            exchange="ibkr",
        ),
        Position(
            id=uuid4(),
            portfolio_id="test-portfolio-1",
            symbol="SPY",
            asset_class="equity",
            quantity=Decimal("150"),
            entry_price=Decimal("440"),
            current_price=Decimal("450"),
            market_value=Decimal("67500"),
            unrealized_pnl=Decimal("1500"),
            weight_pct=0.135,
            sector="broad_market",
            exchange="ibkr",
        ),
    ]


@pytest.fixture
def sample_returns() -> Dict[str, np.ndarray]:
    """Create sample returns data for testing."""
    np.random.seed(42)
    n_days = 252
    
    return {
        "SOL/USDT": np.random.normal(0.002, 0.04, n_days),  # High vol crypto
        "BTC/USDT": np.random.normal(0.001, 0.03, n_days),  # Medium vol crypto
        "ETH/USDT": np.random.normal(0.0015, 0.035, n_days),  # Medium-high vol
        "GLD": np.random.normal(0.0003, 0.01, n_days),  # Low vol gold
        "SPY": np.random.normal(0.0004, 0.012, n_days),  # Low vol equity
    }


@pytest.fixture
def portfolio_id() -> str:
    """Test portfolio ID."""
    return "test-portfolio-1"


@pytest.fixture
def var_result(portfolio_id: str) -> VaRResult:
    """Sample VaR result for testing."""
    return VaRResult(
        id=uuid4(),
        portfolio_id=portfolio_id,
        calculation_method="parametric",
        confidence_level=0.95,
        holding_period_days=1,
        var_amount=Decimal("25000"),
        var_pct=0.05,
        cvar_amount=Decimal("32500"),
        cvar_pct=0.065,
        expected_shortfall=Decimal("32500"),
        portfolio_volatility=0.25,
        portfolio_value=Decimal("500000"),
        position_contributions=[],
        lookback_days=252,
        data_points=252,
        calculated_at=datetime.utcnow(),
    )


@pytest_asyncio.fixture
async def var_calculator():
    """Create VaR calculator instance."""
    from src.services.var_calculator import VaRCalculator
    return VaRCalculator()


@pytest_asyncio.fixture
async def limits_manager():
    """Create limits manager instance."""
    from src.services.limits_manager import LimitsManager
    return LimitsManager()


@pytest_asyncio.fixture
async def hedging_service():
    """Create hedging service instance."""
    from src.services.hedging_service import HedgingService
    return HedgingService()


@pytest_asyncio.fixture
async def stress_testing():
    """Create stress testing service instance."""
    from src.services.stress_testing import StressTestingService
    return StressTestingService()
