//! Order Service - Core order management logic
//!
//! Handles order creation, validation, lifecycle management, and routing.

use anyhow::{Result, bail, anyhow};
use chrono::Utc;
use rust_decimal::Decimal;
use rust_decimal_macros::dec;
use std::sync::Arc;
use tracing::{info, warn, error, instrument};
use uuid::Uuid;

use crate::db::Database;
use crate::domain::*;
use crate::models::*;
use crate::venues::VenueManager;
use crate::websocket::WebSocketManager;

/// Order Service handles all order-related business logic
pub struct OrderService {
    db: Database,
    venue_manager: Arc<VenueManager>,
    ws_manager: Arc<WebSocketManager>,
}

impl OrderService {
    pub fn new(
        db: Database,
        venue_manager: Arc<VenueManager>,
        ws_manager: Arc<WebSocketManager>,
    ) -> Self {
        Self {
            db,
            venue_manager,
            ws_manager,
        }
    }
    
    /// Create a new order
    #[instrument(skip(self, req), fields(symbol = %req.symbol, side = ?req.side))]
    pub async fn create_order(
        &self,
        fund_id: Uuid,
        user_id: Uuid,
        req: CreateOrderRequest,
    ) -> Result<Order> {
        // Validate the request
        self.validate_order_request(&req).await?;
        
        // Parse symbol into base/quote assets
        let (base_asset, quote_asset) = self.parse_symbol(&req.symbol)?;
        
        // Determine asset class
        let asset_class = self.determine_asset_class(&req.symbol)?;
        
        // Generate client order ID if not provided
        let client_order_id = req.client_order_id
            .unwrap_or_else(|| format!("ord_{}", Uuid::new_v4().to_string().replace("-", "")));
        
        // Check for duplicate client order ID
        if let Some(_) = self.db.get_order_by_client_id(fund_id, &client_order_id).await? {
            bail!("Duplicate client_order_id: {}", client_order_id);
        }
        
        // Determine venue
        let venue_id = match &req.venue_id {
            Some(v) => Some(v.clone()),
            None if req.use_smart_routing.unwrap_or(true) => {
                // Will be determined by smart routing during execution
                None
            }
            None => {
                // Use default venue for asset class
                Some(self.get_default_venue(&asset_class)?)
            }
        };
        
        // Create order entity
        let now = Utc::now();
        let order = Order {
            id: Uuid::new_v4(),
            fund_id,
            user_id,
            client_order_id,
            parent_order_id: None,
            
            symbol: req.symbol.clone(),
            base_asset,
            quote_asset,
            asset_class,
            
            side: req.side,
            order_type: req.order_type,
            status: OrderStatus::Pending,
            time_in_force: req.time_in_force,
            
            quantity: req.quantity,
            filled_quantity: dec!(0),
            remaining_quantity: req.quantity,
            
            price: req.price,
            stop_price: req.stop_price,
            avg_fill_price: None,
            trailing_offset: None,
            
            venue_id,
            venue_order_id: None,
            venue_type: None,
            
            total_cost: dec!(0),
            total_fees: dec!(0),
            fee_currency: None,
            
            algo_params: req.algo_params,
            max_slippage_bps: req.max_slippage_bps,
            source: OrderSource::Api,
            strategy_id: req.strategy_id,
            agent_id: req.agent_id,
            
            metadata: req.metadata,
            error_message: None,
            error_code: None,
            
            created_at: now,
            updated_at: now,
            submitted_at: None,
            filled_at: None,
            cancelled_at: None,
            expires_at: req.expires_at,
        };
        
        // Save to database
        let saved_order = self.db.create_order(&order).await?;
        
        info!(
            order_id = %saved_order.id,
            symbol = %saved_order.symbol,
            side = ?saved_order.side,
            quantity = %saved_order.quantity,
            "Order created"
        );
        
        // Publish order created event
        self.publish_order_event(&saved_order, "created").await;
        
        Ok(saved_order)
    }
    
    /// Get order by ID
    pub async fn get_order(&self, id: Uuid) -> Result<Option<Order>> {
        self.db.get_order(id).await
    }
    
    /// Get order by client order ID
    pub async fn get_order_by_client_id(&self, fund_id: Uuid, client_order_id: &str) -> Result<Option<Order>> {
        self.db.get_order_by_client_id(fund_id, client_order_id).await
    }
    
    /// List orders with filters
    pub async fn list_orders(
        &self,
        fund_id: Uuid,
        query: &OrderQuery,
    ) -> Result<OrderListResponse> {
        let page = query.page.unwrap_or(1).max(1);
        let page_size = query.page_size.unwrap_or(50).min(100).max(1);
        
        let (orders, total) = self.db.list_orders(
            fund_id,
            query.symbol.as_deref(),
            query.side,
            query.status,
            query.from_date,
            query.to_date,
            page,
            page_size,
        ).await?;
        
        let total_pages = ((total as f64) / (page_size as f64)).ceil() as i32;
        
        let order_responses: Vec<OrderResponse> = orders
            .into_iter()
            .map(|o| self.order_to_response(o))
            .collect();
        
        Ok(OrderListResponse {
            orders: order_responses,
            total,
            page,
            page_size,
            total_pages,
        })
    }
    
    /// Update an order (limited fields)
    #[instrument(skip(self, req), fields(order_id = %id))]
    pub async fn update_order(
        &self,
        id: Uuid,
        fund_id: Uuid,
        req: UpdateOrderRequest,
    ) -> Result<Order> {
        // Get existing order
        let order = self.db.get_order(id).await?
            .ok_or_else(|| anyhow!("Order not found: {}", id))?;
        
        // Verify ownership
        if order.fund_id != fund_id {
            bail!("Order does not belong to this fund");
        }
        
        // Check if order can be modified
        if !order.status.is_active() {
            bail!("Cannot modify order in status: {:?}", order.status);
        }
        
        // For now, order modifications are handled by cancel and recreate
        // Full amendment support requires venue-specific logic
        warn!(order_id = %id, "Order modification not yet implemented, use cancel and recreate");
        bail!("Order modification not supported, please cancel and create a new order");
    }
    
    /// Cancel an order
    #[instrument(skip(self), fields(order_id = %id))]
    pub async fn cancel_order(
        &self,
        id: Uuid,
        fund_id: Uuid,
        reason: Option<String>,
    ) -> Result<Order> {
        // Get existing order
        let order = self.db.get_order(id).await?
            .ok_or_else(|| anyhow!("Order not found: {}", id))?;
        
        // Verify ownership
        if order.fund_id != fund_id {
            bail!("Order does not belong to this fund");
        }
        
        // Check if order can be cancelled
        if !order.status.is_active() {
            bail!("Cannot cancel order in status: {:?}", order.status);
        }
        
        // If order was submitted to venue, send cancel request
        if let Some(venue_id) = &order.venue_id {
            if order.status != OrderStatus::Pending {
                // Send cancel to venue
                if let Err(e) = self.venue_manager
                    .cancel_order(venue_id, &order)
                    .await
                {
                    error!(
                        order_id = %id,
                        venue_id = %venue_id,
                        error = %e,
                        "Failed to cancel order at venue"
                    );
                    // Continue with local cancellation anyway
                }
            }
        }
        
        // Update order status
        let cancelled_order = self.db.update_order_status(
            id,
            OrderStatus::Cancelled,
            None,
            reason.as_deref(),
            Some("user_cancelled"),
        ).await?;
        
        info!(
            order_id = %id,
            "Order cancelled"
        );
        
        // Publish order cancelled event
        self.publish_order_event(&cancelled_order, "cancelled").await;
        
        Ok(cancelled_order)
    }
    
    /// Cancel bulk orders
    pub async fn cancel_bulk_orders(
        &self,
        fund_id: Uuid,
        req: BulkCancelRequest,
    ) -> Result<i64> {
        if req.cancel_all.unwrap_or(false) {
            // Cancel all active orders
            let count = self.db.cancel_all_orders(fund_id, req.symbol.as_deref()).await?;
            info!(fund_id = %fund_id, count = count, "Bulk cancelled orders");
            return Ok(count);
        }
        
        // Cancel specific orders
        let mut cancelled = 0;
        if let Some(order_ids) = req.order_ids {
            for order_id in order_ids {
                match self.cancel_order(order_id, fund_id, Some("bulk_cancel".to_string())).await {
                    Ok(_) => cancelled += 1,
                    Err(e) => warn!(order_id = %order_id, error = %e, "Failed to cancel order"),
                }
            }
        }
        
        Ok(cancelled)
    }
    
    /// Get fills for an order
    pub async fn get_order_fills(&self, order_id: Uuid) -> Result<Vec<Fill>> {
        self.db.get_fills_for_order(order_id).await
    }
    
    /// Update order status (internal use)
    pub async fn update_status(
        &self,
        id: Uuid,
        status: OrderStatus,
        venue_order_id: Option<&str>,
        error_message: Option<&str>,
        error_code: Option<&str>,
    ) -> Result<Order> {
        let order = self.db.update_order_status(id, status, venue_order_id, error_message, error_code).await?;
        self.publish_order_event(&order, &format!("{:?}", status).to_lowercase()).await;
        Ok(order)
    }
    
    /// Update order with fill
    pub async fn update_fill(
        &self,
        id: Uuid,
        filled_qty: Decimal,
        avg_price: Decimal,
        total_cost: Decimal,
        total_fees: Decimal,
    ) -> Result<Order> {
        let order = self.db.update_order_fill(id, filled_qty, avg_price, total_cost, total_fees).await?;
        
        let event_type = if order.status == OrderStatus::Filled {
            "filled"
        } else {
            "partially_filled"
        };
        self.publish_order_event(&order, event_type).await;
        
        Ok(order)
    }
    
    // ========================================================================
    // Private Methods
    // ========================================================================
    
    /// Validate order request
    async fn validate_order_request(&self, req: &CreateOrderRequest) -> Result<()> {
        // Validate quantity
        if req.quantity <= dec!(0) {
            bail!("Quantity must be positive");
        }
        
        // Validate price for limit orders
        match req.order_type {
            OrderType::Limit | OrderType::StopLimit => {
                if req.price.is_none() || req.price.unwrap() <= dec!(0) {
                    bail!("Price is required for limit orders and must be positive");
                }
            }
            OrderType::StopLoss | OrderType::StopLimit | OrderType::TakeProfit => {
                if req.stop_price.is_none() || req.stop_price.unwrap() <= dec!(0) {
                    bail!("Stop price is required for stop orders and must be positive");
                }
            }
            _ => {}
        }
        
        // Validate symbol format
        if req.symbol.is_empty() || req.symbol.len() > 20 {
            bail!("Invalid symbol format");
        }
        
        Ok(())
    }
    
    /// Parse symbol into base and quote assets
    fn parse_symbol(&self, symbol: &str) -> Result<(String, String)> {
        // Handle common formats: BTC/USD, BTC-USD, BTCUSD, BTC_USD
        let symbol = symbol.to_uppercase();
        
        // Try splitting by common separators
        for sep in &['/', '-', '_'] {
            if symbol.contains(*sep) {
                let parts: Vec<&str> = symbol.split(*sep).collect();
                if parts.len() == 2 {
                    return Ok((parts[0].to_string(), parts[1].to_string()));
                }
            }
        }
        
        // Try common quote currencies
        for quote in &["USDT", "USDC", "USD", "BTC", "ETH", "SOL"] {
            if symbol.ends_with(quote) && symbol.len() > quote.len() {
                let base = &symbol[..symbol.len() - quote.len()];
                return Ok((base.to_string(), quote.to_string()));
            }
        }
        
        bail!("Unable to parse symbol: {}", symbol);
    }
    
    /// Determine asset class from symbol
    fn determine_asset_class(&self, symbol: &str) -> Result<AssetClass> {
        let symbol = symbol.to_uppercase();
        
        // Crypto assets
        let crypto_bases = ["BTC", "ETH", "SOL", "XRP", "ADA", "BNB", "AVAX", "DOT", "MATIC"];
        for base in crypto_bases {
            if symbol.starts_with(base) || symbol.contains(&format!("/{}", base)) {
                return Ok(AssetClass::Crypto);
            }
        }
        
        // Check for stablecoin quotes (indicates crypto)
        if symbol.contains("USDT") || symbol.contains("USDC") {
            return Ok(AssetClass::Crypto);
        }
        
        // Default to crypto for now
        Ok(AssetClass::Crypto)
    }
    
    /// Get default venue for asset class
    fn get_default_venue(&self, asset_class: &AssetClass) -> Result<String> {
        match asset_class {
            AssetClass::Crypto => Ok("jupiter".to_string()),  // Default to Jupiter for Solana
            AssetClass::Equity => Ok("ibkr".to_string()),
            AssetClass::FixedIncome => Ok("ibkr".to_string()),
            AssetClass::Commodity => Ok("ibkr".to_string()),
            AssetClass::Forex => Ok("ibkr".to_string()),
            AssetClass::Derivative => Ok("deribit".to_string()),
            AssetClass::Reit => Ok("ibkr".to_string()),
        }
    }
    
    /// Convert order to response DTO
    pub fn order_to_response(&self, order: Order) -> OrderResponse {
        let fill_percentage = if order.quantity > dec!(0) {
            (order.filled_quantity / order.quantity * dec!(100)).round_dp(2)
        } else {
            dec!(0)
        };
        
        let actual_slippage_bps = if let (Some(expected), Some(actual)) = (order.price, order.avg_fill_price) {
            if expected > dec!(0) {
                Some(((actual - expected).abs() / expected * dec!(10000)).round_dp(2))
            } else {
                None
            }
        } else {
            None
        };
        
        OrderResponse {
            id: order.id,
            client_order_id: order.client_order_id,
            parent_order_id: order.parent_order_id,
            
            symbol: order.symbol,
            base_asset: order.base_asset,
            quote_asset: order.quote_asset,
            asset_class: order.asset_class,
            
            side: order.side,
            order_type: order.order_type,
            status: order.status,
            time_in_force: order.time_in_force,
            
            quantity: order.quantity,
            filled_quantity: order.filled_quantity,
            remaining_quantity: order.remaining_quantity,
            fill_percentage,
            
            price: order.price,
            stop_price: order.stop_price,
            avg_fill_price: order.avg_fill_price,
            
            venue_id: order.venue_id,
            venue_order_id: order.venue_order_id,
            
            total_cost: order.total_cost,
            total_fees: order.total_fees,
            
            max_slippage_bps: order.max_slippage_bps,
            actual_slippage_bps,
            
            strategy_id: order.strategy_id,
            agent_id: order.agent_id,
            
            error_message: order.error_message,
            error_code: order.error_code,
            
            created_at: order.created_at,
            updated_at: order.updated_at,
            submitted_at: order.submitted_at,
            filled_at: order.filled_at,
            cancelled_at: order.cancelled_at,
            expires_at: order.expires_at,
        }
    }
    
    /// Publish order event to WebSocket and Kafka
    async fn publish_order_event(&self, order: &Order, event_type: &str) {
        let event = OrderEvent {
            order_id: order.id,
            fund_id: order.fund_id,
            symbol: order.symbol.clone(),
            side: order.side,
            status: order.status,
            quantity: order.quantity,
            filled_quantity: order.filled_quantity,
            price: order.price,
            avg_fill_price: order.avg_fill_price,
            timestamp: Utc::now(),
        };
        
        // Publish to WebSocket subscribers
        self.ws_manager.broadcast_order_event(&event, event_type).await;
    }
}
