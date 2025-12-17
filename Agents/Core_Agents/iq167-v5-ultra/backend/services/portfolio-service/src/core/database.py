"""
Database Module

Async PostgreSQL database connection and ORM models.
"""

from datetime import datetime
from decimal import Decimal
from typing import AsyncGenerator, Optional
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, relationship

from src.core.config import settings

# Global engine and session factory
_engine: Optional[AsyncEngine] = None
_session_factory: Optional[async_sessionmaker[AsyncSession]] = None


class Base(DeclarativeBase):
    """Base class for all database models."""
    pass


# =============================================================================
# Database Models
# =============================================================================

class PortfolioModel(Base):
    """Portfolio database model."""
    
    __tablename__ = "portfolios"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    owner_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    
    # Portfolio type
    portfolio_type = Column(String(50), default="trading")  # trading, investment, hedge
    base_currency = Column(String(10), default="USD")
    
    # Status
    is_active = Column(Boolean, default=True)
    is_paper = Column(Boolean, default=False)  # Paper trading portfolio
    
    # NAV and Performance
    initial_capital = Column(Numeric(20, 8), default=0)
    current_nav = Column(Numeric(20, 8), default=0)
    high_water_mark = Column(Numeric(20, 8), default=0)
    
    # Fee structure
    management_fee_pct = Column(Numeric(10, 6), default=0.02)
    performance_fee_pct = Column(Numeric(10, 6), default=0.20)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    positions = relationship("PositionModel", back_populates="portfolio", lazy="selectin")
    transactions = relationship("TransactionModel", back_populates="portfolio", lazy="selectin")
    nav_history = relationship("NAVHistoryModel", back_populates="portfolio", lazy="selectin")
    
    # Indexes
    __table_args__ = (
        Index("idx_portfolio_owner", "owner_id"),
        Index("idx_portfolio_active", "is_active"),
    )


class PositionModel(Base):
    """Position database model."""
    
    __tablename__ = "positions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    portfolio_id = Column(UUID(as_uuid=True), ForeignKey("portfolios.id"), nullable=False)
    
    # Asset identification
    symbol = Column(String(50), nullable=False)
    asset_class = Column(String(50), nullable=False)  # crypto, equity, fixed_income, commodity
    asset_subclass = Column(String(50), nullable=True)  # l1, defi, etf, etc.
    
    # Position details
    side = Column(String(10), default="long")  # long, short
    quantity = Column(Numeric(30, 18), default=0)
    average_entry_price = Column(Numeric(30, 18), default=0)
    current_price = Column(Numeric(30, 18), default=0)
    
    # Calculated values
    market_value = Column(Numeric(20, 8), default=0)
    cost_basis = Column(Numeric(20, 8), default=0)
    unrealized_pnl = Column(Numeric(20, 8), default=0)
    unrealized_pnl_pct = Column(Numeric(10, 6), default=0)
    realized_pnl = Column(Numeric(20, 8), default=0)
    
    # Weight
    weight_pct = Column(Numeric(10, 6), default=0)
    
    # Metadata
    sector = Column(String(100), nullable=True)
    exchange = Column(String(50), nullable=True)
    custodian = Column(String(50), nullable=True)
    
    # Status
    is_open = Column(Boolean, default=True)
    opened_at = Column(DateTime, default=datetime.utcnow)
    closed_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    portfolio = relationship("PortfolioModel", back_populates="positions")
    lots = relationship("TaxLotModel", back_populates="position", lazy="selectin")
    
    # Indexes
    __table_args__ = (
        Index("idx_position_portfolio", "portfolio_id"),
        Index("idx_position_symbol", "symbol"),
        Index("idx_position_open", "is_open"),
        UniqueConstraint("portfolio_id", "symbol", "side", name="uq_position_symbol_side"),
    )


class TransactionModel(Base):
    """Transaction database model."""
    
    __tablename__ = "transactions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    portfolio_id = Column(UUID(as_uuid=True), ForeignKey("portfolios.id"), nullable=False)
    position_id = Column(UUID(as_uuid=True), ForeignKey("positions.id"), nullable=True)
    
    # Transaction details
    transaction_type = Column(String(50), nullable=False)  # buy, sell, deposit, withdrawal, fee, dividend
    symbol = Column(String(50), nullable=True)
    side = Column(String(10), nullable=True)  # buy, sell
    
    # Amounts
    quantity = Column(Numeric(30, 18), default=0)
    price = Column(Numeric(30, 18), default=0)
    amount = Column(Numeric(20, 8), default=0)  # quantity * price
    fee = Column(Numeric(20, 8), default=0)
    net_amount = Column(Numeric(20, 8), default=0)  # amount - fee
    
    # P&L (for sell transactions)
    realized_pnl = Column(Numeric(20, 8), default=0)
    
    # Reference
    order_id = Column(UUID(as_uuid=True), nullable=True)
    external_id = Column(String(100), nullable=True)
    
    # Metadata
    exchange = Column(String(50), nullable=True)
    notes = Column(Text, nullable=True)
    metadata = Column(JSONB, default=dict)
    
    # Timestamps
    executed_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    portfolio = relationship("PortfolioModel", back_populates="transactions")
    
    # Indexes
    __table_args__ = (
        Index("idx_transaction_portfolio", "portfolio_id"),
        Index("idx_transaction_symbol", "symbol"),
        Index("idx_transaction_type", "transaction_type"),
        Index("idx_transaction_executed", "executed_at"),
    )


class TaxLotModel(Base):
    """Tax lot for FIFO/LIFO/specific lot tracking."""
    
    __tablename__ = "tax_lots"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    position_id = Column(UUID(as_uuid=True), ForeignKey("positions.id"), nullable=False)
    transaction_id = Column(UUID(as_uuid=True), ForeignKey("transactions.id"), nullable=True)
    
    # Lot details
    quantity = Column(Numeric(30, 18), nullable=False)
    remaining_quantity = Column(Numeric(30, 18), nullable=False)
    cost_per_unit = Column(Numeric(30, 18), nullable=False)
    total_cost = Column(Numeric(20, 8), nullable=False)
    
    # Status
    is_closed = Column(Boolean, default=False)
    acquired_at = Column(DateTime, nullable=False)
    closed_at = Column(DateTime, nullable=True)
    
    # P&L when closed
    realized_pnl = Column(Numeric(20, 8), default=0)
    
    # Relationships
    position = relationship("PositionModel", back_populates="lots")
    
    # Indexes
    __table_args__ = (
        Index("idx_lot_position", "position_id"),
        Index("idx_lot_open", "is_closed"),
    )


class NAVHistoryModel(Base):
    """NAV history for performance tracking."""
    
    __tablename__ = "nav_history"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    portfolio_id = Column(UUID(as_uuid=True), ForeignKey("portfolios.id"), nullable=False)
    
    # NAV data
    nav = Column(Numeric(20, 8), nullable=False)
    total_value = Column(Numeric(20, 8), nullable=False)
    cash_balance = Column(Numeric(20, 8), default=0)
    positions_value = Column(Numeric(20, 8), default=0)
    
    # P&L
    daily_pnl = Column(Numeric(20, 8), default=0)
    daily_pnl_pct = Column(Numeric(10, 6), default=0)
    cumulative_pnl = Column(Numeric(20, 8), default=0)
    cumulative_pnl_pct = Column(Numeric(10, 6), default=0)
    
    # Metrics
    positions_count = Column(Integer, default=0)
    
    # Timestamp
    recorded_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    
    # Relationships
    portfolio = relationship("PortfolioModel", back_populates="nav_history")
    
    # Indexes
    __table_args__ = (
        Index("idx_nav_portfolio", "portfolio_id"),
        Index("idx_nav_recorded", "recorded_at"),
    )


class PerformanceMetricsModel(Base):
    """Performance metrics snapshot."""
    
    __tablename__ = "performance_metrics"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    portfolio_id = Column(UUID(as_uuid=True), ForeignKey("portfolios.id"), nullable=False)
    
    # Period
    period_type = Column(String(20), nullable=False)  # daily, weekly, monthly, yearly, all_time
    period_start = Column(DateTime, nullable=False)
    period_end = Column(DateTime, nullable=False)
    
    # Returns
    total_return_pct = Column(Numeric(10, 6), default=0)
    annualized_return_pct = Column(Numeric(10, 6), default=0)
    
    # Risk metrics
    volatility = Column(Numeric(10, 6), default=0)
    sharpe_ratio = Column(Numeric(10, 6), default=0)
    sortino_ratio = Column(Numeric(10, 6), default=0)
    max_drawdown_pct = Column(Numeric(10, 6), default=0)
    
    # Win/Loss
    win_rate = Column(Numeric(10, 6), default=0)
    profit_factor = Column(Numeric(10, 6), default=0)
    
    # Trade stats
    total_trades = Column(Integer, default=0)
    winning_trades = Column(Integer, default=0)
    losing_trades = Column(Integer, default=0)
    
    # Timestamp
    calculated_at = Column(DateTime, default=datetime.utcnow)
    
    # Indexes
    __table_args__ = (
        Index("idx_perf_portfolio", "portfolio_id"),
        Index("idx_perf_period", "period_type"),
    )


# =============================================================================
# Database Functions
# =============================================================================

async def init_db() -> None:
    """Initialize database connection."""
    global _engine, _session_factory
    
    _engine = create_async_engine(
        settings.database_url,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_pre_ping=True,
        echo=settings.debug,
    )
    
    _session_factory = async_sessionmaker(
        bind=_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    
    # Create tables
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    """Close database connection."""
    global _engine
    if _engine:
        await _engine.dispose()
        _engine = None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Get database session."""
    if _session_factory is None:
        raise RuntimeError("Database not initialized")
    
    async with _session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Get session factory for direct use."""
    if _session_factory is None:
        raise RuntimeError("Database not initialized")
    return _session_factory
