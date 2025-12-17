//! API Models - Request and Response DTOs
//!
//! Contains all request/response structures for the REST API endpoints.

use chrono::{DateTime, Utc};
use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};
use uuid::Uuid;
use validator::Validate;

use crate::domain::{
    OrderSide, OrderType, OrderStatus, TimeInForce, AssetClass, VenueType,
    PositionSide, ConnectionStatus, SessionStatus, AlgoParams,
};

// ============================================================================
// Order Requests
// ============================================================================

/// Request to create a new order
#[derive(Debug, Clone, Serialize, Deserialize, Validate)]
pub struct CreateOrderRequest {
    #[validate(length(min = 1, max = 50))]
    pub client_order_id: Option<String>,
    
    #[validate(length(min = 1, max = 20))]
    pub symbol: String,
    
    pub side: OrderSide,
    pub order_type: OrderType,
    
    #[validate(range(min = 0.0))]
    pub quantity: Decimal,
    
    pub price: Option<Decimal>,
    pub stop_price: Option<Decimal>,
    
    #[serde(default = "default_tif")]
    pub time_in_force: TimeInForce,
    
    pub expires_at: Option<DateTime<Utc>>,
    
    // Risk controls
    #[validate(range(min = 0, max = 1000))]
    pub max_slippage_bps: Option<i32>,
    
    // Execution preferences
    pub venue_id: Option<String>,
    pub use_smart_routing: Option<bool>,
    
    // Algorithm parameters
    pub algo_params: Option<AlgoParams>,
    
    // Attribution
    pub strategy_id: Option<Uuid>,
    pub agent_id: Option<Uuid>,
    
    // Custom metadata
    pub metadata: Option<serde_json::Value>,
}

fn default_tif() -> TimeInForce {
    TimeInForce::GTC
}

/// Request to update an existing order
#[derive(Debug, Clone, Serialize, Deserialize, Validate)]
pub struct UpdateOrderRequest {
    pub quantity: Option<Decimal>,
    pub price: Option<Decimal>,
    pub stop_price: Option<Decimal>,
    pub expires_at: Option<DateTime<Utc>>,
}

/// Request to cancel an order
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CancelOrderRequest {
    pub reason: Option<String>,
}

/// Request for bulk order creation
#[derive(Debug, Clone, Serialize, Deserialize, Validate)]
pub struct BulkOrderRequest {
    #[validate(length(min = 1, max = 100))]
    pub orders: Vec<CreateOrderRequest>,
    
    pub atomic: Option<bool>,  // All or nothing
}

/// Request for bulk order cancellation
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BulkCancelRequest {
    pub order_ids: Option<Vec<Uuid>>,
    pub symbol: Option<String>,
    pub side: Option<OrderSide>,
    pub cancel_all: Option<bool>,
}

/// Smart routing request
#[derive(Debug, Clone, Serialize, Deserialize, Validate)]
pub struct SmartRouteRequest {
    #[validate(length(min = 1, max = 20))]
    pub symbol: String,
    
    pub side: OrderSide,
    
    #[validate(range(min = 0.0))]
    pub quantity: Decimal,
    
    pub max_slippage_bps: Option<i32>,
    pub urgency: Option<Urgency>,
    pub excluded_venues: Option<Vec<String>>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Urgency {
    Low,      // Minimize cost, more time
    Medium,   // Balanced
    High,     // Execute quickly, accept higher cost
}

// ============================================================================
// Order Responses
// ============================================================================

/// Order response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OrderResponse {
    pub id: Uuid,
    pub client_order_id: String,
    pub parent_order_id: Option<Uuid>,
    
    pub symbol: String,
    pub base_asset: String,
    pub quote_asset: String,
    pub asset_class: AssetClass,
    
    pub side: OrderSide,
    pub order_type: OrderType,
    pub status: OrderStatus,
    pub time_in_force: TimeInForce,
    
    pub quantity: Decimal,
    pub filled_quantity: Decimal,
    pub remaining_quantity: Decimal,
    pub fill_percentage: Decimal,
    
    pub price: Option<Decimal>,
    pub stop_price: Option<Decimal>,
    pub avg_fill_price: Option<Decimal>,
    
    pub venue_id: Option<String>,
    pub venue_order_id: Option<String>,
    
    pub total_cost: Decimal,
    pub total_fees: Decimal,
    
    pub max_slippage_bps: Option<i32>,
    pub actual_slippage_bps: Option<Decimal>,
    
    pub strategy_id: Option<Uuid>,
    pub agent_id: Option<Uuid>,
    
    pub error_message: Option<String>,
    pub error_code: Option<String>,
    
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
    pub submitted_at: Option<DateTime<Utc>>,
    pub filled_at: Option<DateTime<Utc>>,
    pub cancelled_at: Option<DateTime<Utc>>,
    pub expires_at: Option<DateTime<Utc>>,
}

/// List of orders response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OrderListResponse {
    pub orders: Vec<OrderResponse>,
    pub total: i64,
    pub page: i32,
    pub page_size: i32,
    pub total_pages: i32,
}

/// Bulk order response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BulkOrderResponse {
    pub created: Vec<OrderResponse>,
    pub failed: Vec<BulkOrderFailure>,
    pub total_created: i32,
    pub total_failed: i32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BulkOrderFailure {
    pub client_order_id: Option<String>,
    pub index: usize,
    pub error: String,
    pub error_code: String,
}

/// Smart route response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SmartRouteResponse {
    pub routes: Vec<RouteOption>,
    pub recommended_route: usize,
    pub total_quantity: Decimal,
    pub estimated_total_cost: Decimal,
    pub estimated_fees: Decimal,
    pub estimated_slippage_bps: Decimal,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RouteOption {
    pub venue_id: String,
    pub venue_name: String,
    pub quantity: Decimal,
    pub estimated_price: Decimal,
    pub estimated_fees: Decimal,
    pub estimated_slippage_bps: Decimal,
    pub available_liquidity: Decimal,
    pub confidence: f64,
}

// ============================================================================
// Fill Responses
// ============================================================================

/// Fill response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FillResponse {
    pub id: Uuid,
    pub order_id: Uuid,
    
    pub symbol: String,
    pub side: OrderSide,
    
    pub quantity: Decimal,
    pub price: Decimal,
    pub total_value: Decimal,
    
    pub fee_amount: Decimal,
    pub fee_currency: String,
    pub fee_rate_bps: Decimal,
    
    pub venue_id: String,
    pub venue_type: VenueType,
    pub venue_fill_id: String,
    
    pub liquidity_type: String,
    pub slippage_bps: Option<Decimal>,
    
    pub executed_at: DateTime<Utc>,
    pub created_at: DateTime<Utc>,
}

/// List of fills response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FillListResponse {
    pub fills: Vec<FillResponse>,
    pub total: i64,
    pub page: i32,
    pub page_size: i32,
    pub total_pages: i32,
    pub total_value: Decimal,
    pub total_fees: Decimal,
}

// ============================================================================
// Position Requests & Responses
// ============================================================================

/// Close position request
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ClosePositionRequest {
    pub quantity: Option<Decimal>,  // None = close entire position
    pub order_type: Option<OrderType>,
    pub price: Option<Decimal>,  // For limit orders
    pub use_smart_routing: Option<bool>,
}

/// Position response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PositionResponse {
    pub id: Uuid,
    pub symbol: String,
    pub base_asset: String,
    pub quote_asset: String,
    pub asset_class: AssetClass,
    
    pub side: PositionSide,
    pub quantity: Decimal,
    pub market_value: Decimal,
    
    pub avg_entry_price: Decimal,
    pub current_price: Decimal,
    pub price_change_pct: Decimal,
    
    pub cost_basis: Decimal,
    pub realized_pnl: Decimal,
    pub unrealized_pnl: Decimal,
    pub total_pnl: Decimal,
    pub total_pnl_pct: Decimal,
    pub total_fees_paid: Decimal,
    
    pub stop_loss_price: Option<Decimal>,
    pub take_profit_price: Option<Decimal>,
    pub liquidation_price: Option<Decimal>,
    pub leverage: Option<Decimal>,
    
    pub strategy_id: Option<Uuid>,
    pub agent_id: Option<Uuid>,
    
    pub opened_at: DateTime<Utc>,
    pub last_updated_at: DateTime<Utc>,
    pub closed_at: Option<DateTime<Utc>>,
}

/// Position list response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PositionListResponse {
    pub positions: Vec<PositionResponse>,
    pub total: i64,
    pub summary: PositionSummary,
}

/// Position summary
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PositionSummary {
    pub total_positions: i64,
    pub long_positions: i64,
    pub short_positions: i64,
    pub total_market_value: Decimal,
    pub total_cost_basis: Decimal,
    pub total_unrealized_pnl: Decimal,
    pub total_realized_pnl: Decimal,
    pub total_pnl: Decimal,
    pub total_pnl_pct: Decimal,
    pub top_gainers: Vec<PositionBrief>,
    pub top_losers: Vec<PositionBrief>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PositionBrief {
    pub symbol: String,
    pub side: PositionSide,
    pub pnl: Decimal,
    pub pnl_pct: Decimal,
}

// ============================================================================
// Session Requests & Responses
// ============================================================================

/// Create session request
#[derive(Debug, Clone, Serialize, Deserialize, Validate)]
pub struct CreateSessionRequest {
    #[validate(length(min = 1, max = 100))]
    pub name: String,
    
    pub description: Option<String>,
    
    pub allowed_symbols: Option<Vec<String>>,
    pub allowed_venues: Option<Vec<String>>,
    
    #[validate(range(min = 1, max = 1000))]
    pub max_orders_per_minute: Option<i32>,
    
    pub max_position_value_usd: Option<Decimal>,
    pub max_daily_loss_usd: Option<Decimal>,
}

/// Session response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SessionResponse {
    pub id: Uuid,
    pub name: String,
    pub description: Option<String>,
    pub status: SessionStatus,
    
    pub allowed_symbols: Vec<String>,
    pub allowed_venues: Vec<String>,
    pub max_orders_per_minute: i32,
    pub max_position_value_usd: Decimal,
    pub max_daily_loss_usd: Decimal,
    
    pub orders_executed: i32,
    pub total_volume_usd: Decimal,
    pub realized_pnl: Decimal,
    
    pub started_at: Option<DateTime<Utc>>,
    pub stopped_at: Option<DateTime<Utc>>,
    pub created_at: DateTime<Utc>,
}

/// Session list response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SessionListResponse {
    pub sessions: Vec<SessionResponse>,
    pub total: i64,
}

// ============================================================================
// Execution & Venue Responses
// ============================================================================

/// Execution status response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ExecutionStatusResponse {
    pub status: String,
    pub active_orders: i64,
    pub pending_orders: i64,
    pub orders_today: i64,
    pub fills_today: i64,
    pub volume_today_usd: Decimal,
    pub connected_venues: i32,
    pub total_venues: i32,
    pub smart_routing_enabled: bool,
    pub last_heartbeat: DateTime<Utc>,
}

/// Venue response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VenueResponse {
    pub id: String,
    pub name: String,
    pub venue_type: VenueType,
    pub is_enabled: bool,
    pub connection_status: ConnectionStatus,
    
    pub supported_assets: Vec<String>,
    pub supported_order_types: Vec<String>,
    
    pub maker_fee_bps: Decimal,
    pub taker_fee_bps: Decimal,
    
    pub min_order_size_usd: Decimal,
    pub max_order_size_usd: Decimal,
    
    pub rate_limit_per_second: i32,
    pub rate_limit_per_minute: i32,
    
    pub last_heartbeat: Option<DateTime<Utc>>,
    pub error_count: i32,
}

/// Venue list response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VenueListResponse {
    pub venues: Vec<VenueResponse>,
    pub total: i32,
    pub connected: i32,
    pub disconnected: i32,
}

// ============================================================================
// Analytics Responses
// ============================================================================

/// P&L response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PnlResponse {
    pub period: String,
    pub realized_pnl: Decimal,
    pub unrealized_pnl: Decimal,
    pub total_pnl: Decimal,
    pub total_pnl_pct: Decimal,
    pub fees_paid: Decimal,
    pub net_pnl: Decimal,
    pub daily_breakdown: Vec<DailyPnl>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DailyPnl {
    pub date: String,
    pub realized_pnl: Decimal,
    pub unrealized_pnl: Decimal,
    pub total_pnl: Decimal,
    pub cumulative_pnl: Decimal,
}

/// Performance response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PerformanceResponse {
    pub period: String,
    pub total_return_pct: Decimal,
    pub annualized_return_pct: Decimal,
    pub sharpe_ratio: Decimal,
    pub sortino_ratio: Decimal,
    pub max_drawdown_pct: Decimal,
    pub win_rate: Decimal,
    pub profit_factor: Decimal,
    pub avg_win: Decimal,
    pub avg_loss: Decimal,
    pub total_trades: i64,
    pub winning_trades: i64,
    pub losing_trades: i64,
}

/// Trade analytics response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TradeAnalyticsResponse {
    pub period: String,
    pub total_orders: i64,
    pub total_fills: i64,
    pub total_volume_usd: Decimal,
    pub avg_order_size_usd: Decimal,
    pub avg_fill_time_ms: f64,
    pub fill_rate: Decimal,
    pub avg_slippage_bps: Decimal,
    pub by_venue: Vec<VenueAnalytics>,
    pub by_symbol: Vec<SymbolAnalytics>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VenueAnalytics {
    pub venue_id: String,
    pub orders: i64,
    pub fills: i64,
    pub volume_usd: Decimal,
    pub avg_slippage_bps: Decimal,
    pub fill_rate: Decimal,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SymbolAnalytics {
    pub symbol: String,
    pub orders: i64,
    pub fills: i64,
    pub volume_usd: Decimal,
    pub realized_pnl: Decimal,
}

// ============================================================================
// Query Parameters
// ============================================================================

/// Order query parameters
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OrderQuery {
    pub symbol: Option<String>,
    pub side: Option<OrderSide>,
    pub order_type: Option<OrderType>,
    pub status: Option<OrderStatus>,
    pub venue_id: Option<String>,
    pub strategy_id: Option<Uuid>,
    pub agent_id: Option<Uuid>,
    pub from_date: Option<DateTime<Utc>>,
    pub to_date: Option<DateTime<Utc>>,
    pub page: Option<i32>,
    pub page_size: Option<i32>,
    pub sort_by: Option<String>,
    pub sort_order: Option<String>,
}

/// Fill query parameters
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FillQuery {
    pub order_id: Option<Uuid>,
    pub symbol: Option<String>,
    pub side: Option<OrderSide>,
    pub venue_id: Option<String>,
    pub from_date: Option<DateTime<Utc>>,
    pub to_date: Option<DateTime<Utc>>,
    pub page: Option<i32>,
    pub page_size: Option<i32>,
}

/// Position query parameters
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PositionQuery {
    pub symbol: Option<String>,
    pub side: Option<PositionSide>,
    pub asset_class: Option<AssetClass>,
    pub include_closed: Option<bool>,
}

/// Analytics query parameters
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AnalyticsQuery {
    pub period: Option<String>,  // 1d, 7d, 30d, 90d, 1y, all
    pub from_date: Option<DateTime<Utc>>,
    pub to_date: Option<DateTime<Utc>>,
    pub symbol: Option<String>,
    pub strategy_id: Option<Uuid>,
}

// ============================================================================
// Health & Status
// ============================================================================

/// Health check response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HealthResponse {
    pub status: String,
    pub service: String,
    pub version: String,
    pub timestamp: DateTime<Utc>,
}

/// Readiness check response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ReadyResponse {
    pub status: String,
    pub checks: std::collections::HashMap<String, CheckResult>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CheckResult {
    pub status: String,
    pub latency_ms: Option<f64>,
    pub error: Option<String>,
}

/// System status response (admin)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SystemStatusResponse {
    pub status: String,
    pub uptime_secs: u64,
    pub memory_used_mb: u64,
    pub cpu_usage_pct: f64,
    
    pub database: ComponentStatus,
    pub redis: ComponentStatus,
    pub kafka: ComponentStatus,
    pub venues: ComponentStatus,
    
    pub active_orders: i64,
    pub active_positions: i64,
    pub active_sessions: i64,
    
    pub orders_24h: i64,
    pub fills_24h: i64,
    pub volume_24h_usd: Decimal,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ComponentStatus {
    pub status: String,
    pub connected: bool,
    pub latency_ms: Option<f64>,
    pub error: Option<String>,
}

// ============================================================================
// Error Response
// ============================================================================

/// Standard error response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ErrorResponse {
    pub error: String,
    pub code: String,
    pub details: Option<serde_json::Value>,
    pub request_id: Option<String>,
    pub timestamp: DateTime<Utc>,
}

/// Validation error response
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ValidationErrorResponse {
    pub error: String,
    pub code: String,
    pub errors: Vec<FieldError>,
    pub request_id: Option<String>,
    pub timestamp: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FieldError {
    pub field: String,
    pub code: String,
    pub message: String,
}
