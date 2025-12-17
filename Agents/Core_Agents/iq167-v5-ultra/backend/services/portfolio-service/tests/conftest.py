"""
Test Fixtures

Pytest fixtures for portfolio service tests.
"""

import asyncio
from datetime import datetime
from decimal import Decimal
from typing import AsyncGenerator, Generator
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from src.core.database import Base
from src.models import (
    AssetClass,
    Portfolio,
    PortfolioCreate,
    PortfolioType,
    Position,
    PositionCreate,
    PositionSide,
    Transaction,
    TransactionCreate,
    TransactionType,
)


# =============================================================================
# Event Loop
# =============================================================================

@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


# =============================================================================
# Database Fixtures
# =============================================================================

@pytest_asyncio.fixture
async def db_engine():
    """Create test database engine."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
    )
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield engine
    
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create test database session."""
    session_factory = async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    
    async with session_factory() as session:
        yield session


# =============================================================================
# Test Data Fixtures
# =============================================================================

@pytest.fixture
def owner_id():
    """Generate owner ID."""
    return uuid4()


@pytest.fixture
def portfolio_create_data() -> PortfolioCreate:
    """Sample portfolio creation data."""
    return PortfolioCreate(
        name="Test Portfolio",
        description="Test portfolio for unit tests",
        portfolio_type=PortfolioType.TRADING,
        base_currency="USD",
        initial_capital=Decimal("1000000"),
        is_paper=False,
        management_fee_pct=Decimal("0.02"),
        performance_fee_pct=Decimal("0.20"),
    )


@pytest.fixture
def sample_portfolio(owner_id) -> Portfolio:
    """Sample portfolio object."""
    return Portfolio(
        id=uuid4(),
        name="Test Portfolio",
        description="Test portfolio",
        owner_id=owner_id,
        portfolio_type="trading",
        base_currency="USD",
        is_active=True,
        is_paper=False,
        initial_capital=Decimal("1000000"),
        current_nav=Decimal("1150000"),
        high_water_mark=Decimal("1200000"),
        management_fee_pct=Decimal("0.02"),
        performance_fee_pct=Decimal("0.20"),
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )


@pytest.fixture
def position_create_data() -> PositionCreate:
    """Sample position creation data."""
    return PositionCreate(
        symbol="SOL",
        asset_class=AssetClass.CRYPTO,
        asset_subclass="l1",
        side=PositionSide.LONG,
        quantity=Decimal("1000"),
        entry_price=Decimal("100.50"),
        sector="Layer 1",
        exchange="Jupiter",
    )


@pytest.fixture
def sample_position(sample_portfolio) -> Position:
    """Sample position object."""
    return Position(
        id=uuid4(),
        portfolio_id=sample_portfolio.id,
        symbol="SOL",
        asset_class="crypto",
        asset_subclass="l1",
        side="long",
        quantity=Decimal("1000"),
        average_entry_price=Decimal("100.50"),
        current_price=Decimal("125.75"),
        market_value=Decimal("125750"),
        cost_basis=Decimal("100500"),
        unrealized_pnl=Decimal("25250"),
        unrealized_pnl_pct=Decimal("25.12"),
        realized_pnl=Decimal("0"),
        weight_pct=Decimal("10.93"),
        sector="Layer 1",
        exchange="Jupiter",
        custodian=None,
        is_open=True,
        opened_at=datetime.utcnow(),
        closed_at=None,
        updated_at=datetime.utcnow(),
    )


@pytest.fixture
def sample_positions() -> list:
    """Sample list of positions."""
    portfolio_id = uuid4()
    now = datetime.utcnow()
    
    return [
        Position(
            id=uuid4(),
            portfolio_id=portfolio_id,
            symbol="SOL",
            asset_class="crypto",
            asset_subclass="l1",
            side="long",
            quantity=Decimal("1000"),
            average_entry_price=Decimal("100"),
            current_price=Decimal("125"),
            market_value=Decimal("125000"),
            cost_basis=Decimal("100000"),
            unrealized_pnl=Decimal("25000"),
            unrealized_pnl_pct=Decimal("25"),
            realized_pnl=Decimal("0"),
            weight_pct=Decimal("50"),
            is_open=True,
            opened_at=now,
            updated_at=now,
        ),
        Position(
            id=uuid4(),
            portfolio_id=portfolio_id,
            symbol="BTC",
            asset_class="crypto",
            asset_subclass="l1",
            side="long",
            quantity=Decimal("2"),
            average_entry_price=Decimal("40000"),
            current_price=Decimal("45000"),
            market_value=Decimal("90000"),
            cost_basis=Decimal("80000"),
            unrealized_pnl=Decimal("10000"),
            unrealized_pnl_pct=Decimal("12.5"),
            realized_pnl=Decimal("0"),
            weight_pct=Decimal("36"),
            is_open=True,
            opened_at=now,
            updated_at=now,
        ),
        Position(
            id=uuid4(),
            portfolio_id=portfolio_id,
            symbol="ETH",
            asset_class="crypto",
            asset_subclass="l1",
            side="long",
            quantity=Decimal("15"),
            average_entry_price=Decimal("2500"),
            current_price=Decimal("2300"),
            market_value=Decimal("34500"),
            cost_basis=Decimal("37500"),
            unrealized_pnl=Decimal("-3000"),
            unrealized_pnl_pct=Decimal("-8"),
            realized_pnl=Decimal("0"),
            weight_pct=Decimal("14"),
            is_open=True,
            opened_at=now,
            updated_at=now,
        ),
    ]


@pytest.fixture
def transaction_create_data() -> TransactionCreate:
    """Sample transaction creation data."""
    return TransactionCreate(
        transaction_type=TransactionType.BUY,
        symbol="SOL",
        side=PositionSide.LONG,
        quantity=Decimal("100"),
        price=Decimal("100.50"),
        fee=Decimal("10.05"),
        exchange="Jupiter",
    )


@pytest.fixture
def sample_transaction(sample_portfolio, sample_position) -> Transaction:
    """Sample transaction object."""
    return Transaction(
        id=uuid4(),
        portfolio_id=sample_portfolio.id,
        position_id=sample_position.id,
        transaction_type="buy",
        symbol="SOL",
        side="long",
        quantity=Decimal("100"),
        price=Decimal("100.50"),
        amount=Decimal("10050"),
        fee=Decimal("10.05"),
        net_amount=Decimal("10039.95"),
        realized_pnl=Decimal("0"),
        order_id=None,
        external_id=None,
        exchange="Jupiter",
        notes=None,
        metadata={},
        executed_at=datetime.utcnow(),
        created_at=datetime.utcnow(),
    )


@pytest.fixture
def nav_history_data() -> list:
    """Sample NAV history data."""
    from datetime import timedelta
    
    base_nav = 1000000
    data = []
    
    for i in range(30):
        # Simulate some variation
        daily_return = 0.002 if i % 3 != 0 else -0.001
        nav = base_nav * (1 + daily_return * i)
        
        data.append({
            "nav": nav,
            "date": datetime.utcnow() - timedelta(days=30-i),
        })
    
    return data


@pytest.fixture
def price_data() -> dict:
    """Sample price data."""
    return {
        "SOL": Decimal("125.75"),
        "BTC": Decimal("45000"),
        "ETH": Decimal("2300"),
        "XRP": Decimal("0.55"),
        "ADA": Decimal("0.45"),
    }
