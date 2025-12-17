//! Domain Models for Market Data
//!
//! Core entities: Price, OHLCV, OrderBook, Trade, Ticker, Asset

use chrono::{DateTime, Utc};
use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};
use sqlx::FromRow;
use uuid::Uuid;

// ============================================================================
// Enums
// ============================================================================

/// Asset class enumeration
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, sqlx::Type)]
#[sqlx(type_name = "asset_class", rename_all = "snake_case")]
#[serde(rename_all = "snake_case")]
pub enum AssetClass {
    Crypto,
    Equity,
    FixedIncome,
    Commodity,
    Forex,
    Derivative,
}

/// Data provider type
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, sqlx::Type)]
#[sqlx(type_name = "provider_type", rename_all = "snake_case")]
#[serde(rename_all = "snake_case")]
pub enum ProviderType {
    Dex,
    Cex,
    Aggregator,
    Oracle,
    TradFi,
}

/// Timeframe for OHLCV data
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, Hash)]
#[serde(rename_all = "lowercase")]
pub enum Timeframe {
    #[serde(rename = "1s")]
    Second1,
    #[serde(rename = "1m")]
    Minute1,
    #[serde(rename = "3m")]
    Minute3,
    #[serde(rename = "5m")]
    Minute5,
    #[serde(rename = "15m")]
    Minute15,
    #[serde(rename = "30m")]
    Minute30,
    #[serde(rename = "1h")]
    Hour1,
    #[serde(rename = "2h")]
    Hour2,
    #[serde(rename = "4h")]
    Hour4,
    #[serde(rename = "6h")]
    Hour6,
    #[serde(rename = "8h")]
    Hour8,
    #[serde(rename = "12h")]
    Hour12,
    #[serde(rename = "1d")]
    Day1,
    #[serde(rename = "3d")]
    Day3,
    #[serde(rename = "1w")]
    Week1,
    #[serde(rename = "1M")]
    Month1,
}

impl Timeframe {
    /// Get the duration in seconds
    pub fn seconds(&self) -> i64 {
        match self {
            Timeframe::Second1 => 1,
            Timeframe::Minute1 => 60,
            Timeframe::Minute3 => 180,
            Timeframe::Minute5 => 300,
            Timeframe::Minute15 => 900,
            Timeframe::Minute30 => 1800,
            Timeframe::Hour1 => 3600,
            Timeframe::Hour2 => 7200,
            Timeframe::Hour4 => 14400,
            Timeframe::Hour6 => 21600,
            Timeframe::Hour8 => 28800,
            Timeframe::Hour12 => 43200,
            Timeframe::Day1 => 86400,
            Timeframe::Day3 => 259200,
            Timeframe::Week1 => 604800,
            Timeframe::Month1 => 2592000,
        }
    }
    
    /// Parse from string
    pub fn from_str(s: &str) -> Option<Self> {
        match s.to_lowercase().as_str() {
            "1s" => Some(Timeframe::Second1),
            "1m" => Some(Timeframe::Minute1),
            "3m" => Some(Timeframe::Minute3),
            "5m" => Some(Timeframe::Minute5),
            "15m" => Some(Timeframe::Minute15),
            "30m" => Some(Timeframe::Minute30),
            "1h" => Some(Timeframe::Hour1),
            "2h" => Some(Timeframe::Hour2),
            "4h" => Some(Timeframe::Hour4),
            "6h" => Some(Timeframe::Hour6),
            "8h" => Some(Timeframe::Hour8),
            "12h" => Some(Timeframe::Hour12),
            "1d" => Some(Timeframe::Day1),
            "3d" => Some(Timeframe::Day3),
            "1w" => Some(Timeframe::Week1),
            "1M" | "1mo" => Some(Timeframe::Month1),
            _ => None,
        }
    }
}

impl std::fmt::Display for Timeframe {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        let s = match self {
            Timeframe::Second1 => "1s",
            Timeframe::Minute1 => "1m",
            Timeframe::Minute3 => "3m",
            Timeframe::Minute5 => "5m",
            Timeframe::Minute15 => "15m",
            Timeframe::Minute30 => "30m",
            Timeframe::Hour1 => "1h",
            Timeframe::Hour2 => "2h",
            Timeframe::Hour4 => "4h",
            Timeframe::Hour6 => "6h",
            Timeframe::Hour8 => "8h",
            Timeframe::Hour12 => "12h",
            Timeframe::Day1 => "1d",
            Timeframe::Day3 => "3d",
            Timeframe::Week1 => "1w",
            Timeframe::Month1 => "1M",
        };
        write!(f, "{}", s)
    }
}

/// Trade side
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, sqlx::Type)]
#[sqlx(type_name = "trade_side", rename_all = "snake_case")]
#[serde(rename_all = "lowercase")]
pub enum TradeSide {
    Buy,
    Sell,
}

/// Connection status
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ConnectionStatus {
    Connected,
    Disconnected,
    Connecting,
    Error,
    RateLimited,
}

// ============================================================================
// Core Entities
// ============================================================================

/// Real-time price tick
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PriceTick {
    pub symbol: String,
    pub price: Decimal,
    pub bid: Option<Decimal>,
    pub ask: Option<Decimal>,
    pub volume_24h: Option<Decimal>,
    pub change_24h: Option<Decimal>,
    pub change_24h_pct: Option<Decimal>,
    pub provider: String,
    pub timestamp: DateTime<Utc>,
}

/// Historical price point
#[derive(Debug, Clone, Serialize, Deserialize, FromRow)]
pub struct PricePoint {
    pub id: Uuid,
    pub symbol: String,
    pub price: Decimal,
    pub volume: Option<Decimal>,
    pub provider: String,
    pub timestamp: DateTime<Utc>,
    pub created_at: DateTime<Utc>,
}

/// OHLCV candlestick data
#[derive(Debug, Clone, Serialize, Deserialize, FromRow)]
pub struct Candle {
    pub id: Uuid,
    pub symbol: String,
    pub timeframe: String,
    pub open: Decimal,
    pub high: Decimal,
    pub low: Decimal,
    pub close: Decimal,
    pub volume: Decimal,
    pub quote_volume: Option<Decimal>,
    pub trades: Option<i64>,
    pub taker_buy_volume: Option<Decimal>,
    pub taker_sell_volume: Option<Decimal>,
    pub open_time: DateTime<Utc>,
    pub close_time: DateTime<Utc>,
    pub provider: String,
    pub created_at: DateTime<Utc>,
}

/// Order book entry (bid or ask level)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OrderBookLevel {
    pub price: Decimal,
    pub quantity: Decimal,
    pub orders: Option<i32>,  // Number of orders at this level
}

/// Order book snapshot
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OrderBook {
    pub symbol: String,
    pub bids: Vec<OrderBookLevel>,
    pub asks: Vec<OrderBookLevel>,
    pub last_update_id: Option<i64>,
    pub timestamp: DateTime<Utc>,
    pub provider: String,
}

impl OrderBook {
    /// Get best bid price
    pub fn best_bid(&self) -> Option<Decimal> {
        self.bids.first().map(|l| l.price)
    }
    
    /// Get best ask price
    pub fn best_ask(&self) -> Option<Decimal> {
        self.asks.first().map(|l| l.price)
    }
    
    /// Get mid price
    pub fn mid_price(&self) -> Option<Decimal> {
        match (self.best_bid(), self.best_ask()) {
            (Some(bid), Some(ask)) => Some((bid + ask) / Decimal::from(2)),
            _ => None,
        }
    }
    
    /// Get spread in basis points
    pub fn spread_bps(&self) -> Option<Decimal> {
        match (self.best_bid(), self.best_ask()) {
            (Some(bid), Some(ask)) if bid > Decimal::ZERO => {
                Some((ask - bid) / bid * Decimal::from(10000))
            }
            _ => None,
        }
    }
    
    /// Get total bid depth (sum of all bid quantities)
    pub fn total_bid_depth(&self) -> Decimal {
        self.bids.iter().map(|l| l.quantity).sum()
    }
    
    /// Get total ask depth
    pub fn total_ask_depth(&self) -> Decimal {
        self.asks.iter().map(|l| l.quantity).sum()
    }
}

/// Individual trade
#[derive(Debug, Clone, Serialize, Deserialize, FromRow)]
pub struct Trade {
    pub id: Uuid,
    pub symbol: String,
    pub trade_id: String,  // Exchange trade ID
    pub price: Decimal,
    pub quantity: Decimal,
    pub quote_quantity: Decimal,
    pub side: TradeSide,
    pub is_maker: bool,
    pub provider: String,
    pub traded_at: DateTime<Utc>,
    pub created_at: DateTime<Utc>,
}

/// 24-hour ticker statistics
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Ticker24h {
    pub symbol: String,
    pub price: Decimal,
    pub price_change: Decimal,
    pub price_change_pct: Decimal,
    pub high_24h: Decimal,
    pub low_24h: Decimal,
    pub volume_24h: Decimal,
    pub quote_volume_24h: Decimal,
    pub open_price: Decimal,
    pub prev_close: Option<Decimal>,
    pub weighted_avg_price: Option<Decimal>,
    pub bid: Option<Decimal>,
    pub ask: Option<Decimal>,
    pub trades_24h: Option<i64>,
    pub open_time: DateTime<Utc>,
    pub close_time: DateTime<Utc>,
    pub provider: String,
    pub updated_at: DateTime<Utc>,
}

/// Asset/Token information
#[derive(Debug, Clone, Serialize, Deserialize, FromRow)]
pub struct Asset {
    pub id: Uuid,
    pub symbol: String,
    pub name: String,
    pub asset_class: AssetClass,
    pub decimals: i32,
    pub contract_address: Option<String>,
    pub chain: Option<String>,
    pub logo_url: Option<String>,
    pub coingecko_id: Option<String>,
    pub market_cap_rank: Option<i32>,
    pub is_active: bool,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

/// Trading pair/symbol information
#[derive(Debug, Clone, Serialize, Deserialize, FromRow)]
pub struct Symbol {
    pub id: Uuid,
    pub symbol: String,
    pub base_asset: String,
    pub quote_asset: String,
    pub asset_class: AssetClass,
    pub min_quantity: Option<Decimal>,
    pub max_quantity: Option<Decimal>,
    pub quantity_precision: i32,
    pub price_precision: i32,
    pub min_notional: Option<Decimal>,
    pub is_active: bool,
    pub providers: Vec<String>,  // Which providers support this symbol
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

/// Data provider information
#[derive(Debug, Clone, Serialize, Deserialize, FromRow)]
pub struct Provider {
    pub id: String,
    pub name: String,
    pub provider_type: ProviderType,
    pub is_enabled: bool,
    pub is_connected: bool,
    pub supported_symbols: i32,
    pub rate_limit_remaining: Option<i32>,
    pub rate_limit_reset: Option<DateTime<Utc>>,
    pub last_heartbeat: Option<DateTime<Utc>>,
    pub error_count: i32,
    pub last_error: Option<String>,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

// ============================================================================
// Technical Indicators
// ============================================================================

/// Simple Moving Average result
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SmaResult {
    pub symbol: String,
    pub period: i32,
    pub value: Decimal,
    pub timestamp: DateTime<Utc>,
}

/// Exponential Moving Average result
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EmaResult {
    pub symbol: String,
    pub period: i32,
    pub value: Decimal,
    pub timestamp: DateTime<Utc>,
}

/// RSI (Relative Strength Index) result
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RsiResult {
    pub symbol: String,
    pub period: i32,
    pub value: Decimal,
    pub overbought: bool,  // > 70
    pub oversold: bool,    // < 30
    pub timestamp: DateTime<Utc>,
}

/// MACD (Moving Average Convergence Divergence) result
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MacdResult {
    pub symbol: String,
    pub macd_line: Decimal,
    pub signal_line: Decimal,
    pub histogram: Decimal,
    pub fast_period: i32,
    pub slow_period: i32,
    pub signal_period: i32,
    pub timestamp: DateTime<Utc>,
}

/// Bollinger Bands result
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BollingerResult {
    pub symbol: String,
    pub upper_band: Decimal,
    pub middle_band: Decimal,
    pub lower_band: Decimal,
    pub bandwidth: Decimal,
    pub percent_b: Decimal,
    pub period: i32,
    pub std_dev: f64,
    pub timestamp: DateTime<Utc>,
}

/// Combined technical indicators
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TechnicalIndicators {
    pub symbol: String,
    pub timeframe: String,
    pub sma_20: Option<Decimal>,
    pub sma_50: Option<Decimal>,
    pub sma_200: Option<Decimal>,
    pub ema_9: Option<Decimal>,
    pub ema_21: Option<Decimal>,
    pub ema_55: Option<Decimal>,
    pub rsi_14: Option<Decimal>,
    pub macd: Option<MacdResult>,
    pub bollinger: Option<BollingerResult>,
    pub atr_14: Option<Decimal>,
    pub adx_14: Option<Decimal>,
    pub timestamp: DateTime<Utc>,
}

// ============================================================================
// WebSocket Events
// ============================================================================

/// WebSocket subscription channel
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SubscriptionChannel {
    Price { symbol: String },
    Ohlcv { symbol: String, timeframe: String },
    OrderBook { symbol: String, depth: Option<i32> },
    Trades { symbol: String },
    Ticker { symbol: String },
}

/// WebSocket message types
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "type", content = "data")]
pub enum WsEvent {
    // Subscription management
    Subscribe { channels: Vec<SubscriptionChannel> },
    Unsubscribe { channels: Vec<SubscriptionChannel> },
    Subscribed { channels: Vec<String> },
    Unsubscribed { channels: Vec<String> },
    
    // Heartbeat
    Ping { timestamp: i64 },
    Pong { timestamp: i64 },
    
    // Data updates
    PriceUpdate(PriceTick),
    CandleUpdate(Candle),
    OrderBookUpdate(OrderBook),
    TradeUpdate(Trade),
    TickerUpdate(Ticker24h),
    
    // Errors
    Error { code: String, message: String },
}
