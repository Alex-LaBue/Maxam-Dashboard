-- =============================================================================
-- IQ-167 V5.0 ULTRA - ClickHouse Analytics Schema
-- =============================================================================
-- © 2024-2025 Maxam Capital Management LLC
-- OLAP database for high-performance analytics queries
-- =============================================================================

-- =============================================================================
-- DATABASES
-- =============================================================================

CREATE DATABASE IF NOT EXISTS iq167_analytics;

USE iq167_analytics;

-- =============================================================================
-- TRADE ANALYTICS
-- =============================================================================

-- Trade executions for analytics (denormalized for fast queries)
CREATE TABLE IF NOT EXISTS trade_executions
(
    execution_id UUID,
    order_id UUID,
    fund_id UUID,
    user_id UUID,
    
    -- Asset info
    symbol LowCardinality(String),
    asset_class LowCardinality(String),
    chain LowCardinality(String),
    
    -- Venue info
    venue LowCardinality(String),
    venue_type LowCardinality(String),
    
    -- Order details
    order_type LowCardinality(String),
    side LowCardinality(String),
    time_in_force LowCardinality(String),
    
    -- Quantities and prices
    quantity Decimal(30, 18),
    price Decimal(30, 18),
    total_value Decimal(20, 8),
    fee Decimal(20, 8),
    fee_currency LowCardinality(String),
    
    -- Agent info
    agent_id LowCardinality(String),
    agent_confidence Decimal(5, 4),
    
    -- Performance metrics
    slippage_bps Decimal(10, 4),
    execution_time_ms UInt32,
    
    -- Timestamps
    created_at DateTime64(3),
    executed_at DateTime64(3),
    
    -- Partitioning
    execution_date Date DEFAULT toDate(executed_at)
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(execution_date)
ORDER BY (fund_id, symbol, executed_at)
TTL execution_date + INTERVAL 7 YEAR;

-- =============================================================================
-- MARKET DATA ANALYTICS
-- =============================================================================

-- OHLCV aggregated data for analytics
CREATE TABLE IF NOT EXISTS ohlcv_analytics
(
    symbol LowCardinality(String),
    venue LowCardinality(String),
    timeframe LowCardinality(String),
    
    open Decimal(30, 18),
    high Decimal(30, 18),
    low Decimal(30, 18),
    close Decimal(30, 18),
    volume Decimal(30, 18),
    quote_volume Decimal(30, 18),
    trades UInt32,
    vwap Decimal(30, 18),
    
    -- Technical indicators (pre-computed)
    rsi_14 Decimal(10, 4),
    macd Decimal(20, 8),
    macd_signal Decimal(20, 8),
    bb_upper Decimal(30, 18),
    bb_lower Decimal(30, 18),
    ema_9 Decimal(30, 18),
    ema_21 Decimal(30, 18),
    ema_50 Decimal(30, 18),
    
    -- Volatility metrics
    volatility_1h Decimal(10, 6),
    volatility_24h Decimal(10, 6),
    
    timestamp DateTime64(3),
    date Date DEFAULT toDate(timestamp)
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(date)
ORDER BY (symbol, venue, timeframe, timestamp)
TTL date + INTERVAL 2 YEAR;

-- =============================================================================
-- PORTFOLIO ANALYTICS
-- =============================================================================

-- Portfolio snapshots for historical analysis
CREATE TABLE IF NOT EXISTS portfolio_snapshots
(
    fund_id UUID,
    
    -- Values
    total_value Decimal(20, 8),
    cash_value Decimal(20, 8),
    invested_value Decimal(20, 8),
    
    -- P&L
    unrealized_pnl Decimal(20, 8),
    realized_pnl Decimal(20, 8),
    daily_pnl Decimal(20, 8),
    daily_return Decimal(10, 6),
    
    -- Risk metrics
    var_95 Decimal(20, 8),
    var_99 Decimal(20, 8),
    cvar_95 Decimal(20, 8),
    sharpe_ratio Decimal(10, 6),
    sortino_ratio Decimal(10, 6),
    max_drawdown Decimal(10, 6),
    current_drawdown Decimal(10, 6),
    volatility Decimal(10, 6),
    
    -- Exposure
    gross_exposure Decimal(20, 8),
    net_exposure Decimal(20, 8),
    leverage Decimal(10, 4),
    
    -- Position counts
    position_count UInt16,
    long_positions UInt16,
    short_positions UInt16,
    
    -- Concentration
    top_position_pct Decimal(5, 4),
    top_5_concentration Decimal(5, 4),
    hhi_index Decimal(10, 6),
    
    snapshot_time DateTime64(3),
    snapshot_date Date DEFAULT toDate(snapshot_time)
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(snapshot_date)
ORDER BY (fund_id, snapshot_time)
TTL snapshot_date + INTERVAL 7 YEAR;

-- =============================================================================
-- AGENT ANALYTICS
-- =============================================================================

-- Agent signal performance
CREATE TABLE IF NOT EXISTS agent_signals_analytics
(
    signal_id UUID,
    agent_type LowCardinality(String),
    agent_version LowCardinality(String),
    
    -- Target
    symbol LowCardinality(String),
    fund_id UUID,
    
    -- Signal
    signal_action LowCardinality(String),
    confidence Decimal(5, 4),
    score Decimal(10, 4),
    
    -- Outcome tracking
    entry_price Decimal(30, 18),
    exit_price Decimal(30, 18),
    actual_return Decimal(10, 6),
    was_correct UInt8,
    
    -- Timing
    signal_time DateTime64(3),
    entry_time DateTime64(3),
    exit_time DateTime64(3),
    hold_duration_minutes UInt32,
    
    signal_date Date DEFAULT toDate(signal_time)
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(signal_date)
ORDER BY (agent_type, symbol, signal_time)
TTL signal_date + INTERVAL 3 YEAR;

-- Agent performance aggregates
CREATE TABLE IF NOT EXISTS agent_performance_daily
(
    agent_type LowCardinality(String),
    date Date,
    
    -- Signal counts
    total_signals UInt32,
    buy_signals UInt32,
    sell_signals UInt32,
    hold_signals UInt32,
    
    -- Performance
    correct_signals UInt32,
    accuracy Decimal(5, 4),
    avg_confidence Decimal(5, 4),
    avg_return Decimal(10, 6),
    total_return Decimal(10, 6),
    
    -- Risk-adjusted
    sharpe_contribution Decimal(10, 6),
    information_ratio Decimal(10, 6)
)
ENGINE = SummingMergeTree()
PARTITION BY toYYYYMM(date)
ORDER BY (agent_type, date);

-- =============================================================================
-- RISK ANALYTICS
-- =============================================================================

-- Risk metrics history
CREATE TABLE IF NOT EXISTS risk_metrics_history
(
    fund_id UUID,
    
    -- VaR metrics
    var_95_1d Decimal(20, 8),
    var_99_1d Decimal(20, 8),
    var_95_10d Decimal(20, 8),
    cvar_95 Decimal(20, 8),
    cvar_99 Decimal(20, 8),
    
    -- Greeks (for derivatives)
    portfolio_delta Decimal(20, 8),
    portfolio_gamma Decimal(20, 8),
    portfolio_vega Decimal(20, 8),
    portfolio_theta Decimal(20, 8),
    
    -- Exposure by category
    crypto_exposure Decimal(20, 8),
    equity_exposure Decimal(20, 8),
    fixed_income_exposure Decimal(20, 8),
    commodity_exposure Decimal(20, 8),
    derivative_exposure Decimal(20, 8),
    
    -- Concentration risk
    largest_position_pct Decimal(5, 4),
    top_5_pct Decimal(5, 4),
    sector_concentration_hhi Decimal(10, 6),
    
    -- Liquidity risk
    liquidity_score Decimal(5, 4),
    days_to_liquidate Decimal(10, 4),
    
    -- Counterparty risk
    largest_venue_exposure Decimal(20, 8),
    largest_venue_pct Decimal(5, 4),
    
    metric_time DateTime64(3),
    metric_date Date DEFAULT toDate(metric_time)
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(metric_date)
ORDER BY (fund_id, metric_time)
TTL metric_date + INTERVAL 7 YEAR;

-- =============================================================================
-- USER ACTIVITY ANALYTICS
-- =============================================================================

-- User activity events
CREATE TABLE IF NOT EXISTS user_activity
(
    event_id UUID,
    user_id UUID,
    session_id UUID,
    
    -- Event details
    event_type LowCardinality(String),
    event_category LowCardinality(String),
    resource_type LowCardinality(String),
    resource_id String,
    
    -- Context
    ip_address IPv4,
    user_agent String,
    country LowCardinality(String),
    device_type LowCardinality(String),
    
    -- Request details
    http_method LowCardinality(String),
    endpoint String,
    response_code UInt16,
    latency_ms UInt32,
    
    event_time DateTime64(3),
    event_date Date DEFAULT toDate(event_time)
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(event_date)
ORDER BY (user_id, event_time)
TTL event_date + INTERVAL 2 YEAR;

-- =============================================================================
-- SYSTEM METRICS
-- =============================================================================

-- Service performance metrics
CREATE TABLE IF NOT EXISTS service_metrics
(
    service LowCardinality(String),
    metric_name LowCardinality(String),
    
    -- Values
    value Float64,
    min_value Float64,
    max_value Float64,
    avg_value Float64,
    p50_value Float64,
    p95_value Float64,
    p99_value Float64,
    
    -- Counts
    count UInt64,
    error_count UInt64,
    
    -- Tags
    tags Map(String, String),
    
    metric_time DateTime64(3),
    metric_date Date DEFAULT toDate(metric_time)
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(metric_date)
ORDER BY (service, metric_name, metric_time)
TTL metric_date + INTERVAL 90 DAY;

-- =============================================================================
-- MATERIALIZED VIEWS
-- =============================================================================

-- Daily trade summary
CREATE MATERIALIZED VIEW IF NOT EXISTS daily_trade_summary
ENGINE = SummingMergeTree()
PARTITION BY toYYYYMM(trade_date)
ORDER BY (fund_id, symbol, trade_date)
AS SELECT
    fund_id,
    symbol,
    toDate(executed_at) as trade_date,
    
    count() as trade_count,
    sum(if(side = 'buy', 1, 0)) as buy_count,
    sum(if(side = 'sell', 1, 0)) as sell_count,
    
    sum(total_value) as total_volume,
    sum(fee) as total_fees,
    
    avg(slippage_bps) as avg_slippage,
    avg(execution_time_ms) as avg_execution_time
FROM trade_executions
GROUP BY fund_id, symbol, trade_date;

-- Hourly OHLCV aggregation
CREATE MATERIALIZED VIEW IF NOT EXISTS ohlcv_hourly
ENGINE = SummingMergeTree()
PARTITION BY toYYYYMM(hour)
ORDER BY (symbol, venue, hour)
AS SELECT
    symbol,
    venue,
    toStartOfHour(timestamp) as hour,
    
    argMin(open, timestamp) as open,
    max(high) as high,
    min(low) as low,
    argMax(close, timestamp) as close,
    sum(volume) as volume,
    sum(quote_volume) as quote_volume,
    sum(trades) as trades
FROM ohlcv_analytics
WHERE timeframe = '1m'
GROUP BY symbol, venue, hour;

-- =============================================================================
-- HELPER FUNCTIONS
-- =============================================================================

-- Calculate Sharpe ratio
CREATE FUNCTION IF NOT EXISTS calcSharpeRatio AS (returns, risk_free_rate) ->
    (avg(returns) - risk_free_rate) / stddevPop(returns);

-- Calculate max drawdown
CREATE FUNCTION IF NOT EXISTS calcMaxDrawdown AS (values) ->
    1 - min(values) / max(values);

-- =============================================================================
-- SAMPLE QUERIES
-- =============================================================================

-- Query: Daily P&L by fund
-- SELECT 
--     fund_id,
--     snapshot_date,
--     daily_pnl,
--     daily_return,
--     sum(daily_pnl) OVER (PARTITION BY fund_id ORDER BY snapshot_date) as cumulative_pnl
-- FROM portfolio_snapshots
-- WHERE snapshot_date >= today() - 30
-- ORDER BY fund_id, snapshot_date;

-- Query: Agent performance comparison
-- SELECT 
--     agent_type,
--     count() as total_signals,
--     avg(confidence) as avg_confidence,
--     sum(was_correct) / count() as accuracy,
--     avg(actual_return) as avg_return
-- FROM agent_signals_analytics
-- WHERE signal_date >= today() - 30
-- GROUP BY agent_type
-- ORDER BY accuracy DESC;

-- Query: Top performing assets
-- SELECT 
--     symbol,
--     sum(total_value) as volume,
--     count() as trades,
--     avg(slippage_bps) as avg_slippage
-- FROM trade_executions
-- WHERE execution_date >= today() - 7
-- GROUP BY symbol
-- ORDER BY volume DESC
-- LIMIT 10;

SELECT 'IQ-167 V5.0 ULTRA ClickHouse Schema Initialized Successfully' AS status;
