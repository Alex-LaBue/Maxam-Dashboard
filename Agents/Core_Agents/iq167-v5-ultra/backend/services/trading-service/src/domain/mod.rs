//! Domain models for the Trading Service
//! 
//! Contains core trading entities: Order, Position, Fill, and related types.
//! All monetary values use Decimal for precision.

use chrono::{DateTime, Utc};
use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};
use sqlx::FromRow;
use uuid::Uuid;
use std::collections::HashMap;

// ============================================================================
// Order Types and Enums
// ============================================================================

/// Order side (buy or sell)
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, sqlx::Type)]
#[sqlx(type_name = "order_side", rename_all = "lowercase")]
#[serde(rename_all = "lowercase")]
pub enum OrderSide {
    Buy,
    Sell,
}

impl std::fmt::Display for OrderSide {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            OrderSide::Buy => write!(f, "buy"),
            OrderSide::Sell => write!(f, "sell"),
        }
    }
}

/// Order type
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, sqlx::Type)]
#[sqlx(type_name = "order_type", rename_all = "snake_case")]
#[serde(rename_all = "snake_case")]
pub enum OrderType {
    Market,
    Limit,
    StopLoss,
    StopLimit,
    TakeProfit,
    TrailingStop,
    Twap,
    Vwap,
    Iceberg,
}

impl std::fmt::Display for OrderType {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            OrderType::Market => write!(f, "market"),
            OrderType::Limit => write!(f, "limit"),
            OrderType::StopLoss => write!(f, "stop_loss"),
            OrderType::StopLimit => write!(f, "stop_limit"),
            OrderType::TakeProfit => write!(f, "take_profit"),
            OrderType::TrailingStop => write!(f, "trailing_stop"),
            OrderType::Twap => write!(f, "twap"),
            OrderType::Vwap => write!(f, "vwap"),
            OrderType::Iceberg => write!(f, "iceberg"),
        }
    }
}

/// Order status
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, sqlx::Type)]
#[sqlx(type_name = "order_status", rename_all = "snake_case")]
#[serde(rename_all = "snake_case")]
pub enum OrderStatus {
    Pending,          // Order created, not yet submitted
    Submitted,        // Submitted to venue
    Accepted,         // Accepted by venue
    PartiallyFilled,  // Partially executed
    Filled,           // Fully executed
    Cancelled,        // Cancelled by user or system
    Rejected,         // Rejected by venue
    Expired,          // Order expired (TTL exceeded)
    Failed,           // Execution failed
}

impl OrderStatus {
    /// Check if order is in a terminal state
    pub fn is_terminal(&self) -> bool {
        matches!(
            self,
            OrderStatus::Filled | OrderStatus::Cancelled | OrderStatus::Rejected |
            OrderStatus::Expired | OrderStatus::Failed
        )
    }
    
    /// Check if order is active (can be modified/cancelled)
    pub fn is_active(&self) -> bool {
        matches!(
            self,
            OrderStatus::Pending | OrderStatus::Submitted | OrderStatus::Accepted |
            OrderStatus::PartiallyFilled
        )
    }
}

/// Time in force for orders
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, sqlx::Type)]
#[sqlx(type_name = "time_in_force", rename_all = "UPPERCASE")]
#[serde(rename_all = "UPPERCASE")]
pub enum TimeInForce {
    GTC,   // Good Till Cancelled
    IOC,   // Immediate or Cancel
    FOK,   // Fill or Kill
    GTD,   // Good Till Date
    DAY,   // Day order (cancel at market close)
}

/// Asset class
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, sqlx::Type)]
#[sqlx(type_name = "asset_class", rename_all = "snake_case")]
#[serde(rename_all = "snake_case")]
pub enum AssetClass {
    Crypto,
    Equity,
    FixedIncome,
    Commodity,
    Forex,
    Derivative,
    Reit,
}

/// Venue type
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, sqlx::Type)]
#[sqlx(type_name = "venue_type", rename_all = "snake_case")]
#[serde(rename_all = "snake_case")]
pub enum VenueType {
    Dex,       // Decentralized exchange
    Cex,       // Centralized exchange
    Broker,    // Traditional broker
    Otc,       // Over-the-counter
    Prime,     // Prime broker
}

// ============================================================================
// Core Entities
// ============================================================================

/// Trading Order
#[derive(Debug, Clone, Serialize, Deserialize, FromRow)]
pub struct Order {
    pub id: Uuid,
    pub fund_id: Uuid,
    pub user_id: Uuid,
    pub client_order_id: String,
    pub parent_order_id: Option<Uuid>,  // For child orders (TWAP slices, etc.)
    
    // Asset identification
    pub symbol: String,
    pub base_asset: String,
    pub quote_asset: String,
    pub asset_class: AssetClass,
    
    // Order details
    pub side: OrderSide,
    pub order_type: OrderType,
    pub status: OrderStatus,
    pub time_in_force: TimeInForce,
    
    // Quantities (in base asset units)
    pub quantity: Decimal,
    pub filled_quantity: Decimal,
    pub remaining_quantity: Decimal,
    
    // Prices
    pub price: Option<Decimal>,            // Limit price
    pub stop_price: Option<Decimal>,       // Stop trigger price
    pub avg_fill_price: Option<Decimal>,   // Average filled price
    pub trailing_offset: Option<Decimal>,  // For trailing stops (in bps or absolute)
    
    // Execution details
    pub venue_id: Option<String>,
    pub venue_order_id: Option<String>,
    pub venue_type: Option<VenueType>,
    
    // Cost tracking
    pub total_cost: Decimal,               // Total cost in quote currency
    pub total_fees: Decimal,               // Total fees paid
    pub fee_currency: Option<String>,
    
    // Algorithm parameters (for TWAP/VWAP/Iceberg)
    #[sqlx(json)]
    pub algo_params: Option<AlgoParams>,
    
    // Risk/Control
    pub max_slippage_bps: Option<i32>,
    pub source: OrderSource,
    pub strategy_id: Option<Uuid>,
    pub agent_id: Option<Uuid>,
    
    // Metadata
    #[sqlx(json)]
    pub metadata: Option<serde_json::Value>,
    pub error_message: Option<String>,
    pub error_code: Option<String>,
    
    // Timestamps
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
    pub submitted_at: Option<DateTime<Utc>>,
    pub filled_at: Option<DateTime<Utc>>,
    pub cancelled_at: Option<DateTime<Utc>>,
    pub expires_at: Option<DateTime<Utc>>,
}

/// Order source (who created the order)
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, sqlx::Type)]
#[sqlx(type_name = "order_source", rename_all = "snake_case")]
#[serde(rename_all = "snake_case")]
pub enum OrderSource {
    Manual,           // User-initiated
    Strategy,         // Strategy-generated
    Agent,            // AI agent generated
    System,           // System (rebalancing, liquidation)
    Api,              // External API
    StopLoss,         // Stop loss trigger
    TakeProfit,       // Take profit trigger
}

/// Algorithm parameters for advanced order types
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AlgoParams {
    // TWAP parameters
    pub duration_secs: Option<u64>,
    pub interval_secs: Option<u64>,
    pub slices: Option<u32>,
    
    // VWAP parameters
    pub participation_rate: Option<f64>,  // As percentage of market volume
    
    // Iceberg parameters
    pub display_quantity: Option<Decimal>,
    pub variance_pct: Option<f64>,
    
    // Common
    pub start_time: Option<DateTime<Utc>>,
    pub end_time: Option<DateTime<Utc>>,
    pub randomize: Option<bool>,
}

/// Trade Fill (execution record)
#[derive(Debug, Clone, Serialize, Deserialize, FromRow)]
pub struct Fill {
    pub id: Uuid,
    pub order_id: Uuid,
    pub fund_id: Uuid,
    
    // Asset
    pub symbol: String,
    pub base_asset: String,
    pub quote_asset: String,
    
    // Execution details
    pub side: OrderSide,
    pub quantity: Decimal,
    pub price: Decimal,
    pub total_value: Decimal,
    
    // Fees
    pub fee_amount: Decimal,
    pub fee_currency: String,
    pub fee_rate_bps: Decimal,
    
    // Venue details
    pub venue_id: String,
    pub venue_type: VenueType,
    pub venue_fill_id: String,
    pub venue_trade_id: Option<String>,
    
    // Liquidity
    pub liquidity_type: LiquidityType,
    
    // Slippage tracking
    pub expected_price: Option<Decimal>,
    pub slippage_bps: Option<Decimal>,
    
    // Timestamps
    pub executed_at: DateTime<Utc>,
    pub settled_at: Option<DateTime<Utc>>,
    pub created_at: DateTime<Utc>,
    
    // Metadata
    #[sqlx(json)]
    pub metadata: Option<serde_json::Value>,
}

/// Liquidity type for fills
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, sqlx::Type)]
#[sqlx(type_name = "liquidity_type", rename_all = "lowercase")]
#[serde(rename_all = "lowercase")]
pub enum LiquidityType {
    Maker,   // Added liquidity (limit order resting)
    Taker,   // Took liquidity (market order or crossing)
    Unknown,
}

/// Position in a specific asset
#[derive(Debug, Clone, Serialize, Deserialize, FromRow)]
pub struct Position {
    pub id: Uuid,
    pub fund_id: Uuid,
    pub symbol: String,
    pub base_asset: String,
    pub quote_asset: String,
    pub asset_class: AssetClass,
    
    // Current position
    pub side: PositionSide,
    pub quantity: Decimal,
    pub avg_entry_price: Decimal,
    pub current_price: Decimal,
    
    // Cost basis
    pub cost_basis: Decimal,          // Total cost in quote currency
    pub realized_pnl: Decimal,        // Realized P&L
    pub unrealized_pnl: Decimal,      // Unrealized P&L
    pub total_fees_paid: Decimal,
    
    // Risk management
    pub stop_loss_price: Option<Decimal>,
    pub take_profit_price: Option<Decimal>,
    pub liquidation_price: Option<Decimal>,
    pub margin_used: Option<Decimal>,
    pub leverage: Option<Decimal>,
    
    // Stats
    pub entry_count: i32,             // Number of entries
    pub exit_count: i32,              // Number of exits
    pub max_size: Decimal,            // Maximum position size reached
    pub min_size: Decimal,            // Minimum position size reached
    
    // Metadata
    pub strategy_id: Option<Uuid>,
    pub agent_id: Option<Uuid>,
    #[sqlx(json)]
    pub metadata: Option<serde_json::Value>,
    
    // Timestamps
    pub opened_at: DateTime<Utc>,
    pub last_updated_at: DateTime<Utc>,
    pub closed_at: Option<DateTime<Utc>>,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

/// Position side
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, sqlx::Type)]
#[sqlx(type_name = "position_side", rename_all = "lowercase")]
#[serde(rename_all = "lowercase")]
pub enum PositionSide {
    Long,
    Short,
    Flat,  // No position
}

/// Trading Venue
#[derive(Debug, Clone, Serialize, Deserialize, FromRow)]
pub struct Venue {
    pub id: String,
    pub name: String,
    pub venue_type: VenueType,
    pub is_enabled: bool,
    pub is_connected: bool,
    
    // Supported assets
    #[sqlx(json)]
    pub supported_assets: Vec<String>,
    #[sqlx(json)]
    pub supported_order_types: Vec<OrderType>,
    
    // Fee structure
    pub maker_fee_bps: Decimal,
    pub taker_fee_bps: Decimal,
    
    // Limits
    pub min_order_size_usd: Decimal,
    pub max_order_size_usd: Decimal,
    
    // Rate limiting
    pub rate_limit_per_second: i32,
    pub rate_limit_per_minute: i32,
    
    // Status
    pub last_heartbeat: Option<DateTime<Utc>>,
    pub connection_status: ConnectionStatus,
    pub error_count: i32,
    
    // Timestamps
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

/// Venue connection status
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, sqlx::Type)]
#[sqlx(type_name = "connection_status", rename_all = "snake_case")]
#[serde(rename_all = "snake_case")]
pub enum ConnectionStatus {
    Connected,
    Disconnected,
    Connecting,
    Error,
    RateLimited,
    Maintenance,
}

/// Trading Session
#[derive(Debug, Clone, Serialize, Deserialize, FromRow)]
pub struct TradingSession {
    pub id: Uuid,
    pub fund_id: Uuid,
    pub name: String,
    pub description: Option<String>,
    pub status: SessionStatus,
    
    // Configuration
    #[sqlx(json)]
    pub allowed_symbols: Vec<String>,
    #[sqlx(json)]
    pub allowed_venues: Vec<String>,
    pub max_orders_per_minute: i32,
    pub max_position_value_usd: Decimal,
    pub max_daily_loss_usd: Decimal,
    
    // Stats
    pub orders_executed: i32,
    pub total_volume_usd: Decimal,
    pub realized_pnl: Decimal,
    
    // Timestamps
    pub started_at: Option<DateTime<Utc>>,
    pub stopped_at: Option<DateTime<Utc>>,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

/// Trading session status
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, sqlx::Type)]
#[sqlx(type_name = "session_status", rename_all = "snake_case")]
#[serde(rename_all = "snake_case")]
pub enum SessionStatus {
    Inactive,
    Active,
    Paused,
    Stopped,
}

// ============================================================================
// Events
// ============================================================================

/// Trading event types for pub/sub
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "type", content = "data")]
pub enum TradingEvent {
    OrderCreated(OrderEvent),
    OrderUpdated(OrderEvent),
    OrderCancelled(OrderEvent),
    OrderFilled(OrderEvent),
    OrderFailed(OrderEvent),
    
    FillReceived(FillEvent),
    
    PositionOpened(PositionEvent),
    PositionUpdated(PositionEvent),
    PositionClosed(PositionEvent),
    
    VenueConnected(VenueEvent),
    VenueDisconnected(VenueEvent),
    VenueError(VenueEvent),
    
    RiskAlert(RiskAlertEvent),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OrderEvent {
    pub order_id: Uuid,
    pub fund_id: Uuid,
    pub symbol: String,
    pub side: OrderSide,
    pub status: OrderStatus,
    pub quantity: Decimal,
    pub filled_quantity: Decimal,
    pub price: Option<Decimal>,
    pub avg_fill_price: Option<Decimal>,
    pub timestamp: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FillEvent {
    pub fill_id: Uuid,
    pub order_id: Uuid,
    pub fund_id: Uuid,
    pub symbol: String,
    pub side: OrderSide,
    pub quantity: Decimal,
    pub price: Decimal,
    pub fee: Decimal,
    pub venue_id: String,
    pub timestamp: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PositionEvent {
    pub position_id: Uuid,
    pub fund_id: Uuid,
    pub symbol: String,
    pub side: PositionSide,
    pub quantity: Decimal,
    pub avg_entry_price: Decimal,
    pub current_price: Decimal,
    pub unrealized_pnl: Decimal,
    pub timestamp: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VenueEvent {
    pub venue_id: String,
    pub venue_type: VenueType,
    pub status: ConnectionStatus,
    pub message: Option<String>,
    pub timestamp: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RiskAlertEvent {
    pub alert_id: Uuid,
    pub fund_id: Uuid,
    pub alert_type: RiskAlertType,
    pub severity: AlertSeverity,
    pub message: String,
    pub details: serde_json::Value,
    pub timestamp: DateTime<Utc>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RiskAlertType {
    DailyLossLimit,
    PositionLimit,
    ConcentrationLimit,
    LeverageLimit,
    SlippageExceeded,
    OrderFailed,
    VenueError,
    LiquidationRisk,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum AlertSeverity {
    Low,
    Medium,
    High,
    Critical,
}
