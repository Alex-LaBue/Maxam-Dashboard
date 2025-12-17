//! Database Module
//!
//! PostgreSQL and Redis connections, and data repositories

use anyhow::{Result, Context};
use chrono::{DateTime, Utc};
use deadpool_redis::{Config as RedisConfig, Pool as RedisPool, Runtime};
use redis::AsyncCommands;
use rust_decimal::Decimal;
use sqlx::{postgres::PgPoolOptions, PgPool};
use std::time::{Duration, Instant};
use tracing::{info, error};
use uuid::Uuid;

use crate::config::{DatabaseConfig, RedisConfig as RedisSettings};
use crate::domain::*;

/// Database client with connection pools
#[derive(Clone)]
pub struct Database {
    pg_pool: PgPool,
    redis_pool: RedisPool,
}

impl Database {
    /// Create new database connections
    pub async fn new(db_config: &DatabaseConfig, redis_config: &RedisSettings) -> Result<Self> {
        // PostgreSQL connection pool
        let pg_pool = PgPoolOptions::new()
            .max_connections(db_config.max_connections)
            .min_connections(db_config.min_connections)
            .acquire_timeout(db_config.connect_timeout)
            .idle_timeout(Duration::from_secs(600))
            .max_lifetime(Duration::from_secs(3600))
            .connect(&db_config.url)
            .await
            .context("Failed to connect to PostgreSQL")?;
        
        // Test PostgreSQL connection
        sqlx::query("SELECT 1").execute(&pg_pool).await?;
        info!("PostgreSQL connection established");
        
        // Redis connection pool
        let redis_cfg = RedisConfig::from_url(&redis_config.url);
        let redis_pool = redis_cfg
            .create_pool(Some(Runtime::Tokio1))
            .context("Failed to create Redis pool")?;
        
        // Test Redis connection
        let mut conn = redis_pool.get().await?;
        let _: String = redis::cmd("PING").query_async(&mut conn).await?;
        info!("Redis connection established");
        
        Ok(Self { pg_pool, redis_pool })
    }
    
    /// Get PostgreSQL pool
    pub fn pg(&self) -> &PgPool {
        &self.pg_pool
    }
    
    /// Get Redis pool
    pub fn redis(&self) -> &RedisPool {
        &self.redis_pool
    }
    
    /// Health check for PostgreSQL
    pub async fn health_check(&self) -> Result<(bool, Duration)> {
        let start = Instant::now();
        sqlx::query("SELECT 1")
            .execute(&self.pg_pool)
            .await
            .map(|_| (true, start.elapsed()))
            .context("PostgreSQL health check failed")
    }
    
    /// Health check for Redis
    pub async fn redis_health_check(&self) -> Result<(bool, Duration)> {
        let start = Instant::now();
        let mut conn = self.redis_pool.get().await?;
        let _: String = redis::cmd("PING").query_async(&mut conn).await?;
        Ok((true, start.elapsed()))
    }
    
    // ========================================================================
    // Price Repository
    // ========================================================================
    
    /// Save price point
    pub async fn save_price(&self, price: &PricePoint) -> Result<()> {
        sqlx::query(
            r#"
            INSERT INTO price_history (id, symbol, price, volume, provider, timestamp, created_at)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            ON CONFLICT (symbol, provider, timestamp) DO UPDATE
            SET price = EXCLUDED.price, volume = EXCLUDED.volume
            "#,
        )
        .bind(price.id)
        .bind(&price.symbol)
        .bind(price.price)
        .bind(price.volume)
        .bind(&price.provider)
        .bind(price.timestamp)
        .bind(price.created_at)
        .execute(&self.pg_pool)
        .await?;
        
        Ok(())
    }
    
    /// Get price history
    pub async fn get_price_history(
        &self,
        symbol: &str,
        from: Option<DateTime<Utc>>,
        to: Option<DateTime<Utc>>,
        limit: i32,
    ) -> Result<Vec<PricePoint>> {
        let prices = sqlx::query_as::<_, PricePoint>(
            r#"
            SELECT id, symbol, price, volume, provider, timestamp, created_at
            FROM price_history
            WHERE symbol = $1
              AND ($2::timestamptz IS NULL OR timestamp >= $2)
              AND ($3::timestamptz IS NULL OR timestamp <= $3)
            ORDER BY timestamp DESC
            LIMIT $4
            "#,
        )
        .bind(symbol)
        .bind(from)
        .bind(to)
        .bind(limit)
        .fetch_all(&self.pg_pool)
        .await?;
        
        Ok(prices)
    }
    
    // ========================================================================
    // OHLCV Repository
    // ========================================================================
    
    /// Save candle
    pub async fn save_candle(&self, candle: &Candle) -> Result<()> {
        sqlx::query(
            r#"
            INSERT INTO ohlcv (
                id, symbol, timeframe, open, high, low, close, volume,
                quote_volume, trades, taker_buy_volume, taker_sell_volume,
                open_time, close_time, provider, created_at
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16)
            ON CONFLICT (symbol, timeframe, open_time) DO UPDATE
            SET high = GREATEST(ohlcv.high, EXCLUDED.high),
                low = LEAST(ohlcv.low, EXCLUDED.low),
                close = EXCLUDED.close,
                volume = EXCLUDED.volume,
                quote_volume = EXCLUDED.quote_volume,
                trades = EXCLUDED.trades
            "#,
        )
        .bind(candle.id)
        .bind(&candle.symbol)
        .bind(&candle.timeframe)
        .bind(candle.open)
        .bind(candle.high)
        .bind(candle.low)
        .bind(candle.close)
        .bind(candle.volume)
        .bind(candle.quote_volume)
        .bind(candle.trades)
        .bind(candle.taker_buy_volume)
        .bind(candle.taker_sell_volume)
        .bind(candle.open_time)
        .bind(candle.close_time)
        .bind(&candle.provider)
        .bind(candle.created_at)
        .execute(&self.pg_pool)
        .await?;
        
        Ok(())
    }
    
    /// Get OHLCV candles
    pub async fn get_ohlcv(
        &self,
        symbol: &str,
        timeframe: &str,
        from: Option<DateTime<Utc>>,
        to: Option<DateTime<Utc>>,
        limit: i32,
    ) -> Result<Vec<Candle>> {
        let candles = sqlx::query_as::<_, Candle>(
            r#"
            SELECT id, symbol, timeframe, open, high, low, close, volume,
                   quote_volume, trades, taker_buy_volume, taker_sell_volume,
                   open_time, close_time, provider, created_at
            FROM ohlcv
            WHERE symbol = $1 AND timeframe = $2
              AND ($3::timestamptz IS NULL OR open_time >= $3)
              AND ($4::timestamptz IS NULL OR open_time <= $4)
            ORDER BY open_time DESC
            LIMIT $5
            "#,
        )
        .bind(symbol)
        .bind(timeframe)
        .bind(from)
        .bind(to)
        .bind(limit)
        .fetch_all(&self.pg_pool)
        .await?;
        
        Ok(candles)
    }
    
    /// Get latest candle
    pub async fn get_latest_candle(&self, symbol: &str, timeframe: &str) -> Result<Option<Candle>> {
        let candle = sqlx::query_as::<_, Candle>(
            r#"
            SELECT id, symbol, timeframe, open, high, low, close, volume,
                   quote_volume, trades, taker_buy_volume, taker_sell_volume,
                   open_time, close_time, provider, created_at
            FROM ohlcv
            WHERE symbol = $1 AND timeframe = $2
            ORDER BY open_time DESC
            LIMIT 1
            "#,
        )
        .bind(symbol)
        .bind(timeframe)
        .fetch_optional(&self.pg_pool)
        .await?;
        
        Ok(candle)
    }
    
    // ========================================================================
    // Trade Repository
    // ========================================================================
    
    /// Save trade
    pub async fn save_trade(&self, trade: &Trade) -> Result<()> {
        sqlx::query(
            r#"
            INSERT INTO trades (
                id, symbol, trade_id, price, quantity, quote_quantity,
                side, is_maker, provider, traded_at, created_at
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
            ON CONFLICT (symbol, trade_id, provider) DO NOTHING
            "#,
        )
        .bind(trade.id)
        .bind(&trade.symbol)
        .bind(&trade.trade_id)
        .bind(trade.price)
        .bind(trade.quantity)
        .bind(trade.quote_quantity)
        .bind(&trade.side)
        .bind(trade.is_maker)
        .bind(&trade.provider)
        .bind(trade.traded_at)
        .bind(trade.created_at)
        .execute(&self.pg_pool)
        .await?;
        
        Ok(())
    }
    
    /// Get recent trades
    pub async fn get_trades(
        &self,
        symbol: &str,
        from: Option<DateTime<Utc>>,
        to: Option<DateTime<Utc>>,
        limit: i32,
    ) -> Result<Vec<Trade>> {
        let trades = sqlx::query_as::<_, Trade>(
            r#"
            SELECT id, symbol, trade_id, price, quantity, quote_quantity,
                   side, is_maker, provider, traded_at, created_at
            FROM trades
            WHERE symbol = $1
              AND ($2::timestamptz IS NULL OR traded_at >= $2)
              AND ($3::timestamptz IS NULL OR traded_at <= $3)
            ORDER BY traded_at DESC
            LIMIT $4
            "#,
        )
        .bind(symbol)
        .bind(from)
        .bind(to)
        .bind(limit)
        .fetch_all(&self.pg_pool)
        .await?;
        
        Ok(trades)
    }
    
    // ========================================================================
    // Asset Repository
    // ========================================================================
    
    /// Get asset by symbol
    pub async fn get_asset(&self, symbol: &str) -> Result<Option<Asset>> {
        let asset = sqlx::query_as::<_, Asset>(
            r#"
            SELECT id, symbol, name, asset_class, decimals, contract_address,
                   chain, logo_url, coingecko_id, market_cap_rank, is_active,
                   created_at, updated_at
            FROM assets
            WHERE symbol = $1
            "#,
        )
        .bind(symbol)
        .fetch_optional(&self.pg_pool)
        .await?;
        
        Ok(asset)
    }
    
    /// List all assets
    pub async fn list_assets(&self, asset_class: Option<&str>) -> Result<Vec<Asset>> {
        let assets = sqlx::query_as::<_, Asset>(
            r#"
            SELECT id, symbol, name, asset_class, decimals, contract_address,
                   chain, logo_url, coingecko_id, market_cap_rank, is_active,
                   created_at, updated_at
            FROM assets
            WHERE is_active = true
              AND ($1::text IS NULL OR asset_class::text = $1)
            ORDER BY market_cap_rank NULLS LAST, symbol
            "#,
        )
        .bind(asset_class)
        .fetch_all(&self.pg_pool)
        .await?;
        
        Ok(assets)
    }
    
    // ========================================================================
    // Symbol Repository
    // ========================================================================
    
    /// Get symbol info
    pub async fn get_symbol(&self, symbol: &str) -> Result<Option<Symbol>> {
        let sym = sqlx::query_as::<_, Symbol>(
            r#"
            SELECT id, symbol, base_asset, quote_asset, asset_class,
                   min_quantity, max_quantity, quantity_precision, price_precision,
                   min_notional, is_active, providers, created_at, updated_at
            FROM symbols
            WHERE symbol = $1
            "#,
        )
        .bind(symbol)
        .fetch_optional(&self.pg_pool)
        .await?;
        
        Ok(sym)
    }
    
    /// List all symbols
    pub async fn list_symbols(&self, asset_class: Option<&str>) -> Result<Vec<Symbol>> {
        let symbols = sqlx::query_as::<_, Symbol>(
            r#"
            SELECT id, symbol, base_asset, quote_asset, asset_class,
                   min_quantity, max_quantity, quantity_precision, price_precision,
                   min_notional, is_active, providers, created_at, updated_at
            FROM symbols
            WHERE is_active = true
              AND ($1::text IS NULL OR asset_class::text = $1)
            ORDER BY symbol
            "#,
        )
        .bind(asset_class)
        .fetch_all(&self.pg_pool)
        .await?;
        
        Ok(symbols)
    }
    
    /// Search symbols
    pub async fn search_symbols(&self, query: &str, limit: i32) -> Result<Vec<Symbol>> {
        let search = format!("%{}%", query.to_uppercase());
        
        let symbols = sqlx::query_as::<_, Symbol>(
            r#"
            SELECT id, symbol, base_asset, quote_asset, asset_class,
                   min_quantity, max_quantity, quantity_precision, price_precision,
                   min_notional, is_active, providers, created_at, updated_at
            FROM symbols
            WHERE is_active = true
              AND (symbol ILIKE $1 OR base_asset ILIKE $1 OR quote_asset ILIKE $1)
            ORDER BY 
                CASE WHEN symbol = $2 THEN 0
                     WHEN symbol LIKE $3 THEN 1
                     ELSE 2
                END,
                symbol
            LIMIT $4
            "#,
        )
        .bind(&search)
        .bind(query.to_uppercase())
        .bind(format!("{}%", query.to_uppercase()))
        .bind(limit)
        .fetch_all(&self.pg_pool)
        .await?;
        
        Ok(symbols)
    }
    
    // ========================================================================
    // Provider Repository
    // ========================================================================
    
    /// Get provider
    pub async fn get_provider(&self, id: &str) -> Result<Option<Provider>> {
        let provider = sqlx::query_as::<_, Provider>(
            r#"
            SELECT id, name, provider_type, is_enabled, is_connected,
                   supported_symbols, rate_limit_remaining, rate_limit_reset,
                   last_heartbeat, error_count, last_error, created_at, updated_at
            FROM providers
            WHERE id = $1
            "#,
        )
        .bind(id)
        .fetch_optional(&self.pg_pool)
        .await?;
        
        Ok(provider)
    }
    
    /// List all providers
    pub async fn list_providers(&self) -> Result<Vec<Provider>> {
        let providers = sqlx::query_as::<_, Provider>(
            r#"
            SELECT id, name, provider_type, is_enabled, is_connected,
                   supported_symbols, rate_limit_remaining, rate_limit_reset,
                   last_heartbeat, error_count, last_error, created_at, updated_at
            FROM providers
            ORDER BY name
            "#,
        )
        .fetch_all(&self.pg_pool)
        .await?;
        
        Ok(providers)
    }
    
    /// Update provider status
    pub async fn update_provider_status(
        &self,
        id: &str,
        is_enabled: bool,
        is_connected: bool,
    ) -> Result<()> {
        sqlx::query(
            r#"
            UPDATE providers
            SET is_enabled = $2, is_connected = $3, updated_at = NOW()
            WHERE id = $1
            "#,
        )
        .bind(id)
        .bind(is_enabled)
        .bind(is_connected)
        .execute(&self.pg_pool)
        .await?;
        
        Ok(())
    }
    
    // ========================================================================
    // Cache Operations (Redis)
    // ========================================================================
    
    /// Cache price
    pub async fn cache_price(&self, symbol: &str, price: &PriceTick, ttl_secs: u64) -> Result<()> {
        let key = format!("price:{}", symbol);
        let value = serde_json::to_string(price)?;
        
        let mut conn = self.redis_pool.get().await?;
        conn.set_ex::<_, _, ()>(&key, &value, ttl_secs).await?;
        
        Ok(())
    }
    
    /// Get cached price
    pub async fn get_cached_price(&self, symbol: &str) -> Result<Option<PriceTick>> {
        let key = format!("price:{}", symbol);
        
        let mut conn = self.redis_pool.get().await?;
        let value: Option<String> = conn.get(&key).await?;
        
        match value {
            Some(v) => Ok(Some(serde_json::from_str(&v)?)),
            None => Ok(None),
        }
    }
    
    /// Cache order book
    pub async fn cache_orderbook(&self, symbol: &str, orderbook: &OrderBook, ttl_secs: u64) -> Result<()> {
        let key = format!("orderbook:{}", symbol);
        let value = serde_json::to_string(orderbook)?;
        
        let mut conn = self.redis_pool.get().await?;
        conn.set_ex::<_, _, ()>(&key, &value, ttl_secs).await?;
        
        Ok(())
    }
    
    /// Get cached order book
    pub async fn get_cached_orderbook(&self, symbol: &str) -> Result<Option<OrderBook>> {
        let key = format!("orderbook:{}", symbol);
        
        let mut conn = self.redis_pool.get().await?;
        let value: Option<String> = conn.get(&key).await?;
        
        match value {
            Some(v) => Ok(Some(serde_json::from_str(&v)?)),
            None => Ok(None),
        }
    }
    
    /// Cache ticker
    pub async fn cache_ticker(&self, symbol: &str, ticker: &Ticker24h, ttl_secs: u64) -> Result<()> {
        let key = format!("ticker:{}", symbol);
        let value = serde_json::to_string(ticker)?;
        
        let mut conn = self.redis_pool.get().await?;
        conn.set_ex::<_, _, ()>(&key, &value, ttl_secs).await?;
        
        Ok(())
    }
    
    /// Get cached ticker
    pub async fn get_cached_ticker(&self, symbol: &str) -> Result<Option<Ticker24h>> {
        let key = format!("ticker:{}", symbol);
        
        let mut conn = self.redis_pool.get().await?;
        let value: Option<String> = conn.get(&key).await?;
        
        match value {
            Some(v) => Ok(Some(serde_json::from_str(&v)?)),
            None => Ok(None),
        }
    }
    
    /// Clear all cache
    pub async fn clear_cache(&self) -> Result<i64> {
        let mut conn = self.redis_pool.get().await?;
        
        // Get all keys matching our patterns
        let keys: Vec<String> = redis::cmd("KEYS")
            .arg("price:*")
            .query_async(&mut conn)
            .await?;
        
        let ob_keys: Vec<String> = redis::cmd("KEYS")
            .arg("orderbook:*")
            .query_async(&mut conn)
            .await?;
        
        let ticker_keys: Vec<String> = redis::cmd("KEYS")
            .arg("ticker:*")
            .query_async(&mut conn)
            .await?;
        
        let mut count = 0i64;
        
        for key in keys.into_iter().chain(ob_keys).chain(ticker_keys) {
            let _: () = conn.del(&key).await?;
            count += 1;
        }
        
        Ok(count)
    }
}
