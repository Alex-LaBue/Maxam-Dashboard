//! Cache Module
//!
//! In-memory caching for frequently accessed data

use chrono::{DateTime, Utc};
use dashmap::DashMap;
use rust_decimal::Decimal;
use std::time::{Duration, Instant};
use tracing::info;

use crate::domain::{PriceTick, OrderBook, Ticker24h};

/// Cache entry with expiration
struct CacheEntry<T> {
    value: T,
    expires_at: Instant,
}

impl<T> CacheEntry<T> {
    fn new(value: T, ttl: Duration) -> Self {
        Self {
            value,
            expires_at: Instant::now() + ttl,
        }
    }
    
    fn is_expired(&self) -> bool {
        Instant::now() > self.expires_at
    }
}

/// In-memory price cache
pub struct PriceCache {
    prices: DashMap<String, CacheEntry<PriceTick>>,
    default_ttl: Duration,
}

impl PriceCache {
    pub fn new(ttl_secs: u64) -> Self {
        Self {
            prices: DashMap::new(),
            default_ttl: Duration::from_secs(ttl_secs),
        }
    }
    
    /// Get cached price
    pub fn get(&self, symbol: &str) -> Option<PriceTick> {
        self.prices.get(symbol).and_then(|entry| {
            if entry.is_expired() {
                None
            } else {
                Some(entry.value.clone())
            }
        })
    }
    
    /// Set cached price
    pub fn set(&self, symbol: &str, price: PriceTick) {
        self.prices.insert(
            symbol.to_string(),
            CacheEntry::new(price, self.default_ttl),
        );
    }
    
    /// Set with custom TTL
    pub fn set_with_ttl(&self, symbol: &str, price: PriceTick, ttl: Duration) {
        self.prices.insert(
            symbol.to_string(),
            CacheEntry::new(price, ttl),
        );
    }
    
    /// Remove expired entries
    pub fn cleanup(&self) {
        self.prices.retain(|_, entry| !entry.is_expired());
    }
    
    /// Get cache size
    pub fn len(&self) -> usize {
        self.prices.len()
    }
    
    /// Check if empty
    pub fn is_empty(&self) -> bool {
        self.prices.is_empty()
    }
    
    /// Clear all entries
    pub fn clear(&self) {
        self.prices.clear();
    }
}

/// In-memory order book cache
pub struct OrderBookCache {
    orderbooks: DashMap<String, CacheEntry<OrderBook>>,
    default_ttl: Duration,
}

impl OrderBookCache {
    pub fn new(ttl_secs: u64) -> Self {
        Self {
            orderbooks: DashMap::new(),
            default_ttl: Duration::from_secs(ttl_secs),
        }
    }
    
    pub fn get(&self, symbol: &str) -> Option<OrderBook> {
        self.orderbooks.get(symbol).and_then(|entry| {
            if entry.is_expired() {
                None
            } else {
                Some(entry.value.clone())
            }
        })
    }
    
    pub fn set(&self, symbol: &str, orderbook: OrderBook) {
        self.orderbooks.insert(
            symbol.to_string(),
            CacheEntry::new(orderbook, self.default_ttl),
        );
    }
    
    pub fn cleanup(&self) {
        self.orderbooks.retain(|_, entry| !entry.is_expired());
    }
    
    pub fn len(&self) -> usize {
        self.orderbooks.len()
    }
    
    pub fn clear(&self) {
        self.orderbooks.clear();
    }
}

/// In-memory ticker cache
pub struct TickerCache {
    tickers: DashMap<String, CacheEntry<Ticker24h>>,
    default_ttl: Duration,
}

impl TickerCache {
    pub fn new(ttl_secs: u64) -> Self {
        Self {
            tickers: DashMap::new(),
            default_ttl: Duration::from_secs(ttl_secs),
        }
    }
    
    pub fn get(&self, symbol: &str) -> Option<Ticker24h> {
        self.tickers.get(symbol).and_then(|entry| {
            if entry.is_expired() {
                None
            } else {
                Some(entry.value.clone())
            }
        })
    }
    
    pub fn set(&self, symbol: &str, ticker: Ticker24h) {
        self.tickers.insert(
            symbol.to_string(),
            CacheEntry::new(ticker, self.default_ttl),
        );
    }
    
    pub fn cleanup(&self) {
        self.tickers.retain(|_, entry| !entry.is_expired());
    }
    
    pub fn len(&self) -> usize {
        self.tickers.len()
    }
    
    pub fn clear(&self) {
        self.tickers.clear();
    }
}

/// Combined cache manager
pub struct CacheManager {
    pub prices: PriceCache,
    pub orderbooks: OrderBookCache,
    pub tickers: TickerCache,
}

impl CacheManager {
    pub fn new(price_ttl: u64, orderbook_ttl: u64, ticker_ttl: u64) -> Self {
        Self {
            prices: PriceCache::new(price_ttl),
            orderbooks: OrderBookCache::new(orderbook_ttl),
            tickers: TickerCache::new(ticker_ttl),
        }
    }
    
    /// Run cleanup on all caches
    pub fn cleanup_all(&self) {
        self.prices.cleanup();
        self.orderbooks.cleanup();
        self.tickers.cleanup();
    }
    
    /// Clear all caches
    pub fn clear_all(&self) {
        self.prices.clear();
        self.orderbooks.clear();
        self.tickers.clear();
    }
    
    /// Get total cached items
    pub fn total_items(&self) -> usize {
        self.prices.len() + self.orderbooks.len() + self.tickers.len()
    }
}

/// Start background cache cleanup task
pub fn start_cache_cleanup(cache: std::sync::Arc<CacheManager>, interval_secs: u64) {
    tokio::spawn(async move {
        let mut interval = tokio::time::interval(Duration::from_secs(interval_secs));
        
        loop {
            interval.tick().await;
            cache.cleanup_all();
            info!(
                prices = cache.prices.len(),
                orderbooks = cache.orderbooks.len(),
                tickers = cache.tickers.len(),
                "Cache cleanup completed"
            );
        }
    });
}
