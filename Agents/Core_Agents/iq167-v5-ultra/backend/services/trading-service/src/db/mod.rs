//! Database module for Trading Service
//!
//! Handles PostgreSQL connections with pooling and Redis for caching.

use anyhow::Result;
use chrono::{DateTime, Utc};
use deadpool_redis::{Config as RedisConfig, Pool as RedisPool, Runtime};
use rust_decimal::Decimal;
use sqlx::{postgres::PgPoolOptions, PgPool, Row};
use std::time::Duration;
use tracing::{info, error, warn};
use uuid::Uuid;

use crate::config::Settings;
use crate::domain::*;

/// Database connection manager
#[derive(Clone)]
pub struct Database {
    pub pg_pool: PgPool,
    pub redis_pool: RedisPool,
}

impl Database {
    /// Create a new database instance with connection pools
    pub async fn new(settings: &Settings) -> Result<Self> {
        // PostgreSQL connection pool
        let pg_pool = PgPoolOptions::new()
            .max_connections(settings.database.max_connections)
            .min_connections(settings.database.min_connections)
            .acquire_timeout(settings.database.connect_timeout)
            .idle_timeout(Some(settings.database.idle_timeout))
            .max_lifetime(Some(settings.database.max_lifetime))
            .connect(&settings.database.url)
            .await?;
        
        info!("PostgreSQL connection pool created");
        
        // Run a test query
        sqlx::query("SELECT 1")
            .fetch_one(&pg_pool)
            .await?;
        info!("PostgreSQL connection verified");
        
        // Redis connection pool
        let redis_cfg = deadpool_redis::Config::from_url(&settings.redis.url);
        let redis_pool = redis_cfg
            .create_pool(Some(Runtime::Tokio1))
            .map_err(|e| anyhow::anyhow!("Failed to create Redis pool: {}", e))?;
        
        info!("Redis connection pool created");
        
        // Test Redis connection
        let mut conn = redis_pool.get().await
            .map_err(|e| anyhow::anyhow!("Failed to get Redis connection: {}", e))?;
        redis::cmd("PING")
            .query_async::<_, String>(&mut conn)
            .await
            .map_err(|e| anyhow::anyhow!("Redis PING failed: {}", e))?;
        info!("Redis connection verified");
        
        Ok(Self { pg_pool, redis_pool })
    }
    
    /// Check database health
    pub async fn health_check(&self) -> Result<(bool, Duration)> {
        let start = std::time::Instant::now();
        sqlx::query("SELECT 1")
            .fetch_one(&self.pg_pool)
            .await?;
        Ok((true, start.elapsed()))
    }
    
    /// Check Redis health
    pub async fn redis_health_check(&self) -> Result<(bool, Duration)> {
        let start = std::time::Instant::now();
        let mut conn = self.redis_pool.get().await
            .map_err(|e| anyhow::anyhow!("Failed to get Redis connection: {}", e))?;
        redis::cmd("PING")
            .query_async::<_, String>(&mut conn)
            .await?;
        Ok((true, start.elapsed()))
    }
}

// ============================================================================
// Order Repository
// ============================================================================

impl Database {
    /// Create a new order
    pub async fn create_order(&self, order: &Order) -> Result<Order> {
        let result = sqlx::query_as::<_, Order>(
            r#"
            INSERT INTO trading.orders (
                id, fund_id, user_id, client_order_id, parent_order_id,
                symbol, base_asset, quote_asset, asset_class,
                side, order_type, status, time_in_force,
                quantity, filled_quantity, remaining_quantity,
                price, stop_price, avg_fill_price, trailing_offset,
                venue_id, venue_order_id, venue_type,
                total_cost, total_fees, fee_currency,
                algo_params, max_slippage_bps, source,
                strategy_id, agent_id, metadata,
                created_at, updated_at, expires_at
            ) VALUES (
                $1, $2, $3, $4, $5, $6, $7, $8, $9, $10,
                $11, $12, $13, $14, $15, $16, $17, $18, $19, $20,
                $21, $22, $23, $24, $25, $26, $27, $28, $29, $30,
                $31, $32, $33, $34, $35
            )
            RETURNING *
            "#,
        )
        .bind(&order.id)
        .bind(&order.fund_id)
        .bind(&order.user_id)
        .bind(&order.client_order_id)
        .bind(&order.parent_order_id)
        .bind(&order.symbol)
        .bind(&order.base_asset)
        .bind(&order.quote_asset)
        .bind(&order.asset_class)
        .bind(&order.side)
        .bind(&order.order_type)
        .bind(&order.status)
        .bind(&order.time_in_force)
        .bind(&order.quantity)
        .bind(&order.filled_quantity)
        .bind(&order.remaining_quantity)
        .bind(&order.price)
        .bind(&order.stop_price)
        .bind(&order.avg_fill_price)
        .bind(&order.trailing_offset)
        .bind(&order.venue_id)
        .bind(&order.venue_order_id)
        .bind(&order.venue_type)
        .bind(&order.total_cost)
        .bind(&order.total_fees)
        .bind(&order.fee_currency)
        .bind(&order.algo_params.as_ref().map(|p| serde_json::to_value(p).ok()).flatten())
        .bind(&order.max_slippage_bps)
        .bind(&order.source)
        .bind(&order.strategy_id)
        .bind(&order.agent_id)
        .bind(&order.metadata)
        .bind(&order.created_at)
        .bind(&order.updated_at)
        .bind(&order.expires_at)
        .fetch_one(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
    
    /// Get order by ID
    pub async fn get_order(&self, id: Uuid) -> Result<Option<Order>> {
        let result = sqlx::query_as::<_, Order>(
            "SELECT * FROM trading.orders WHERE id = $1"
        )
        .bind(id)
        .fetch_optional(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
    
    /// Get order by client order ID
    pub async fn get_order_by_client_id(&self, fund_id: Uuid, client_order_id: &str) -> Result<Option<Order>> {
        let result = sqlx::query_as::<_, Order>(
            "SELECT * FROM trading.orders WHERE fund_id = $1 AND client_order_id = $2"
        )
        .bind(fund_id)
        .bind(client_order_id)
        .fetch_optional(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
    
    /// Update order status
    pub async fn update_order_status(
        &self,
        id: Uuid,
        status: OrderStatus,
        venue_order_id: Option<&str>,
        error_message: Option<&str>,
        error_code: Option<&str>,
    ) -> Result<Order> {
        let now = Utc::now();
        
        let result = sqlx::query_as::<_, Order>(
            r#"
            UPDATE trading.orders SET
                status = $2,
                venue_order_id = COALESCE($3, venue_order_id),
                error_message = $4,
                error_code = $5,
                updated_at = $6,
                submitted_at = CASE WHEN $2 = 'submitted' AND submitted_at IS NULL THEN $6 ELSE submitted_at END,
                cancelled_at = CASE WHEN $2 = 'cancelled' THEN $6 ELSE cancelled_at END
            WHERE id = $1
            RETURNING *
            "#,
        )
        .bind(id)
        .bind(status)
        .bind(venue_order_id)
        .bind(error_message)
        .bind(error_code)
        .bind(now)
        .fetch_one(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
    
    /// Update order fill
    pub async fn update_order_fill(
        &self,
        id: Uuid,
        filled_qty: Decimal,
        avg_price: Decimal,
        total_cost: Decimal,
        total_fees: Decimal,
    ) -> Result<Order> {
        let now = Utc::now();
        
        let result = sqlx::query_as::<_, Order>(
            r#"
            UPDATE trading.orders SET
                filled_quantity = filled_quantity + $2,
                remaining_quantity = remaining_quantity - $2,
                avg_fill_price = $3,
                total_cost = $4,
                total_fees = $5,
                status = CASE 
                    WHEN remaining_quantity - $2 <= 0 THEN 'filled'::order_status
                    ELSE 'partially_filled'::order_status
                END,
                filled_at = CASE 
                    WHEN remaining_quantity - $2 <= 0 THEN $6
                    ELSE filled_at
                END,
                updated_at = $6
            WHERE id = $1
            RETURNING *
            "#,
        )
        .bind(id)
        .bind(filled_qty)
        .bind(avg_price)
        .bind(total_cost)
        .bind(total_fees)
        .bind(now)
        .fetch_one(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
    
    /// List orders with filters
    pub async fn list_orders(
        &self,
        fund_id: Uuid,
        symbol: Option<&str>,
        side: Option<OrderSide>,
        status: Option<OrderStatus>,
        from_date: Option<DateTime<Utc>>,
        to_date: Option<DateTime<Utc>>,
        page: i32,
        page_size: i32,
    ) -> Result<(Vec<Order>, i64)> {
        let offset = (page - 1) * page_size;
        
        // Count query
        let count: i64 = sqlx::query_scalar(
            r#"
            SELECT COUNT(*) FROM trading.orders
            WHERE fund_id = $1
                AND ($2::text IS NULL OR symbol = $2)
                AND ($3::order_side IS NULL OR side = $3)
                AND ($4::order_status IS NULL OR status = $4)
                AND ($5::timestamptz IS NULL OR created_at >= $5)
                AND ($6::timestamptz IS NULL OR created_at <= $6)
            "#,
        )
        .bind(fund_id)
        .bind(symbol)
        .bind(side)
        .bind(status)
        .bind(from_date)
        .bind(to_date)
        .fetch_one(&self.pg_pool)
        .await?;
        
        // Data query
        let orders = sqlx::query_as::<_, Order>(
            r#"
            SELECT * FROM trading.orders
            WHERE fund_id = $1
                AND ($2::text IS NULL OR symbol = $2)
                AND ($3::order_side IS NULL OR side = $3)
                AND ($4::order_status IS NULL OR status = $4)
                AND ($5::timestamptz IS NULL OR created_at >= $5)
                AND ($6::timestamptz IS NULL OR created_at <= $6)
            ORDER BY created_at DESC
            LIMIT $7 OFFSET $8
            "#,
        )
        .bind(fund_id)
        .bind(symbol)
        .bind(side)
        .bind(status)
        .bind(from_date)
        .bind(to_date)
        .bind(page_size as i64)
        .bind(offset as i64)
        .fetch_all(&self.pg_pool)
        .await?;
        
        Ok((orders, count))
    }
    
    /// Get active orders count
    pub async fn get_active_orders_count(&self, fund_id: Uuid) -> Result<i64> {
        let count: i64 = sqlx::query_scalar(
            r#"
            SELECT COUNT(*) FROM trading.orders
            WHERE fund_id = $1 AND status IN ('pending', 'submitted', 'accepted', 'partially_filled')
            "#,
        )
        .bind(fund_id)
        .fetch_one(&self.pg_pool)
        .await?;
        
        Ok(count)
    }
    
    /// Cancel all active orders
    pub async fn cancel_all_orders(&self, fund_id: Uuid, symbol: Option<&str>) -> Result<i64> {
        let now = Utc::now();
        
        let result = sqlx::query(
            r#"
            UPDATE trading.orders SET
                status = 'cancelled',
                cancelled_at = $3,
                updated_at = $3
            WHERE fund_id = $1
                AND status IN ('pending', 'submitted', 'accepted', 'partially_filled')
                AND ($2::text IS NULL OR symbol = $2)
            "#,
        )
        .bind(fund_id)
        .bind(symbol)
        .bind(now)
        .execute(&self.pg_pool)
        .await?;
        
        Ok(result.rows_affected() as i64)
    }
}

// ============================================================================
// Fill Repository
// ============================================================================

impl Database {
    /// Create a new fill
    pub async fn create_fill(&self, fill: &Fill) -> Result<Fill> {
        let result = sqlx::query_as::<_, Fill>(
            r#"
            INSERT INTO trading.fills (
                id, order_id, fund_id, symbol, base_asset, quote_asset,
                side, quantity, price, total_value,
                fee_amount, fee_currency, fee_rate_bps,
                venue_id, venue_type, venue_fill_id, venue_trade_id,
                liquidity_type, expected_price, slippage_bps,
                executed_at, settled_at, created_at, metadata
            ) VALUES (
                $1, $2, $3, $4, $5, $6, $7, $8, $9, $10,
                $11, $12, $13, $14, $15, $16, $17, $18, $19, $20,
                $21, $22, $23, $24
            )
            RETURNING *
            "#,
        )
        .bind(&fill.id)
        .bind(&fill.order_id)
        .bind(&fill.fund_id)
        .bind(&fill.symbol)
        .bind(&fill.base_asset)
        .bind(&fill.quote_asset)
        .bind(&fill.side)
        .bind(&fill.quantity)
        .bind(&fill.price)
        .bind(&fill.total_value)
        .bind(&fill.fee_amount)
        .bind(&fill.fee_currency)
        .bind(&fill.fee_rate_bps)
        .bind(&fill.venue_id)
        .bind(&fill.venue_type)
        .bind(&fill.venue_fill_id)
        .bind(&fill.venue_trade_id)
        .bind(&fill.liquidity_type)
        .bind(&fill.expected_price)
        .bind(&fill.slippage_bps)
        .bind(&fill.executed_at)
        .bind(&fill.settled_at)
        .bind(&fill.created_at)
        .bind(&fill.metadata)
        .fetch_one(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
    
    /// Get fill by ID
    pub async fn get_fill(&self, id: Uuid) -> Result<Option<Fill>> {
        let result = sqlx::query_as::<_, Fill>(
            "SELECT * FROM trading.fills WHERE id = $1"
        )
        .bind(id)
        .fetch_optional(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
    
    /// Get fills for an order
    pub async fn get_fills_for_order(&self, order_id: Uuid) -> Result<Vec<Fill>> {
        let results = sqlx::query_as::<_, Fill>(
            "SELECT * FROM trading.fills WHERE order_id = $1 ORDER BY executed_at ASC"
        )
        .bind(order_id)
        .fetch_all(&self.pg_pool)
        .await?;
        
        Ok(results)
    }
    
    /// List fills with filters
    pub async fn list_fills(
        &self,
        fund_id: Uuid,
        symbol: Option<&str>,
        from_date: Option<DateTime<Utc>>,
        to_date: Option<DateTime<Utc>>,
        page: i32,
        page_size: i32,
    ) -> Result<(Vec<Fill>, i64, Decimal, Decimal)> {
        let offset = (page - 1) * page_size;
        
        // Aggregate query
        let agg = sqlx::query(
            r#"
            SELECT 
                COUNT(*) as count,
                COALESCE(SUM(total_value), 0) as total_value,
                COALESCE(SUM(fee_amount), 0) as total_fees
            FROM trading.fills
            WHERE fund_id = $1
                AND ($2::text IS NULL OR symbol = $2)
                AND ($3::timestamptz IS NULL OR executed_at >= $3)
                AND ($4::timestamptz IS NULL OR executed_at <= $4)
            "#,
        )
        .bind(fund_id)
        .bind(symbol)
        .bind(from_date)
        .bind(to_date)
        .fetch_one(&self.pg_pool)
        .await?;
        
        let count: i64 = agg.get("count");
        let total_value: Decimal = agg.get("total_value");
        let total_fees: Decimal = agg.get("total_fees");
        
        // Data query
        let fills = sqlx::query_as::<_, Fill>(
            r#"
            SELECT * FROM trading.fills
            WHERE fund_id = $1
                AND ($2::text IS NULL OR symbol = $2)
                AND ($3::timestamptz IS NULL OR executed_at >= $3)
                AND ($4::timestamptz IS NULL OR executed_at <= $4)
            ORDER BY executed_at DESC
            LIMIT $5 OFFSET $6
            "#,
        )
        .bind(fund_id)
        .bind(symbol)
        .bind(from_date)
        .bind(to_date)
        .bind(page_size as i64)
        .bind(offset as i64)
        .fetch_all(&self.pg_pool)
        .await?;
        
        Ok((fills, count, total_value, total_fees))
    }
}

// ============================================================================
// Position Repository
// ============================================================================

impl Database {
    /// Get or create position
    pub async fn get_or_create_position(
        &self,
        fund_id: Uuid,
        symbol: &str,
        base_asset: &str,
        quote_asset: &str,
        asset_class: AssetClass,
    ) -> Result<Position> {
        let now = Utc::now();
        
        // Try to get existing position
        let existing = sqlx::query_as::<_, Position>(
            "SELECT * FROM portfolio.positions WHERE fund_id = $1 AND symbol = $2 AND closed_at IS NULL"
        )
        .bind(fund_id)
        .bind(symbol)
        .fetch_optional(&self.pg_pool)
        .await?;
        
        if let Some(pos) = existing {
            return Ok(pos);
        }
        
        // Create new position
        let id = Uuid::new_v4();
        let result = sqlx::query_as::<_, Position>(
            r#"
            INSERT INTO portfolio.positions (
                id, fund_id, symbol, base_asset, quote_asset, asset_class,
                side, quantity, avg_entry_price, current_price,
                cost_basis, realized_pnl, unrealized_pnl, total_fees_paid,
                entry_count, exit_count, max_size, min_size,
                opened_at, last_updated_at, created_at, updated_at
            ) VALUES (
                $1, $2, $3, $4, $5, $6,
                'flat', 0, 0, 0,
                0, 0, 0, 0,
                0, 0, 0, 0,
                $7, $7, $7, $7
            )
            RETURNING *
            "#,
        )
        .bind(id)
        .bind(fund_id)
        .bind(symbol)
        .bind(base_asset)
        .bind(quote_asset)
        .bind(asset_class)
        .bind(now)
        .fetch_one(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
    
    /// Update position from fill
    pub async fn update_position_from_fill(
        &self,
        position_id: Uuid,
        fill: &Fill,
    ) -> Result<Position> {
        let now = Utc::now();
        
        // Calculate new position values based on fill
        let result = sqlx::query_as::<_, Position>(
            r#"
            UPDATE portfolio.positions SET
                quantity = CASE 
                    WHEN $3 = 'buy' THEN quantity + $4
                    ELSE quantity - $4
                END,
                cost_basis = CASE 
                    WHEN $3 = 'buy' THEN cost_basis + $5
                    ELSE cost_basis - ($5 * quantity / NULLIF(quantity + $4, 0))
                END,
                avg_entry_price = CASE 
                    WHEN $3 = 'buy' AND quantity + $4 > 0 
                        THEN (cost_basis + $5) / (quantity + $4)
                    ELSE avg_entry_price
                END,
                current_price = $6,
                total_fees_paid = total_fees_paid + $7,
                side = CASE 
                    WHEN quantity + CASE WHEN $3 = 'buy' THEN $4 ELSE -$4 END > 0 THEN 'long'
                    WHEN quantity + CASE WHEN $3 = 'buy' THEN $4 ELSE -$4 END < 0 THEN 'short'
                    ELSE 'flat'
                END,
                entry_count = entry_count + CASE WHEN $3 = 'buy' THEN 1 ELSE 0 END,
                exit_count = exit_count + CASE WHEN $3 = 'sell' THEN 1 ELSE 0 END,
                max_size = GREATEST(max_size, ABS(quantity + CASE WHEN $3 = 'buy' THEN $4 ELSE -$4 END)),
                last_updated_at = $8,
                updated_at = $8
            WHERE id = $1 AND fund_id = $2
            RETURNING *
            "#,
        )
        .bind(position_id)
        .bind(fill.fund_id)
        .bind(&fill.side)
        .bind(&fill.quantity)
        .bind(&fill.total_value)
        .bind(&fill.price)
        .bind(&fill.fee_amount)
        .bind(now)
        .fetch_one(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
    
    /// Get position by ID
    pub async fn get_position(&self, id: Uuid) -> Result<Option<Position>> {
        let result = sqlx::query_as::<_, Position>(
            "SELECT * FROM portfolio.positions WHERE id = $1"
        )
        .bind(id)
        .fetch_optional(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
    
    /// Get position by symbol
    pub async fn get_position_by_symbol(&self, fund_id: Uuid, symbol: &str) -> Result<Option<Position>> {
        let result = sqlx::query_as::<_, Position>(
            "SELECT * FROM portfolio.positions WHERE fund_id = $1 AND symbol = $2 AND closed_at IS NULL"
        )
        .bind(fund_id)
        .bind(symbol)
        .fetch_optional(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
    
    /// List positions
    pub async fn list_positions(
        &self,
        fund_id: Uuid,
        include_closed: bool,
    ) -> Result<Vec<Position>> {
        let results = if include_closed {
            sqlx::query_as::<_, Position>(
                "SELECT * FROM portfolio.positions WHERE fund_id = $1 ORDER BY last_updated_at DESC"
            )
            .bind(fund_id)
            .fetch_all(&self.pg_pool)
            .await?
        } else {
            sqlx::query_as::<_, Position>(
                "SELECT * FROM portfolio.positions WHERE fund_id = $1 AND closed_at IS NULL ORDER BY last_updated_at DESC"
            )
            .bind(fund_id)
            .fetch_all(&self.pg_pool)
            .await?
        };
        
        Ok(results)
    }
    
    /// Close position
    pub async fn close_position(&self, id: Uuid) -> Result<Position> {
        let now = Utc::now();
        
        let result = sqlx::query_as::<_, Position>(
            r#"
            UPDATE portfolio.positions SET
                side = 'flat',
                quantity = 0,
                closed_at = $2,
                updated_at = $2
            WHERE id = $1
            RETURNING *
            "#,
        )
        .bind(id)
        .bind(now)
        .fetch_one(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
}

// ============================================================================
// Venue Repository
// ============================================================================

impl Database {
    /// Get venue by ID
    pub async fn get_venue(&self, id: &str) -> Result<Option<Venue>> {
        let result = sqlx::query_as::<_, Venue>(
            "SELECT * FROM trading.venues WHERE id = $1"
        )
        .bind(id)
        .fetch_optional(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
    
    /// List all venues
    pub async fn list_venues(&self) -> Result<Vec<Venue>> {
        let results = sqlx::query_as::<_, Venue>(
            "SELECT * FROM trading.venues ORDER BY name"
        )
        .fetch_all(&self.pg_pool)
        .await?;
        
        Ok(results)
    }
    
    /// Update venue status
    pub async fn update_venue_status(
        &self,
        id: &str,
        status: ConnectionStatus,
        error_count: Option<i32>,
    ) -> Result<()> {
        let now = Utc::now();
        
        sqlx::query(
            r#"
            UPDATE trading.venues SET
                connection_status = $2,
                last_heartbeat = $3,
                error_count = COALESCE($4, error_count),
                updated_at = $3
            WHERE id = $1
            "#,
        )
        .bind(id)
        .bind(status)
        .bind(now)
        .bind(error_count)
        .execute(&self.pg_pool)
        .await?;
        
        Ok(())
    }
}

// ============================================================================
// Session Repository
// ============================================================================

impl Database {
    /// Create trading session
    pub async fn create_session(&self, session: &TradingSession) -> Result<TradingSession> {
        let result = sqlx::query_as::<_, TradingSession>(
            r#"
            INSERT INTO trading.sessions (
                id, fund_id, name, description, status,
                allowed_symbols, allowed_venues,
                max_orders_per_minute, max_position_value_usd, max_daily_loss_usd,
                orders_executed, total_volume_usd, realized_pnl,
                created_at, updated_at
            ) VALUES (
                $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $14
            )
            RETURNING *
            "#,
        )
        .bind(&session.id)
        .bind(&session.fund_id)
        .bind(&session.name)
        .bind(&session.description)
        .bind(&session.status)
        .bind(serde_json::to_value(&session.allowed_symbols).ok())
        .bind(serde_json::to_value(&session.allowed_venues).ok())
        .bind(&session.max_orders_per_minute)
        .bind(&session.max_position_value_usd)
        .bind(&session.max_daily_loss_usd)
        .bind(&session.orders_executed)
        .bind(&session.total_volume_usd)
        .bind(&session.realized_pnl)
        .bind(&session.created_at)
        .fetch_one(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
    
    /// Get session by ID
    pub async fn get_session(&self, id: Uuid) -> Result<Option<TradingSession>> {
        let result = sqlx::query_as::<_, TradingSession>(
            "SELECT * FROM trading.sessions WHERE id = $1"
        )
        .bind(id)
        .fetch_optional(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
    
    /// Update session status
    pub async fn update_session_status(
        &self,
        id: Uuid,
        status: SessionStatus,
    ) -> Result<TradingSession> {
        let now = Utc::now();
        
        let result = sqlx::query_as::<_, TradingSession>(
            r#"
            UPDATE trading.sessions SET
                status = $2,
                started_at = CASE WHEN $2 = 'active' AND started_at IS NULL THEN $3 ELSE started_at END,
                stopped_at = CASE WHEN $2 = 'stopped' THEN $3 ELSE stopped_at END,
                updated_at = $3
            WHERE id = $1
            RETURNING *
            "#,
        )
        .bind(id)
        .bind(status)
        .bind(now)
        .fetch_one(&self.pg_pool)
        .await?;
        
        Ok(result)
    }
    
    /// List sessions
    pub async fn list_sessions(&self, fund_id: Uuid) -> Result<Vec<TradingSession>> {
        let results = sqlx::query_as::<_, TradingSession>(
            "SELECT * FROM trading.sessions WHERE fund_id = $1 ORDER BY created_at DESC"
        )
        .bind(fund_id)
        .fetch_all(&self.pg_pool)
        .await?;
        
        Ok(results)
    }
}
