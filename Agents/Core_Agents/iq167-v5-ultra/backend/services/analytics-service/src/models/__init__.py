"""
Database models for analytics service.
"""
import enum
from datetime import datetime, date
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
    Date,
    Enum,
    ForeignKey,
    Index,
    JSON,
    BigInteger,
    Numeric,
)
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import relationship

from src.core.database import Base, TimeseriesBase


# Enums

class ReportType(enum.Enum):
    """Report types."""
    PERFORMANCE = "performance"
    TRADE_ANALYSIS = "trade_analysis"
    RISK = "risk"
    PORTFOLIO = "portfolio"
    TAX = "tax"
    REGULATORY = "regulatory"
    CUSTOM = "custom"


class ReportStatus(enum.Enum):
    """Report generation status."""
    PENDING = "pending"
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"


class ReportFormat(enum.Enum):
    """Report output format."""
    JSON = "json"
    CSV = "csv"
    PDF = "pdf"
    XLSX = "xlsx"


class AggregationPeriod(enum.Enum):
    """Aggregation time period."""
    HOURLY = "hourly"
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    YEARLY = "yearly"


class MetricType(enum.Enum):
    """Metric types for analytics."""
    RETURN = "return"
    RISK = "risk"
    TRADE = "trade"
    VOLUME = "volume"
    EXPOSURE = "exposure"
    CUSTOM = "custom"


# Main Database Models

class PerformanceSnapshot(Base):
    """Point-in-time performance snapshot."""
    __tablename__ = "performance_snapshots"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    portfolio_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    
    # Timestamp
    timestamp = Column(DateTime, nullable=False, index=True)
    
    # Portfolio Value
    total_equity = Column(Numeric(20, 8), nullable=False)
    cash_balance = Column(Numeric(20, 8), nullable=False)
    positions_value = Column(Numeric(20, 8), nullable=False)
    unrealized_pnl = Column(Numeric(20, 8), default=0)
    realized_pnl_day = Column(Numeric(20, 8), default=0)
    
    # Returns
    return_1h = Column(Float, nullable=True)
    return_24h = Column(Float, nullable=True)
    return_7d = Column(Float, nullable=True)
    return_30d = Column(Float, nullable=True)
    return_ytd = Column(Float, nullable=True)
    return_all_time = Column(Float, nullable=True)
    
    # Risk Metrics
    volatility_30d = Column(Float, nullable=True)
    sharpe_ratio_30d = Column(Float, nullable=True)
    sortino_ratio_30d = Column(Float, nullable=True)
    max_drawdown_30d = Column(Float, nullable=True)
    current_drawdown = Column(Float, nullable=True)
    var_95 = Column(Float, nullable=True)
    
    # Trade Metrics
    trades_today = Column(Integer, default=0)
    win_rate_30d = Column(Float, nullable=True)
    profit_factor_30d = Column(Float, nullable=True)
    
    # Position Metrics
    num_positions = Column(Integer, default=0)
    largest_position_pct = Column(Float, nullable=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_snapshot_user_time", "user_id", "timestamp"),
    )


class DailyPerformance(Base):
    """Daily aggregated performance."""
    __tablename__ = "daily_performance"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    portfolio_id = Column(UUID(as_uuid=True), nullable=True)
    
    # Date
    date = Column(Date, nullable=False, index=True)
    
    # Opening/Closing Values
    opening_equity = Column(Numeric(20, 8), nullable=False)
    closing_equity = Column(Numeric(20, 8), nullable=False)
    high_equity = Column(Numeric(20, 8), nullable=True)
    low_equity = Column(Numeric(20, 8), nullable=True)
    
    # Returns
    daily_return = Column(Float, nullable=False)
    daily_return_pct = Column(Float, nullable=False)
    cumulative_return = Column(Float, nullable=True)
    
    # P&L
    realized_pnl = Column(Numeric(20, 8), default=0)
    unrealized_pnl_change = Column(Numeric(20, 8), default=0)
    fees_paid = Column(Numeric(20, 8), default=0)
    
    # Trade Stats
    total_trades = Column(Integer, default=0)
    winning_trades = Column(Integer, default=0)
    losing_trades = Column(Integer, default=0)
    volume_traded = Column(Numeric(20, 8), default=0)
    
    # Risk
    max_drawdown = Column(Float, nullable=True)
    volatility = Column(Float, nullable=True)
    
    # Benchmark
    benchmark_return = Column(Float, nullable=True)
    alpha = Column(Float, nullable=True)
    beta = Column(Float, nullable=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_daily_user_date", "user_id", "date", unique=True),
    )


class MonthlyPerformance(Base):
    """Monthly aggregated performance."""
    __tablename__ = "monthly_performance"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    portfolio_id = Column(UUID(as_uuid=True), nullable=True)
    
    # Period
    year = Column(Integer, nullable=False)
    month = Column(Integer, nullable=False)
    
    # Values
    opening_equity = Column(Numeric(20, 8), nullable=False)
    closing_equity = Column(Numeric(20, 8), nullable=False)
    high_equity = Column(Numeric(20, 8), nullable=True)
    low_equity = Column(Numeric(20, 8), nullable=True)
    
    # Returns
    monthly_return = Column(Float, nullable=False)
    monthly_return_pct = Column(Float, nullable=False)
    ytd_return = Column(Float, nullable=True)
    
    # P&L
    total_realized_pnl = Column(Numeric(20, 8), default=0)
    total_fees = Column(Numeric(20, 8), default=0)
    net_deposits = Column(Numeric(20, 8), default=0)
    
    # Trade Stats
    total_trades = Column(Integer, default=0)
    total_volume = Column(Numeric(20, 8), default=0)
    win_rate = Column(Float, nullable=True)
    profit_factor = Column(Float, nullable=True)
    
    # Risk Metrics
    sharpe_ratio = Column(Float, nullable=True)
    sortino_ratio = Column(Float, nullable=True)
    max_drawdown = Column(Float, nullable=True)
    volatility = Column(Float, nullable=True)
    
    # Benchmark
    benchmark_return = Column(Float, nullable=True)
    alpha = Column(Float, nullable=True)
    beta = Column(Float, nullable=True)
    correlation = Column(Float, nullable=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_monthly_user_period", "user_id", "year", "month", unique=True),
    )


class TradeAnalytics(Base):
    """Trade-level analytics and attribution."""
    __tablename__ = "trade_analytics"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    trade_id = Column(UUID(as_uuid=True), nullable=False, unique=True)
    
    # Trade Info
    symbol = Column(String(20), nullable=False, index=True)
    side = Column(String(10), nullable=False)
    entry_time = Column(DateTime, nullable=False)
    exit_time = Column(DateTime, nullable=True)
    
    # P&L
    pnl = Column(Numeric(20, 8), nullable=True)
    pnl_pct = Column(Float, nullable=True)
    fees = Column(Numeric(20, 8), default=0)
    slippage = Column(Numeric(20, 8), default=0)
    
    # Attribution
    signal_source = Column(String(50), nullable=True)  # Which agent
    strategy_name = Column(String(100), nullable=True)
    
    # Market Conditions at Entry
    market_volatility = Column(Float, nullable=True)
    market_trend = Column(String(20), nullable=True)  # bullish, bearish, neutral
    volume_percentile = Column(Float, nullable=True)
    
    # Execution Quality
    expected_price = Column(Numeric(20, 8), nullable=True)
    actual_avg_price = Column(Numeric(20, 8), nullable=True)
    price_improvement = Column(Float, nullable=True)
    
    # Risk Metrics
    position_size_pct = Column(Float, nullable=True)
    risk_reward_ratio = Column(Float, nullable=True)
    mae = Column(Float, nullable=True)  # Maximum Adverse Excursion
    mfe = Column(Float, nullable=True)  # Maximum Favorable Excursion
    
    # Time Analysis
    hold_duration_hours = Column(Float, nullable=True)
    time_to_profit_hours = Column(Float, nullable=True)
    
    # Tags
    tags = Column(ARRAY(String), nullable=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_trade_user_symbol", "user_id", "symbol"),
        Index("idx_trade_user_time", "user_id", "entry_time"),
    )


class Report(Base):
    """Generated reports."""
    __tablename__ = "reports"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    
    # Report Details
    name = Column(String(255), nullable=False)
    report_type = Column(Enum(ReportType), nullable=False)
    format = Column(Enum(ReportFormat), nullable=False)
    
    # Configuration
    config = Column(JSON, nullable=False, default=dict)
    period_start = Column(Date, nullable=True)
    period_end = Column(Date, nullable=True)
    
    # Generation
    status = Column(Enum(ReportStatus), default=ReportStatus.PENDING)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)
    
    # Output
    file_path = Column(String(512), nullable=True)
    file_size_bytes = Column(BigInteger, nullable=True)
    download_url = Column(String(1024), nullable=True)
    expires_at = Column(DateTime, nullable=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_report_user_type", "user_id", "report_type"),
        Index("idx_report_status", "status"),
    )


class PortfolioSnapshot(Base):
    """Detailed portfolio snapshot with position breakdown."""
    __tablename__ = "portfolio_snapshots"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    portfolio_id = Column(UUID(as_uuid=True), nullable=True)
    
    # Timestamp
    timestamp = Column(DateTime, nullable=False, index=True)
    
    # Total Values
    total_equity = Column(Numeric(20, 8), nullable=False)
    cash = Column(Numeric(20, 8), nullable=False)
    
    # Position Breakdown (JSON array)
    positions = Column(JSON, nullable=True)
    
    # Allocation by Asset Class
    allocation_crypto = Column(Float, default=0)
    allocation_stocks = Column(Float, default=0)
    allocation_bonds = Column(Float, default=0)
    allocation_commodities = Column(Float, default=0)
    allocation_derivatives = Column(Float, default=0)
    allocation_cash = Column(Float, default=0)
    
    # Concentration
    top_5_concentration = Column(Float, nullable=True)
    herfindahl_index = Column(Float, nullable=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_portfolio_snapshot_user_time", "user_id", "timestamp"),
    )


class AgentPerformance(Base):
    """AI Agent performance tracking."""
    __tablename__ = "agent_performance"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    
    # Agent Info
    agent_name = Column(String(50), nullable=False, index=True)
    agent_type = Column(String(50), nullable=False)
    
    # Period
    period = Column(Enum(AggregationPeriod), nullable=False)
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)
    
    # Signal Stats
    total_signals = Column(Integer, default=0)
    signals_followed = Column(Integer, default=0)
    signals_ignored = Column(Integer, default=0)
    
    # Performance
    signals_profitable = Column(Integer, default=0)
    signals_unprofitable = Column(Integer, default=0)
    hit_rate = Column(Float, nullable=True)
    avg_signal_pnl = Column(Numeric(20, 8), nullable=True)
    total_pnl_contribution = Column(Numeric(20, 8), nullable=True)
    
    # Timing
    avg_time_to_signal = Column(Float, nullable=True)  # minutes
    avg_signal_confidence = Column(Float, nullable=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_agent_perf_user_agent", "user_id", "agent_name"),
        Index("idx_agent_perf_period", "user_id", "period_start"),
    )


class CustomMetric(Base):
    """User-defined custom metrics."""
    __tablename__ = "custom_metrics"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    
    # Metric Definition
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    metric_type = Column(Enum(MetricType), nullable=False)
    formula = Column(Text, nullable=True)  # SQL or expression
    
    # Configuration
    aggregation = Column(String(20), default="sum")  # sum, avg, max, min, last
    unit = Column(String(20), nullable=True)
    decimal_places = Column(Integer, default=2)
    
    # Display
    display_order = Column(Integer, default=0)
    is_visible = Column(Boolean, default=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_custom_metric_user", "user_id", "name", unique=True),
    )


class Alert(Base):
    """Analytics-based alerts."""
    __tablename__ = "analytics_alerts"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    
    # Alert Config
    name = Column(String(100), nullable=False)
    metric_name = Column(String(100), nullable=False)
    condition = Column(String(20), nullable=False)  # above, below, crosses
    threshold = Column(Float, nullable=False)
    
    # State
    is_active = Column(Boolean, default=True)
    last_triggered = Column(DateTime, nullable=True)
    trigger_count = Column(Integer, default=0)
    
    # Notification
    notify_channels = Column(ARRAY(String), default=["in_app"])
    cooldown_minutes = Column(Integer, default=60)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_alert_user_active", "user_id", "is_active"),
    )


# Time Series Models (for TimescaleDB/ClickHouse)

class EquityTimeSeries(TimeseriesBase):
    """High-frequency equity time series."""
    __tablename__ = "equity_timeseries"
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    equity = Column(Numeric(20, 8), nullable=False)
    cash = Column(Numeric(20, 8), nullable=False)
    positions_value = Column(Numeric(20, 8), nullable=False)
    
    __table_args__ = (
        Index("idx_equity_ts_user_time", "user_id", "timestamp"),
    )


class TradeTimeSeries(TimeseriesBase):
    """Trade events time series."""
    __tablename__ = "trade_timeseries"
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    trade_id = Column(UUID(as_uuid=True), nullable=False)
    timestamp = Column(DateTime, nullable=False, index=True)
    symbol = Column(String(20), nullable=False)
    side = Column(String(10), nullable=False)
    quantity = Column(Numeric(20, 8), nullable=False)
    price = Column(Numeric(20, 8), nullable=False)
    value = Column(Numeric(20, 8), nullable=False)
    pnl = Column(Numeric(20, 8), nullable=True)
    
    __table_args__ = (
        Index("idx_trade_ts_user_time", "user_id", "timestamp"),
    )
