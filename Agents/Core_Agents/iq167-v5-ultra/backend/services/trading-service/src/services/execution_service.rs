//! Execution Service - Order routing and fill processing
//!
//! Handles order submission to venues, fill processing, and position updates.

use anyhow::{Result, bail, anyhow};
use chrono::Utc;
use rust_decimal::Decimal;
use rust_decimal_macros::dec;
use std::sync::Arc;
use tokio::sync::RwLock;
use tracing::{info, warn, error, instrument};
use uuid::Uuid;

use crate::db::Database;
use crate::domain::*;
use crate::models::*;
use crate::services::{OrderService, PositionService};
use crate::venues::VenueManager;
use crate::websocket::WebSocketManager;

/// Execution statistics
#[derive(Debug, Default)]
pub struct ExecutionStats {
    pub orders_today: i64,
    pub fills_today: i64,
    pub volume_today_usd: Decimal,
    pub active_orders: i64,
    pub pending_orders: i64,
}

/// Execution Service handles order routing and fill processing
pub struct ExecutionService {
    db: Database,
    venue_manager: Arc<VenueManager>,
    order_service: Arc<OrderService>,
    position_service: Arc<PositionService>,
    ws_manager: Arc<WebSocketManager>,
    stats: RwLock<ExecutionStats>,
}

impl ExecutionService {
    pub fn new(
        db: Database,
        venue_manager: Arc<VenueManager>,
        order_service: Arc<OrderService>,
        position_service: Arc<PositionService>,
        ws_manager: Arc<WebSocketManager>,
    ) -> Self {
        Self {
            db,
            venue_manager,
            order_service,
            position_service,
            ws_manager,
            stats: RwLock::new(ExecutionStats::default()),
        }
    }
    
    /// Submit an order for execution
    #[instrument(skip(self), fields(order_id = %order_id))]
    pub async fn submit_order(&self, order_id: Uuid) -> Result<Order> {
        // Get the order
        let order = self.db.get_order(order_id).await?
            .ok_or_else(|| anyhow!("Order not found: {}", order_id))?;
        
        // Verify order is pending
        if order.status != OrderStatus::Pending {
            bail!("Order is not in pending status: {:?}", order.status);
        }
        
        // Determine venue for execution
        let venue_id = match &order.venue_id {
            Some(v) => v.clone(),
            None => self.smart_route(&order).await?,
        };
        
        info!(
            order_id = %order_id,
            venue_id = %venue_id,
            symbol = %order.symbol,
            "Submitting order to venue"
        );
        
        // Update order status to submitted
        let updated_order = self.order_service.update_status(
            order_id,
            OrderStatus::Submitted,
            None,
            None,
            None,
        ).await?;
        
        // Submit to venue
        match self.venue_manager.submit_order(&venue_id, &updated_order).await {
            Ok(venue_order_id) => {
                // Update with venue order ID and status
                let order = self.order_service.update_status(
                    order_id,
                    OrderStatus::Accepted,
                    Some(&venue_order_id),
                    None,
                    None,
                ).await?;
                
                info!(
                    order_id = %order_id,
                    venue_order_id = %venue_order_id,
                    "Order accepted by venue"
                );
                
                // Update stats
                {
                    let mut stats = self.stats.write().await;
                    stats.orders_today += 1;
                }
                
                Ok(order)
            }
            Err(e) => {
                error!(
                    order_id = %order_id,
                    venue_id = %venue_id,
                    error = %e,
                    "Order submission failed"
                );
                
                // Update order as failed
                let order = self.order_service.update_status(
                    order_id,
                    OrderStatus::Failed,
                    None,
                    Some(&e.to_string()),
                    Some("venue_submission_failed"),
                ).await?;
                
                Ok(order)
            }
        }
    }
    
    /// Process a fill from a venue
    #[instrument(skip(self, fill_data), fields(order_id = %fill_data.order_id))]
    pub async fn process_fill(&self, fill_data: VenueFillData) -> Result<Fill> {
        // Get the order
        let order = self.db.get_order(fill_data.order_id).await?
            .ok_or_else(|| anyhow!("Order not found: {}", fill_data.order_id))?;
        
        // Calculate slippage if we have expected price
        let slippage_bps = if let Some(expected) = order.price {
            if expected > dec!(0) {
                Some(((fill_data.price - expected).abs() / expected * dec!(10000)).round_dp(2))
            } else {
                None
            }
        } else {
            None
        };
        
        // Create fill record
        let fill = Fill {
            id: Uuid::new_v4(),
            order_id: order.id,
            fund_id: order.fund_id,
            
            symbol: order.symbol.clone(),
            base_asset: order.base_asset.clone(),
            quote_asset: order.quote_asset.clone(),
            
            side: order.side,
            quantity: fill_data.quantity,
            price: fill_data.price,
            total_value: fill_data.quantity * fill_data.price,
            
            fee_amount: fill_data.fee_amount,
            fee_currency: fill_data.fee_currency.clone(),
            fee_rate_bps: if fill_data.quantity * fill_data.price > dec!(0) {
                (fill_data.fee_amount / (fill_data.quantity * fill_data.price) * dec!(10000)).round_dp(2)
            } else {
                dec!(0)
            },
            
            venue_id: fill_data.venue_id.clone(),
            venue_type: fill_data.venue_type,
            venue_fill_id: fill_data.venue_fill_id.clone(),
            venue_trade_id: fill_data.venue_trade_id.clone(),
            
            liquidity_type: fill_data.liquidity_type,
            expected_price: order.price,
            slippage_bps,
            
            executed_at: fill_data.executed_at,
            settled_at: None,
            created_at: Utc::now(),
            
            metadata: None,
        };
        
        // Save fill to database
        let saved_fill = self.db.create_fill(&fill).await?;
        
        info!(
            fill_id = %saved_fill.id,
            order_id = %order.id,
            quantity = %fill_data.quantity,
            price = %fill_data.price,
            "Fill processed"
        );
        
        // Calculate new totals for order
        let new_filled_qty = order.filled_quantity + fill_data.quantity;
        let total_value = order.total_cost + saved_fill.total_value;
        let avg_price = if new_filled_qty > dec!(0) {
            total_value / new_filled_qty
        } else {
            fill_data.price
        };
        let total_fees = order.total_fees + fill_data.fee_amount;
        
        // Update order with fill
        self.order_service.update_fill(
            order.id,
            fill_data.quantity,
            avg_price,
            total_value,
            total_fees,
        ).await?;
        
        // Update position
        self.position_service.process_fill(&saved_fill).await?;
        
        // Update stats
        {
            let mut stats = self.stats.write().await;
            stats.fills_today += 1;
            stats.volume_today_usd += saved_fill.total_value;
        }
        
        // Publish fill event
        self.publish_fill_event(&saved_fill).await;
        
        Ok(saved_fill)
    }
    
    /// Smart route an order to the best venue
    #[instrument(skip(self, order), fields(symbol = %order.symbol))]
    async fn smart_route(&self, order: &Order) -> Result<String> {
        // Get available venues for this asset
        let venues = self.venue_manager.get_venues_for_asset(&order.symbol).await;
        
        if venues.is_empty() {
            bail!("No venues available for {}", order.symbol);
        }
        
        // For now, use simple venue selection based on asset class
        // In production, this would analyze liquidity, fees, latency, etc.
        let venue_id = match order.asset_class {
            AssetClass::Crypto => {
                // Prefer Jupiter for Solana tokens
                if venues.contains(&"jupiter".to_string()) {
                    "jupiter".to_string()
                } else if venues.contains(&"raydium".to_string()) {
                    "raydium".to_string()
                } else if venues.contains(&"binance".to_string()) {
                    "binance".to_string()
                } else {
                    venues.first().cloned().unwrap_or_default()
                }
            }
            _ => venues.first().cloned().unwrap_or_default(),
        };
        
        info!(
            symbol = %order.symbol,
            venue_id = %venue_id,
            "Smart routed order"
        );
        
        Ok(venue_id)
    }
    
    /// Get smart routing recommendation
    pub async fn get_smart_route(
        &self,
        req: SmartRouteRequest,
    ) -> Result<SmartRouteResponse> {
        // Get available venues
        let venues = self.venue_manager.get_venues_for_asset(&req.symbol).await;
        
        if venues.is_empty() {
            bail!("No venues available for {}", req.symbol);
        }
        
        // Get quotes from each venue
        let mut routes = Vec::new();
        for venue_id in &venues {
            if let Ok(quote) = self.venue_manager.get_quote(venue_id, &req.symbol, req.side, req.quantity).await {
                routes.push(RouteOption {
                    venue_id: venue_id.clone(),
                    venue_name: venue_id.clone(),  // Would lookup actual name
                    quantity: req.quantity,
                    estimated_price: quote.price,
                    estimated_fees: quote.estimated_fee,
                    estimated_slippage_bps: quote.estimated_slippage_bps,
                    available_liquidity: quote.available_liquidity,
                    confidence: quote.confidence,
                });
            }
        }
        
        if routes.is_empty() {
            bail!("Could not get quotes from any venue");
        }
        
        // Sort by total cost (price + fees + slippage impact)
        routes.sort_by(|a, b| {
            let cost_a = a.estimated_price + a.estimated_fees;
            let cost_b = b.estimated_price + b.estimated_fees;
            cost_a.partial_cmp(&cost_b).unwrap_or(std::cmp::Ordering::Equal)
        });
        
        let total_cost: Decimal = routes.iter()
            .map(|r| r.estimated_price * r.quantity)
            .sum();
        let total_fees: Decimal = routes.iter()
            .map(|r| r.estimated_fees)
            .sum();
        
        // Take best route
        let best_route_slippage = routes.first()
            .map(|r| r.estimated_slippage_bps)
            .unwrap_or(dec!(0));
        
        Ok(SmartRouteResponse {
            routes,
            recommended_route: 0,
            total_quantity: req.quantity,
            estimated_total_cost: total_cost,
            estimated_fees: total_fees,
            estimated_slippage_bps: best_route_slippage,
        })
    }
    
    /// Get execution status
    pub async fn get_status(&self, fund_id: Uuid) -> Result<ExecutionStatusResponse> {
        let stats = self.stats.read().await;
        let active_orders = self.db.get_active_orders_count(fund_id).await?;
        let (connected, total) = self.venue_manager.get_connection_status().await;
        
        Ok(ExecutionStatusResponse {
            status: "operational".to_string(),
            active_orders,
            pending_orders: 0,  // Would need to track separately
            orders_today: stats.orders_today,
            fills_today: stats.fills_today,
            volume_today_usd: stats.volume_today_usd,
            connected_venues: connected,
            total_venues: total,
            smart_routing_enabled: true,
            last_heartbeat: Utc::now(),
        })
    }
    
    /// Get venue status
    pub async fn get_venue_status(&self, venue_id: &str) -> Result<VenueResponse> {
        let venue = self.db.get_venue(venue_id).await?
            .ok_or_else(|| anyhow!("Venue not found: {}", venue_id))?;
        
        Ok(VenueResponse {
            id: venue.id,
            name: venue.name,
            venue_type: venue.venue_type,
            is_enabled: venue.is_enabled,
            connection_status: venue.connection_status,
            supported_assets: venue.supported_assets,
            supported_order_types: venue.supported_order_types.iter().map(|t| format!("{:?}", t).to_lowercase()).collect(),
            maker_fee_bps: venue.maker_fee_bps,
            taker_fee_bps: venue.taker_fee_bps,
            min_order_size_usd: venue.min_order_size_usd,
            max_order_size_usd: venue.max_order_size_usd,
            rate_limit_per_second: venue.rate_limit_per_second,
            rate_limit_per_minute: venue.rate_limit_per_minute,
            last_heartbeat: venue.last_heartbeat,
            error_count: venue.error_count,
        })
    }
    
    /// List all venues
    pub async fn list_venues(&self) -> Result<VenueListResponse> {
        let venues = self.db.list_venues().await?;
        
        let mut connected = 0;
        let mut disconnected = 0;
        
        let venue_responses: Vec<VenueResponse> = venues.into_iter().map(|v| {
            if v.connection_status == ConnectionStatus::Connected {
                connected += 1;
            } else {
                disconnected += 1;
            }
            
            VenueResponse {
                id: v.id,
                name: v.name,
                venue_type: v.venue_type,
                is_enabled: v.is_enabled,
                connection_status: v.connection_status,
                supported_assets: v.supported_assets,
                supported_order_types: v.supported_order_types.iter().map(|t| format!("{:?}", t).to_lowercase()).collect(),
                maker_fee_bps: v.maker_fee_bps,
                taker_fee_bps: v.taker_fee_bps,
                min_order_size_usd: v.min_order_size_usd,
                max_order_size_usd: v.max_order_size_usd,
                rate_limit_per_second: v.rate_limit_per_second,
                rate_limit_per_minute: v.rate_limit_per_minute,
                last_heartbeat: v.last_heartbeat,
                error_count: v.error_count,
            }
        }).collect();
        
        Ok(VenueListResponse {
            venues: venue_responses,
            total: connected + disconnected,
            connected,
            disconnected,
        })
    }
    
    /// Publish fill event
    async fn publish_fill_event(&self, fill: &Fill) {
        let event = FillEvent {
            fill_id: fill.id,
            order_id: fill.order_id,
            fund_id: fill.fund_id,
            symbol: fill.symbol.clone(),
            side: fill.side,
            quantity: fill.quantity,
            price: fill.price,
            fee: fill.fee_amount,
            venue_id: fill.venue_id.clone(),
            timestamp: fill.executed_at,
        };
        
        self.ws_manager.broadcast_fill_event(&event).await;
    }
}

/// Fill data received from venue
#[derive(Debug, Clone)]
pub struct VenueFillData {
    pub order_id: Uuid,
    pub venue_id: String,
    pub venue_type: VenueType,
    pub venue_fill_id: String,
    pub venue_trade_id: Option<String>,
    pub quantity: Decimal,
    pub price: Decimal,
    pub fee_amount: Decimal,
    pub fee_currency: String,
    pub liquidity_type: LiquidityType,
    pub executed_at: chrono::DateTime<Utc>,
}

/// Quote from venue
#[derive(Debug, Clone)]
pub struct VenueQuote {
    pub venue_id: String,
    pub symbol: String,
    pub side: OrderSide,
    pub quantity: Decimal,
    pub price: Decimal,
    pub estimated_fee: Decimal,
    pub estimated_slippage_bps: Decimal,
    pub available_liquidity: Decimal,
    pub confidence: f64,
    pub valid_until: chrono::DateTime<Utc>,
}
