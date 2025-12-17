-- =============================================================================
-- IQ-167 V5.0 ULTRA - TimescaleDB Time Series Schema
-- =============================================================================
-- © 2024-2025 Maxam Capital Management LLC
-- Time-series database for market data and analytics
-- =============================================================================

-- Enable TimescaleDB extension
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- =============================================================================
-- SCHEMAS
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS market_data;
CREATE SCHEMA IF NOT EXISTS analytics;

-- =============================================================================
-- MARKET DATA TABLES
-- =============================================================================

-- OHLCV Candles (High-frequency market data)
CREATE TABLE market_data.ohlcv (
    time TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    venue VARCHAR(50) NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    open DECIMAL(30, 18) NOT NULL,
    high DECIMAL(30, 18) NOT NULL,
    low DECIMAL(30, 18) NOT NULL,
    close DECIMAL(30, 18) NOT NULL,
    volume DECIMAL(30, 18) NOT NULL,
    quote_volume DECIMAL(30, 18),
    trades INTEGER,
    vwap DECIMAL(30, 18)
);

SELECT create_hypertable('market_data.ohlcv', 'time', chunk_time_interval => INTERVAL '1 day');

-- Tick Data (Sub-second granularity)
CREATE TABLE market_data.ticks (
    time TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    venue VARCHAR(50) NOT NULL,
    price DECIMAL(30, 18) NOT NULL,
    quantity DECIMAL(30, 18) NOT NULL,
    side VARCHAR(4),
    trade_id VARCHAR(100)
);

SELECT create_hypertable('market_data.ticks', 'time', chunk_time_interval => INTERVAL '1 hour');

-- Order Book Snapshots
CREATE TABLE market_data.orderbook_snapshots (
    time TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    venue VARCHAR(50) NOT NULL,
    bids JSONB NOT NULL,
    asks JSONB NOT NULL,
    bid_depth DECIMAL(30, 18),
    ask_depth DECIMAL(30, 18),
    spread_bps DECIMAL(10, 4),
    mid_price DECIMAL(30, 18)
);

SELECT create_hypertable('market_data.orderbook_snapshots', 'time', chunk_time_interval => INTERVAL '1 hour');

-- Funding Rates (Perpetual Futures)
CREATE TABLE market_data.funding_rates (
    time TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    venue VARCHAR(50) NOT NULL,
    funding_rate DECIMAL(20, 10) NOT NULL,
    mark_price DECIMAL(30, 18),
    index_price DECIMAL(30, 18),
    open_interest DECIMAL(30, 18),
    next_funding_time TIMESTAMPTZ
);

SELECT create_hypertable('market_data.funding_rates', 'time', chunk_time_interval => INTERVAL '1 day');

-- On-Chain Metrics
CREATE TABLE market_data.onchain_metrics (
    time TIMESTAMPTZ NOT NULL,
    chain VARCHAR(50) NOT NULL,
    symbol VARCHAR(20),
    metric_type VARCHAR(50) NOT NULL,
    value DECIMAL(30, 18) NOT NULL,
    metadata JSONB
);

SELECT create_hypertable('market_data.onchain_metrics', 'time', chunk_time_interval => INTERVAL '1 day');

-- Common on-chain metrics:
-- - active_addresses
-- - transaction_count
-- - transaction_volume
-- - gas_price
-- - tvl
-- - exchange_inflow
-- - exchange_outflow
-- - whale_transactions

-- DeFi Protocol Metrics
CREATE TABLE market_data.defi_metrics (
    time TIMESTAMPTZ NOT NULL,
    protocol VARCHAR(100) NOT NULL,
    chain VARCHAR(50) NOT NULL,
    tvl DECIMAL(30, 18),
    volume_24h DECIMAL(30, 18),
    fees_24h DECIMAL(30, 18),
    revenue_24h DECIMAL(30, 18),
    users_24h INTEGER,
    transactions_24h INTEGER,
    apy DECIMAL(10, 4),
    metadata JSONB
);

SELECT create_hypertable('market_data.defi_metrics', 'time', chunk_time_interval => INTERVAL '1 day');

-- Macro Economic Indicators
CREATE TABLE market_data.macro_indicators (
    time TIMESTAMPTZ NOT NULL,
    indicator VARCHAR(50) NOT NULL,
    region VARCHAR(20) NOT NULL,
    value DECIMAL(20, 6) NOT NULL,
    previous_value DECIMAL(20, 6),
    forecast_value DECIMAL(20, 6),
    source VARCHAR(50)
);

SELECT create_hypertable('market_data.macro_indicators', 'time', chunk_time_interval => INTERVAL '1 month');

-- Sentiment Scores
CREATE TABLE market_data.sentiment_scores (
    time TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    source VARCHAR(50) NOT NULL,
    score DECIMAL(5, 4) NOT NULL,
    volume INTEGER,
    positive_mentions INTEGER,
    negative_mentions INTEGER,
    neutral_mentions INTEGER,
    metadata JSONB
);

SELECT create_hypertable('market_data.sentiment_scores', 'time', chunk_time_interval => INTERVAL '1 day');

-- =============================================================================
-- ANALYTICS TABLES
-- =============================================================================

-- Portfolio Snapshots
CREATE TABLE analytics.portfolio_snapshots (
    time TIMESTAMPTZ NOT NULL,
    fund_id UUID NOT NULL,
    total_value DECIMAL(20, 8) NOT NULL,
    cash_value DECIMAL(20, 8),
    invested_value DECIMAL(20, 8),
    unrealized_pnl DECIMAL(20, 8),
    realized_pnl DECIMAL(20, 8),
    daily_pnl DECIMAL(20, 8),
    position_count INTEGER,
    exposure_by_class JSONB,
    exposure_by_venue JSONB,
    top_positions JSONB
);

SELECT create_hypertable('analytics.portfolio_snapshots', 'time', chunk_time_interval => INTERVAL '1 day');

-- Agent Signals Time Series
CREATE TABLE analytics.agent_signals (
    time TIMESTAMPTZ NOT NULL,
    agent_type VARCHAR(50) NOT NULL,
    symbol VARCHAR(20),
    fund_id UUID,
    signal_action VARCHAR(20) NOT NULL,
    confidence DECIMAL(5, 4) NOT NULL,
    score DECIMAL(10, 4),
    reasoning TEXT,
    metadata JSONB
);

SELECT create_hypertable('analytics.agent_signals', 'time', chunk_time_interval => INTERVAL '1 day');

-- Trade Performance
CREATE TABLE analytics.trade_performance (
    time TIMESTAMPTZ NOT NULL,
    fund_id UUID NOT NULL,
    order_id UUID NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    side VARCHAR(4) NOT NULL,
    quantity DECIMAL(30, 18) NOT NULL,
    entry_price DECIMAL(30, 18) NOT NULL,
    exit_price DECIMAL(30, 18),
    pnl DECIMAL(20, 8),
    pnl_pct DECIMAL(10, 6),
    hold_duration_sec INTEGER,
    slippage_bps DECIMAL(10, 4),
    agent_id VARCHAR(50),
    metadata JSONB
);

SELECT create_hypertable('analytics.trade_performance', 'time', chunk_time_interval => INTERVAL '1 day');

-- Risk Metrics Time Series
CREATE TABLE analytics.risk_timeseries (
    time TIMESTAMPTZ NOT NULL,
    fund_id UUID NOT NULL,
    var_95 DECIMAL(20, 8),
    var_99 DECIMAL(20, 8),
    cvar_95 DECIMAL(20, 8),
    cvar_99 DECIMAL(20, 8),
    volatility DECIMAL(10, 6),
    sharpe_ratio DECIMAL(10, 6),
    sortino_ratio DECIMAL(10, 6),
    max_drawdown DECIMAL(10, 6),
    current_drawdown DECIMAL(10, 6),
    beta_btc DECIMAL(10, 6),
    beta_spy DECIMAL(10, 6),
    gross_exposure DECIMAL(20, 8),
    net_exposure DECIMAL(20, 8)
);

SELECT create_hypertable('analytics.risk_timeseries', 'time', chunk_time_interval => INTERVAL '1 day');

-- System Performance Metrics
CREATE TABLE analytics.system_metrics (
    time TIMESTAMPTZ NOT NULL,
    service VARCHAR(50) NOT NULL,
    metric_type VARCHAR(50) NOT NULL,
    value DECIMAL(20, 6) NOT NULL,
    tags JSONB
);

SELECT create_hypertable('analytics.system_metrics', 'time', chunk_time_interval => INTERVAL '1 hour');

-- =============================================================================
-- CONTINUOUS AGGREGATES
-- =============================================================================

-- Hourly OHLCV from 1-minute data
CREATE MATERIALIZED VIEW market_data.ohlcv_1h
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 hour', time) AS time,
    symbol,
    venue,
    '1h' as timeframe,
    first(open, time) as open,
    max(high) as high,
    min(low) as low,
    last(close, time) as close,
    sum(volume) as volume,
    sum(quote_volume) as quote_volume,
    sum(trades) as trades
FROM market_data.ohlcv
WHERE timeframe = '1m'
GROUP BY time_bucket('1 hour', time), symbol, venue;

-- Daily OHLCV from hourly data
CREATE MATERIALIZED VIEW market_data.ohlcv_1d
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 day', time) AS time,
    symbol,
    venue,
    '1d' as timeframe,
    first(open, time) as open,
    max(high) as high,
    min(low) as low,
    last(close, time) as close,
    sum(volume) as volume,
    sum(quote_volume) as quote_volume,
    sum(trades) as trades
FROM market_data.ohlcv_1h
GROUP BY time_bucket('1 day', time), symbol, venue;

-- Daily Trade Statistics
CREATE MATERIALIZED VIEW analytics.daily_trade_stats
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 day', time) AS time,
    fund_id,
    count(*) as trade_count,
    sum(CASE WHEN pnl > 0 THEN 1 ELSE 0 END) as winning_trades,
    sum(CASE WHEN pnl < 0 THEN 1 ELSE 0 END) as losing_trades,
    sum(pnl) as total_pnl,
    avg(pnl_pct) as avg_return_pct,
    avg(hold_duration_sec) as avg_hold_duration,
    avg(slippage_bps) as avg_slippage
FROM analytics.trade_performance
GROUP BY time_bucket('1 day', time), fund_id;

-- Hourly Sentiment Aggregation
CREATE MATERIALIZED VIEW market_data.sentiment_hourly
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 hour', time) AS time,
    symbol,
    avg(score) as avg_score,
    sum(volume) as total_volume,
    sum(positive_mentions) as positive_mentions,
    sum(negative_mentions) as negative_mentions
FROM market_data.sentiment_scores
GROUP BY time_bucket('1 hour', time), symbol;

-- =============================================================================
-- RETENTION POLICIES
-- =============================================================================

-- Tick data: 30 days
SELECT add_retention_policy('market_data.ticks', INTERVAL '30 days');

-- Order book snapshots: 7 days
SELECT add_retention_policy('market_data.orderbook_snapshots', INTERVAL '7 days');

-- OHLCV raw: 2 years
SELECT add_retention_policy('market_data.ohlcv', INTERVAL '2 years');

-- Agent signals: 1 year
SELECT add_retention_policy('analytics.agent_signals', INTERVAL '1 year');

-- System metrics: 90 days
SELECT add_retention_policy('analytics.system_metrics', INTERVAL '90 days');

-- =============================================================================
-- COMPRESSION POLICIES
-- =============================================================================

-- Enable compression on historical data
ALTER TABLE market_data.ohlcv SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'symbol,venue,timeframe'
);
SELECT add_compression_policy('market_data.ohlcv', INTERVAL '7 days');

ALTER TABLE market_data.ticks SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'symbol,venue'
);
SELECT add_compression_policy('market_data.ticks', INTERVAL '1 day');

ALTER TABLE market_data.orderbook_snapshots SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'symbol,venue'
);
SELECT add_compression_policy('market_data.orderbook_snapshots', INTERVAL '1 day');

ALTER TABLE analytics.portfolio_snapshots SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'fund_id'
);
SELECT add_compression_policy('analytics.portfolio_snapshots', INTERVAL '30 days');

ALTER TABLE analytics.risk_timeseries SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'fund_id'
);
SELECT add_compression_policy('analytics.risk_timeseries', INTERVAL '30 days');

-- =============================================================================
-- INDEXES
-- =============================================================================

CREATE INDEX idx_ohlcv_symbol_time ON market_data.ohlcv (symbol, time DESC);
CREATE INDEX idx_ohlcv_venue_time ON market_data.ohlcv (venue, time DESC);
CREATE INDEX idx_ticks_symbol_time ON market_data.ticks (symbol, time DESC);
CREATE INDEX idx_orderbook_symbol_time ON market_data.orderbook_snapshots (symbol, time DESC);
CREATE INDEX idx_funding_symbol_time ON market_data.funding_rates (symbol, time DESC);
CREATE INDEX idx_onchain_chain_type ON market_data.onchain_metrics (chain, metric_type, time DESC);
CREATE INDEX idx_defi_protocol_time ON market_data.defi_metrics (protocol, time DESC);
CREATE INDEX idx_sentiment_symbol_time ON market_data.sentiment_scores (symbol, time DESC);
CREATE INDEX idx_portfolio_fund_time ON analytics.portfolio_snapshots (fund_id, time DESC);
CREATE INDEX idx_agent_signals_type_time ON analytics.agent_signals (agent_type, time DESC);
CREATE INDEX idx_trade_perf_fund_time ON analytics.trade_performance (fund_id, time DESC);
CREATE INDEX idx_risk_fund_time ON analytics.risk_timeseries (fund_id, time DESC);

-- =============================================================================
-- HELPER FUNCTIONS
-- =============================================================================

-- Get latest price for a symbol
CREATE OR REPLACE FUNCTION market_data.get_latest_price(
    p_symbol VARCHAR(20),
    p_venue VARCHAR(50) DEFAULT NULL
)
RETURNS DECIMAL(30, 18) AS $$
DECLARE
    v_price DECIMAL(30, 18);
BEGIN
    SELECT close INTO v_price
    FROM market_data.ohlcv
    WHERE symbol = p_symbol
      AND (p_venue IS NULL OR venue = p_venue)
    ORDER BY time DESC
    LIMIT 1;
    
    RETURN v_price;
END;
$$ LANGUAGE plpgsql;

-- Calculate VWAP for a time period
CREATE OR REPLACE FUNCTION market_data.get_vwap(
    p_symbol VARCHAR(20),
    p_start_time TIMESTAMPTZ,
    p_end_time TIMESTAMPTZ
)
RETURNS DECIMAL(30, 18) AS $$
DECLARE
    v_vwap DECIMAL(30, 18);
BEGIN
    SELECT SUM(close * volume) / NULLIF(SUM(volume), 0)
    INTO v_vwap
    FROM market_data.ohlcv
    WHERE symbol = p_symbol
      AND time BETWEEN p_start_time AND p_end_time;
    
    RETURN v_vwap;
END;
$$ LANGUAGE plpgsql;

-- Calculate returns for a symbol
CREATE OR REPLACE FUNCTION market_data.calculate_returns(
    p_symbol VARCHAR(20),
    p_timeframe VARCHAR(10) DEFAULT '1d',
    p_periods INTEGER DEFAULT 30
)
RETURNS TABLE (
    time TIMESTAMPTZ,
    close DECIMAL(30, 18),
    return_pct DECIMAL(10, 6)
) AS $$
BEGIN
    RETURN QUERY
    SELECT 
        o.time,
        o.close,
        ((o.close - LAG(o.close) OVER (ORDER BY o.time)) / 
         NULLIF(LAG(o.close) OVER (ORDER BY o.time), 0) * 100)::DECIMAL(10, 6) as return_pct
    FROM market_data.ohlcv o
    WHERE o.symbol = p_symbol
      AND o.timeframe = p_timeframe
    ORDER BY o.time DESC
    LIMIT p_periods;
END;
$$ LANGUAGE plpgsql;

-- Calculate volatility (annualized)
CREATE OR REPLACE FUNCTION market_data.calculate_volatility(
    p_symbol VARCHAR(20),
    p_days INTEGER DEFAULT 30
)
RETURNS DECIMAL(10, 6) AS $$
DECLARE
    v_volatility DECIMAL(10, 6);
BEGIN
    WITH returns AS (
        SELECT 
            (close - LAG(close) OVER (ORDER BY time)) / 
            NULLIF(LAG(close) OVER (ORDER BY time), 0) as daily_return
        FROM market_data.ohlcv
        WHERE symbol = p_symbol
          AND timeframe = '1d'
        ORDER BY time DESC
        LIMIT p_days
    )
    SELECT STDDEV(daily_return) * SQRT(365) INTO v_volatility
    FROM returns;
    
    RETURN v_volatility;
END;
$$ LANGUAGE plpgsql;

-- =============================================================================
-- COMPLETED
-- =============================================================================

SELECT 'IQ-167 V5.0 ULTRA TimescaleDB Schema Initialized Successfully' AS status;
