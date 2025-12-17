"""
Test Configuration and Fixtures
"""

import asyncio
from typing import AsyncGenerator, Generator
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio

from src.models import AgentType


@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture
async def mock_market_data() -> dict:
    """Mock market data for testing."""
    return {
        "symbol": "SOL/USDT",
        "price": 150.0,
        "price_change_24h_pct": 5.5,
        "volume_24h": 1e9,
        "high_24h": 155.0,
        "low_24h": 145.0,
    }


@pytest_asyncio.fixture
async def sentiment_agent():
    """Create sentiment agent for testing."""
    from src.agents.sentiment import SentimentAgent
    return SentimentAgent()


@pytest_asyncio.fixture
async def fundamental_agent():
    """Create fundamental agent for testing."""
    from src.agents.fundamental import FundamentalAgent
    return FundamentalAgent()


@pytest_asyncio.fixture
async def technical_agent():
    """Create technical agent for testing."""
    from src.agents.technical import TechnicalAgent
    return TechnicalAgent()


@pytest_asyncio.fixture
async def liquidity_agent():
    """Create liquidity agent for testing."""
    from src.agents.liquidity import LiquidityAgent
    return LiquidityAgent()


@pytest_asyncio.fixture
async def portfolio_agent():
    """Create portfolio agent for testing."""
    from src.agents.portfolio import PortfolioAgent
    return PortfolioAgent()


@pytest_asyncio.fixture
async def risk_agent():
    """Create risk agent for testing."""
    from src.agents.risk import RiskAgent
    return RiskAgent()


@pytest_asyncio.fixture
async def master_agent():
    """Create master integration agent for testing."""
    from src.agents.master import MasterIntegrationAgent
    return MasterIntegrationAgent()


@pytest_asyncio.fixture
async def all_agents(
    sentiment_agent,
    fundamental_agent,
    technical_agent,
    liquidity_agent,
    portfolio_agent,
    risk_agent,
    master_agent,
):
    """Create all agents for testing."""
    return {
        AgentType.SENTIMENT: sentiment_agent,
        AgentType.FUNDAMENTAL: fundamental_agent,
        AgentType.TECHNICAL: technical_agent,
        AgentType.LIQUIDITY: liquidity_agent,
        AgentType.PORTFOLIO: portfolio_agent,
        AgentType.RISK: risk_agent,
        AgentType.MASTER: master_agent,
    }
