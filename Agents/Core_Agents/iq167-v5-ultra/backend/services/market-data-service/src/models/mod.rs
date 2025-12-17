//! API Models - Request and Response DTOs
//!
//! Data transfer objects for the REST API

use chrono::{DateTime, Utc};
use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use uuid::Uuid;

use crate::domain::*;

// ============================================================================
// Query Parameters
// ============================================================================

/// Query parameters for price endpoints
#[derive(Debug, Clone, Deserialize)]
pub struct PriceQuery {
    pub provider: Option<String>,
    pub currency: Option<String>,  // Quote currency (default: USD)
}

/// Query parameters for price history
#[derive(Debug, Clone, Deserialize)]
pub struct PriceHistoryQuery {
    pub from: Option<DateTime<Utc>>,
    pub to: Option<DateTime<Utc>>,
    pub limit: Option<i32>,
    pub provider: Option<String>,
}

/// Query parameters for OHLCV endpoints
#[derive(Debug, Clone, Deserialize)]
pub struct OhlcvQuery {
    pub timeframe: Option<String>,  // 1m, 5m, 15m, 1h, 4h, 1d, etc.
    pub from: Option<DateTime<Utc>>,
    pub to: Option<DateTime<Utc>>,
    pub limit: Option<i32>,
    pub provider: Option<String>,
}

/// Query parameters for order book
#[derive(Debug, Clone, Deserialize)]
pub struct OrderBookQuery {
    pub depth: Option<i32>,  // Number of levels (default: 20)
    pub provider: Option<String>,
}

/// Query parameters for trades
#[derive(Debug, Clone, Deserialize)]
pub struct TradesQuery {
    pub from: Option<DateTime<Utc>>,
    pub to: Option<DateTime<Utc>>,
    pub limit: Option<i32>,
    pub provider: Option<String>,
}

/// Query parameters for symbol search
#[derive(Debug, Clone, Deserialize)]
pub struct SymbolSearchQuery {
    pub q: String,           // Search query
    pub asset_class: Option<String>,
    pub limit: Option<i32>,
}

/// Query parameters for technical indicators
#[derive(Debug, Clone, Deserialize)]
pub struct IndicatorQuery {
    pub timeframe: Option<String>,
    pub period: Option<i32>,
    pub limit: Option<i32>,
}

// ============================================================================
// Request Bodies
// ============================================================================

/// Request for batch prices
#[derive(Debug, Clone, Deserialize)]
pub struct BatchPriceRequest {
    pub symbols: Vec<String>,
    pub currency: Option<String>,
    pub provider: Option<String>,
}

/// Request for batch OHLCV
#[derive(Debug, Clone, Deserialize)]
pub struct BatchOhlcvRequest {
    pub symbols: Vec<String>,
    pub timeframe: String,
    pub from: Option<DateTime<Utc>>,
    pub to: Option<DateTime<Utc>>,
    pub limit: Option<i32>,
}

// ============================================================================
// Response Bodies
// ============================================================================

/// Price response
#[derive(Debug, Clone, Serialize)]
pub struct PriceResponse {
    pub symbol: String,
    pub price: Decimal,
    pub bid: Option<Decimal>,
    pub ask: Option<Decimal>,
    pub volume_24h: Option<Decimal>,
    pub change_24h: Option<Decimal>,
    pub change_24h_pct: Option<Decimal>,
    pub market_cap: Option<Decimal>,
    pub provider: String,
    pub timestamp: DateTime<Utc>,
}

/// Multiple prices response
#[derive(Debug, Clone, Serialize)]
pub struct PriceListResponse {
    pub prices: Vec<PriceResponse>,
    pub count: usize,
    pub timestamp: DateTime<Utc>,
}

/// Batch price response
#[derive(Debug, Clone, Serialize)]
pub struct BatchPriceResponse {
    pub prices: HashMap<String, PriceResponse>,
    pub missing: Vec<String>,
    pub timestamp: DateTime<Utc>,
}

/// Price history response
#[derive(Debug, Clone, Serialize)]
pub struct PriceHistoryResponse {
    pub symbol: String,
    pub prices: Vec<PricePointResponse>,
    pub count: usize,
    pub from: DateTime<Utc>,
    pub to: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize)]
pub struct PricePointResponse {
    pub price: Decimal,
    pub volume: Option<Decimal>,
    pub timestamp: DateTime<Utc>,
}

/// OHLCV/Candle response
#[derive(Debug, Clone, Serialize)]
pub struct CandleResponse {
    pub symbol: String,
    pub timeframe: String,
    pub open: Decimal,
    pub high: Decimal,
    pub low: Decimal,
    pub close: Decimal,
    pub volume: Decimal,
    pub quote_volume: Option<Decimal>,
    pub trades: Option<i64>,
    pub open_time: DateTime<Utc>,
    pub close_time: DateTime<Utc>,
}

/// OHLCV list response
#[derive(Debug, Clone, Serialize)]
pub struct OhlcvResponse {
    pub symbol: String,
    pub timeframe: String,
    pub candles: Vec<CandleResponse>,
    pub count: usize,
}

/// Batch OHLCV response
#[derive(Debug, Clone, Serialize)]
pub struct BatchOhlcvResponse {
    pub data: HashMap<String, OhlcvResponse>,
    pub missing: Vec<String>,
}

/// Order book response
#[derive(Debug, Clone, Serialize)]
pub struct OrderBookResponse {
    pub symbol: String,
    pub bids: Vec<OrderBookLevelResponse>,
    pub asks: Vec<OrderBookLevelResponse>,
    pub spread: Option<Decimal>,
    pub spread_pct: Option<Decimal>,
    pub mid_price: Option<Decimal>,
    pub timestamp: DateTime<Utc>,
    pub provider: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct OrderBookLevelResponse {
    pub price: Decimal,
    pub quantity: Decimal,
    pub total: Decimal,  // price * quantity
}

/// Order book depth response
#[derive(Debug, Clone, Serialize)]
pub struct DepthResponse {
    pub symbol: String,
    pub bid_depth: Decimal,
    pub ask_depth: Decimal,
    pub bid_depth_usd: Decimal,
    pub ask_depth_usd: Decimal,
    pub imbalance: Decimal,  // (bid - ask) / (bid + ask)
    pub levels: i32,
    pub timestamp: DateTime<Utc>,
}

/// Spread response
#[derive(Debug, Clone, Serialize)]
pub struct SpreadResponse {
    pub symbol: String,
    pub bid: Decimal,
    pub ask: Decimal,
    pub spread: Decimal,
    pub spread_bps: Decimal,
    pub mid_price: Decimal,
    pub timestamp: DateTime<Utc>,
}

/// Trade response
#[derive(Debug, Clone, Serialize)]
pub struct TradeResponse {
    pub id: String,
    pub symbol: String,
    pub price: Decimal,
    pub quantity: Decimal,
    pub quote_quantity: Decimal,
    pub side: String,
    pub is_maker: bool,
    pub traded_at: DateTime<Utc>,
}

/// Trade list response
#[derive(Debug, Clone, Serialize)]
pub struct TradeListResponse {
    pub symbol: String,
    pub trades: Vec<TradeResponse>,
    pub count: usize,
}

/// Ticker response
#[derive(Debug, Clone, Serialize)]
pub struct TickerResponse {
    pub symbol: String,
    pub price: Decimal,
    pub price_change: Decimal,
    pub price_change_pct: Decimal,
    pub high_24h: Decimal,
    pub low_24h: Decimal,
    pub volume_24h: Decimal,
    pub quote_volume_24h: Decimal,
    pub open_price: Decimal,
    pub bid: Option<Decimal>,
    pub ask: Option<Decimal>,
    pub trades_24h: Option<i64>,
    pub updated_at: DateTime<Utc>,
}

/// Ticker list response
#[derive(Debug, Clone, Serialize)]
pub struct TickerListResponse {
    pub tickers: Vec<TickerResponse>,
    pub count: usize,
}

/// Asset response
#[derive(Debug, Clone, Serialize)]
pub struct AssetResponse {
    pub id: Uuid,
    pub symbol: String,
    pub name: String,
    pub asset_class: String,
    pub decimals: i32,
    pub contract_address: Option<String>,
    pub chain: Option<String>,
    pub logo_url: Option<String>,
    pub market_cap_rank: Option<i32>,
    pub is_active: bool,
}

/// Asset list response
#[derive(Debug, Clone, Serialize)]
pub struct AssetListResponse {
    pub assets: Vec<AssetResponse>,
    pub count: usize,
}

/// Symbol response
#[derive(Debug, Clone, Serialize)]
pub struct SymbolResponse {
    pub symbol: String,
    pub base_asset: String,
    pub quote_asset: String,
    pub asset_class: String,
    pub min_quantity: Option<Decimal>,
    pub max_quantity: Option<Decimal>,
    pub quantity_precision: i32,
    pub price_precision: i32,
    pub min_notional: Option<Decimal>,
    pub providers: Vec<String>,
    pub is_active: bool,
}

/// Symbol list response
#[derive(Debug, Clone, Serialize)]
pub struct SymbolListResponse {
    pub symbols: Vec<SymbolResponse>,
    pub count: usize,
}

/// Symbol search response
#[derive(Debug, Clone, Serialize)]
pub struct SymbolSearchResponse {
    pub results: Vec<SymbolResponse>,
    pub query: String,
    pub count: usize,
}

/// Technical indicators response
#[derive(Debug, Clone, Serialize)]
pub struct IndicatorsResponse {
    pub symbol: String,
    pub timeframe: String,
    pub sma_20: Option<Decimal>,
    pub sma_50: Option<Decimal>,
    pub sma_200: Option<Decimal>,
    pub ema_9: Option<Decimal>,
    pub ema_21: Option<Decimal>,
    pub ema_55: Option<Decimal>,
    pub rsi_14: Option<Decimal>,
    pub macd: Option<MacdResponse>,
    pub bollinger: Option<BollingerResponse>,
    pub atr_14: Option<Decimal>,
    pub timestamp: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize)]
pub struct MacdResponse {
    pub macd_line: Decimal,
    pub signal_line: Decimal,
    pub histogram: Decimal,
}

#[derive(Debug, Clone, Serialize)]
pub struct BollingerResponse {
    pub upper_band: Decimal,
    pub middle_band: Decimal,
    pub lower_band: Decimal,
    pub bandwidth: Decimal,
}

/// SMA response
#[derive(Debug, Clone, Serialize)]
pub struct SmaResponse {
    pub symbol: String,
    pub period: i32,
    pub values: Vec<IndicatorValueResponse>,
}

/// EMA response
#[derive(Debug, Clone, Serialize)]
pub struct EmaResponse {
    pub symbol: String,
    pub period: i32,
    pub values: Vec<IndicatorValueResponse>,
}

/// RSI response
#[derive(Debug, Clone, Serialize)]
pub struct RsiResponse {
    pub symbol: String,
    pub period: i32,
    pub values: Vec<RsiValueResponse>,
}

#[derive(Debug, Clone, Serialize)]
pub struct IndicatorValueResponse {
    pub value: Decimal,
    pub timestamp: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize)]
pub struct RsiValueResponse {
    pub value: Decimal,
    pub overbought: bool,
    pub oversold: bool,
    pub timestamp: DateTime<Utc>,
}

/// Provider response
#[derive(Debug, Clone, Serialize)]
pub struct ProviderResponse {
    pub id: String,
    pub name: String,
    pub provider_type: String,
    pub is_enabled: bool,
    pub is_connected: bool,
    pub supported_symbols: i32,
    pub rate_limit_remaining: Option<i32>,
    pub last_heartbeat: Option<DateTime<Utc>>,
    pub error_count: i32,
}

/// Provider list response
#[derive(Debug, Clone, Serialize)]
pub struct ProviderListResponse {
    pub providers: Vec<ProviderResponse>,
    pub connected: i32,
    pub total: i32,
}

// ============================================================================
// Health & Status Responses
// ============================================================================

/// Health check response
#[derive(Debug, Clone, Serialize)]
pub struct HealthResponse {
    pub status: String,
    pub service: String,
    pub version: String,
    pub timestamp: DateTime<Utc>,
}

/// Readiness check response
#[derive(Debug, Clone, Serialize)]
pub struct ReadyResponse {
    pub status: String,
    pub checks: HashMap<String, CheckResult>,
}

#[derive(Debug, Clone, Serialize)]
pub struct CheckResult {
    pub status: String,
    pub latency_ms: Option<f64>,
    pub error: Option<String>,
}

/// System status response
#[derive(Debug, Clone, Serialize)]
pub struct SystemStatusResponse {
    pub status: String,
    pub uptime_secs: u64,
    pub memory_used_mb: u64,
    pub cpu_usage_pct: f64,
    pub database: ComponentStatus,
    pub redis: ComponentStatus,
    pub kafka: ComponentStatus,
    pub providers: ComponentStatus,
    pub active_subscriptions: i32,
    pub ws_connections: i32,
    pub prices_cached: i32,
    pub requests_per_minute: i32,
}

#[derive(Debug, Clone, Serialize)]
pub struct ComponentStatus {
    pub status: String,
    pub connected: bool,
    pub latency_ms: Option<f64>,
    pub error: Option<String>,
}

/// Error response
#[derive(Debug, Clone, Serialize)]
pub struct ErrorResponse {
    pub error: String,
    pub code: String,
    pub details: Option<serde_json::Value>,
    pub request_id: Option<String>,
    pub timestamp: DateTime<Utc>,
}
