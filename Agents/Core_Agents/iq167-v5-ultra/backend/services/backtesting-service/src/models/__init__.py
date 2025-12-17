"""
Database models for backtesting service.
"""
import enum
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy import (
    Column,
    String,
    Text,
    Boolean,
    Integer,
    Float,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    JSON,
    BigInteger,
)
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import relationship

from src.core.database import Base


# Enums

class BacktestStatus(enum.Enum):
    """Backtest execution status."""
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StrategyType(enum.Enum):
    """Strategy types."""
    MOMENTUM = "momentum"
    MEAN_REVERSION = "mean_reversion"
    TREND_FOLLOWING = "trend_following"
    ARBITRAGE = "arbitrage"
    MARKET_MAKING = "market_making"
    AI_AGENT = "ai_agent"
    CUSTOM = "custom"


class OrderSide(enum.Enum):
    """Order side."""
    BUY = "buy"
    SELL = "sell"


class OrderType(enum.Enum):
    """Order type."""
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"


class AssetClass(enum.Enum):
    """Asset class."""
    CRYPTO = "crypto"
    EQUITY = "equity"
    FOREX = "forex"
    COMMODITY = "commodity"
    DERIVATIVE = "derivative"


# Models

class Backtest(Base):
    """Backtest configuration and metadata."""
    __tablename__ = "backtests"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    
    # Basic Info
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    
    # Strategy Configuration
    strategy_type = Column(Enum(StrategyType), nullable=False)
    strategy_name = Column(String(100), nullable=False)
    strategy_config = Column(JSON, nullable=False, default=dict)
    strategy_code = Column(Text, nullable=True)  # For custom strategies
    
    # Time Range
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    
    # Assets
    symbols = Column(ARRAY(String), nullable=False)
    exchange = Column(String(50), nullable=False, default="binance")
    timeframe = Column(String(10), nullable=False, default="1h")
    asset_class = Column(Enum(AssetClass), default=AssetClass.CRYPTO)
    
    # Capital & Costs
    initial_capital = Column(Float, nullable=False, default=100000.0)
    commission_rate = Column(Float, nullable=False, default=0.001)
    slippage_rate = Column(Float, nullable=False, default=0.0005)
    
    # Risk Parameters
    max_position_size = Column(Float, nullable=True)  # % of portfolio
    max_drawdown_limit = Column(Float, nullable=True)  # Stop if exceeded
    stop_loss_pct = Column(Float, nullable=True)
    take_profit_pct = Column(Float, nullable=True)
    
    # Execution
    status = Column(Enum(BacktestStatus), default=BacktestStatus.PENDING)
    progress = Column(Float, default=0.0)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)
    
    # Metadata
    tags = Column(ARRAY(String), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    results = relationship("BacktestResult", back_populates="backtest", uselist=False, cascade="all, delete-orphan")
    trades = relationship("BacktestTrade", back_populates="backtest", cascade="all, delete-orphan")
    positions = relationship("BacktestPosition", back_populates="backtest", cascade="all, delete-orphan")
    equity_curve = relationship("EquityCurvePoint", back_populates="backtest", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_backtest_user_status", "user_id", "status"),
        Index("idx_backtest_user_created", "user_id", "created_at"),
    )


class BacktestResult(Base):
    """Aggregated backtest results and metrics."""
    __tablename__ = "backtest_results"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    backtest_id = Column(UUID(as_uuid=True), ForeignKey("backtests.id", ondelete="CASCADE"), unique=True)
    
    # Capital Metrics
    initial_capital = Column(Float, nullable=False)
    final_capital = Column(Float, nullable=False)
    total_return = Column(Float, nullable=False)  # Decimal (0.15 = 15%)
    total_return_pct = Column(Float, nullable=False)
    
    # Annualized Returns
    cagr = Column(Float, nullable=True)  # Compound Annual Growth Rate
    annualized_return = Column(Float, nullable=True)
    annualized_volatility = Column(Float, nullable=True)
    
    # Risk Metrics
    sharpe_ratio = Column(Float, nullable=True)
    sortino_ratio = Column(Float, nullable=True)
    calmar_ratio = Column(Float, nullable=True)
    max_drawdown = Column(Float, nullable=True)  # Decimal
    max_drawdown_pct = Column(Float, nullable=True)
    max_drawdown_duration_days = Column(Integer, nullable=True)
    avg_drawdown = Column(Float, nullable=True)
    
    # Value at Risk
    var_95 = Column(Float, nullable=True)  # 95% VaR
    var_99 = Column(Float, nullable=True)  # 99% VaR
    cvar_95 = Column(Float, nullable=True)  # Conditional VaR
    
    # Trade Statistics
    total_trades = Column(Integer, default=0)
    winning_trades = Column(Integer, default=0)
    losing_trades = Column(Integer, default=0)
    win_rate = Column(Float, nullable=True)
    
    # Profit/Loss Metrics
    gross_profit = Column(Float, default=0.0)
    gross_loss = Column(Float, default=0.0)
    net_profit = Column(Float, default=0.0)
    profit_factor = Column(Float, nullable=True)  # Gross Profit / Gross Loss
    
    # Average Trade
    avg_trade_return = Column(Float, nullable=True)
    avg_winning_trade = Column(Float, nullable=True)
    avg_losing_trade = Column(Float, nullable=True)
    largest_winning_trade = Column(Float, nullable=True)
    largest_losing_trade = Column(Float, nullable=True)
    
    # Streaks
    max_consecutive_wins = Column(Integer, nullable=True)
    max_consecutive_losses = Column(Integer, nullable=True)
    
    # Time Metrics
    avg_trade_duration_hours = Column(Float, nullable=True)
    avg_bars_in_trade = Column(Float, nullable=True)
    
    # Exposure
    avg_exposure = Column(Float, nullable=True)  # % of time in market
    max_exposure = Column(Float, nullable=True)
    
    # Commission & Slippage
    total_commission = Column(Float, default=0.0)
    total_slippage = Column(Float, default=0.0)
    
    # Alpha/Beta
    alpha = Column(Float, nullable=True)
    beta = Column(Float, nullable=True)
    
    # Additional Metrics (JSON for flexibility)
    additional_metrics = Column(JSON, nullable=True)
    
    # Timestamps
    calculated_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    backtest = relationship("Backtest", back_populates="results")


class BacktestTrade(Base):
    """Individual trade executed during backtest."""
    __tablename__ = "backtest_trades"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    backtest_id = Column(UUID(as_uuid=True), ForeignKey("backtests.id", ondelete="CASCADE"))
    
    # Trade Details
    trade_number = Column(Integer, nullable=False)
    symbol = Column(String(20), nullable=False)
    side = Column(Enum(OrderSide), nullable=False)
    order_type = Column(Enum(OrderType), nullable=False)
    
    # Entry
    entry_time = Column(DateTime, nullable=False)
    entry_price = Column(Float, nullable=False)
    quantity = Column(Float, nullable=False)
    entry_value = Column(Float, nullable=False)
    
    # Exit
    exit_time = Column(DateTime, nullable=True)
    exit_price = Column(Float, nullable=True)
    exit_value = Column(Float, nullable=True)
    exit_reason = Column(String(50), nullable=True)  # signal, stop_loss, take_profit, etc.
    
    # P&L
    pnl = Column(Float, nullable=True)
    pnl_pct = Column(Float, nullable=True)
    
    # Costs
    commission = Column(Float, default=0.0)
    slippage = Column(Float, default=0.0)
    net_pnl = Column(Float, nullable=True)
    
    # Risk Metrics at Entry
    stop_loss_price = Column(Float, nullable=True)
    take_profit_price = Column(Float, nullable=True)
    risk_reward_ratio = Column(Float, nullable=True)
    
    # Position Info
    position_size_pct = Column(Float, nullable=True)  # % of portfolio
    
    # Signal Info
    signal_strength = Column(Float, nullable=True)
    signal_source = Column(String(50), nullable=True)
    
    # Additional Data
    metadata = Column(JSON, nullable=True)
    
    # Relationships
    backtest = relationship("Backtest", back_populates="trades")
    
    __table_args__ = (
        Index("idx_trade_backtest_symbol", "backtest_id", "symbol"),
        Index("idx_trade_backtest_time", "backtest_id", "entry_time"),
    )


class BacktestPosition(Base):
    """Position snapshots during backtest."""
    __tablename__ = "backtest_positions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    backtest_id = Column(UUID(as_uuid=True), ForeignKey("backtests.id", ondelete="CASCADE"))
    
    # Snapshot Time
    timestamp = Column(DateTime, nullable=False)
    bar_index = Column(Integer, nullable=False)
    
    # Position Details
    symbol = Column(String(20), nullable=False)
    side = Column(Enum(OrderSide), nullable=True)  # None if flat
    quantity = Column(Float, default=0.0)
    avg_entry_price = Column(Float, nullable=True)
    current_price = Column(Float, nullable=False)
    
    # Values
    position_value = Column(Float, default=0.0)
    unrealized_pnl = Column(Float, default=0.0)
    unrealized_pnl_pct = Column(Float, default=0.0)
    
    # Relationships
    backtest = relationship("Backtest", back_populates="positions")
    
    __table_args__ = (
        Index("idx_position_backtest_time", "backtest_id", "timestamp"),
    )


class EquityCurvePoint(Base):
    """Equity curve data points."""
    __tablename__ = "equity_curve"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    backtest_id = Column(UUID(as_uuid=True), ForeignKey("backtests.id", ondelete="CASCADE"))
    
    # Time
    timestamp = Column(DateTime, nullable=False)
    bar_index = Column(Integer, nullable=False)
    
    # Equity
    equity = Column(Float, nullable=False)
    cash = Column(Float, nullable=False)
    positions_value = Column(Float, nullable=False)
    
    # Returns
    returns = Column(Float, default=0.0)  # Period return
    cumulative_returns = Column(Float, default=0.0)
    
    # Drawdown
    peak_equity = Column(Float, nullable=False)
    drawdown = Column(Float, default=0.0)
    drawdown_pct = Column(Float, default=0.0)
    
    # Benchmark (if applicable)
    benchmark_value = Column(Float, nullable=True)
    benchmark_returns = Column(Float, nullable=True)
    
    # Relationships
    backtest = relationship("Backtest", back_populates="equity_curve")
    
    __table_args__ = (
        Index("idx_equity_backtest_time", "backtest_id", "timestamp"),
    )


class Strategy(Base):
    """Saved strategy configurations."""
    __tablename__ = "strategies"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    
    # Basic Info
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    strategy_type = Column(Enum(StrategyType), nullable=False)
    
    # Configuration
    config = Column(JSON, nullable=False, default=dict)
    code = Column(Text, nullable=True)  # For custom strategies
    
    # Parameters
    default_symbols = Column(ARRAY(String), nullable=True)
    default_timeframe = Column(String(10), nullable=True)
    parameters = Column(JSON, nullable=True)  # Parameter definitions
    
    # Risk Settings
    default_stop_loss = Column(Float, nullable=True)
    default_take_profit = Column(Float, nullable=True)
    max_position_size = Column(Float, nullable=True)
    
    # Metadata
    is_public = Column(Boolean, default=False)
    version = Column(String(20), default="1.0.0")
    tags = Column(ARRAY(String), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_strategy_user_name", "user_id", "name", unique=True),
    )


class HistoricalDataset(Base):
    """Metadata for cached historical datasets."""
    __tablename__ = "historical_datasets"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Dataset Info
    symbol = Column(String(20), nullable=False)
    exchange = Column(String(50), nullable=False)
    timeframe = Column(String(10), nullable=False)
    asset_class = Column(Enum(AssetClass), default=AssetClass.CRYPTO)
    
    # Time Range
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    
    # Data Stats
    total_bars = Column(BigInteger, nullable=False)
    file_path = Column(String(512), nullable=True)
    file_size_bytes = Column(BigInteger, nullable=True)
    
    # Quality
    missing_bars = Column(Integer, default=0)
    quality_score = Column(Float, nullable=True)  # 0-100
    
    # Metadata
    source = Column(String(50), nullable=True)
    last_updated = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_dataset_unique", "symbol", "exchange", "timeframe", unique=True),
    )


class OptimizationRun(Base):
    """Strategy optimization runs."""
    __tablename__ = "optimization_runs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    
    # Base Configuration
    strategy_id = Column(UUID(as_uuid=True), ForeignKey("strategies.id"), nullable=True)
    strategy_type = Column(Enum(StrategyType), nullable=False)
    strategy_name = Column(String(100), nullable=False)
    
    # Optimization Settings
    optimization_metric = Column(String(50), nullable=False)  # sharpe, returns, etc.
    optimization_method = Column(String(50), nullable=False)  # grid, random, bayesian
    
    # Parameter Space
    parameter_space = Column(JSON, nullable=False)  # Parameters to optimize
    constraints = Column(JSON, nullable=True)  # Optimization constraints
    
    # Execution
    status = Column(Enum(BacktestStatus), default=BacktestStatus.PENDING)
    total_iterations = Column(Integer, nullable=True)
    completed_iterations = Column(Integer, default=0)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    
    # Results
    best_parameters = Column(JSON, nullable=True)
    best_metric_value = Column(Float, nullable=True)
    all_results = Column(JSON, nullable=True)  # Summary of all iterations
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_optimization_user_status", "user_id", "status"),
    )
