//! Data Providers Module
//!
//! Adapters for external data sources: Binance, Jupiter, Coinbase, CoinGecko

use anyhow::{Result, bail};
use async_trait::async_trait;
use chrono::{DateTime, Utc};
use reqwest::Client;
use rust_decimal::Decimal;
use rust_decimal_macros::dec;
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::sync::Arc;
use tokio::sync::RwLock;
use tracing::{info, warn, error};
use uuid::Uuid;

use crate::config::Settings;
use crate::domain::*;

/// Provider adapter trait
#[async_trait]
pub trait DataProvider: Send + Sync {
    fn id(&self) -> &str;
    fn name(&self) -> &str;
    fn provider_type(&self) -> ProviderType;
    fn is_connected(&self) -> bool;
    
    async fn connect(&mut self) -> Result<()>;
    async fn disconnect(&mut self) -> Result<()>;
    
    async fn get_price(&self, symbol: &str) -> Result<PriceTick>;
    async fn get_ohlcv(&self, symbol: &str, timeframe: Timeframe, limit: i32) -> Result<Vec<Candle>>;
    async fn get_orderbook(&self, symbol: &str, depth: i32) -> Result<OrderBook>;
    async fn get_ticker(&self, symbol: &str) -> Result<Ticker24h>;
    async fn get_trades(&self, symbol: &str, limit: i32) -> Result<Vec<Trade>>;
    
    fn supported_symbols(&self) -> Vec<String>;
}

/// Manages all data providers
pub struct ProviderManager {
    providers: RwLock<HashMap<String, Arc<dyn DataProvider>>>,
    http_client: Client,
}

impl ProviderManager {
    /// Create and initialize provider manager
    pub async fn new(settings: &Settings) -> Result<Self> {
        let http_client = Client::builder()
            .timeout(std::time::Duration::from_secs(30))
            .build()?;
        
        let mut providers: HashMap<String, Arc<dyn DataProvider>> = HashMap::new();
        
        // Initialize Binance
        if settings.providers.binance.enabled {
            let binance = BinanceProvider::new(&settings.providers.binance, http_client.clone());
            providers.insert("binance".to_string(), Arc::new(binance));
            info!("Binance provider initialized");
        }
        
        // Initialize Coinbase
        if settings.providers.coinbase.enabled {
            let coinbase = CoinbaseProvider::new(&settings.providers.coinbase, http_client.clone());
            providers.insert("coinbase".to_string(), Arc::new(coinbase));
            info!("Coinbase provider initialized");
        }
        
        // Initialize Jupiter
        if settings.providers.jupiter.enabled {
            let jupiter = JupiterProvider::new(&settings.providers.jupiter, http_client.clone());
            providers.insert("jupiter".to_string(), Arc::new(jupiter));
            info!("Jupiter provider initialized");
        }
        
        // Initialize CoinGecko
        if settings.providers.coingecko.enabled {
            let coingecko = CoinGeckoProvider::new(&settings.providers.coingecko, http_client.clone());
            providers.insert("coingecko".to_string(), Arc::new(coingecko));
            info!("CoinGecko provider initialized");
        }
        
        Ok(Self {
            providers: RwLock::new(providers),
            http_client,
        })
    }
    
    /// Get number of providers
    pub fn provider_count(&self) -> usize {
        // This is a sync estimate, actual count may vary
        4 // Max providers we support
    }
    
    /// Get price from best available provider
    pub async fn get_price(&self, symbol: &str, provider: Option<&str>) -> Result<PriceTick> {
        let providers = self.providers.read().await;
        
        if let Some(provider_id) = provider {
            if let Some(p) = providers.get(provider_id) {
                return p.get_price(symbol).await;
            }
            bail!("Provider not found: {}", provider_id);
        }
        
        // Try providers in priority order
        let priority = ["binance", "coinbase", "jupiter", "coingecko"];
        
        for provider_id in priority {
            if let Some(p) = providers.get(provider_id) {
                if p.is_connected() {
                    match p.get_price(symbol).await {
                        Ok(price) => return Ok(price),
                        Err(e) => warn!(provider = provider_id, error = %e, "Failed to get price"),
                    }
                }
            }
        }
        
        bail!("No provider available for symbol: {}", symbol)
    }
    
    /// Get all prices from all providers
    pub async fn get_all_prices(&self) -> Result<Vec<PriceTick>> {
        let providers = self.providers.read().await;
        let mut prices = Vec::new();
        
        for (_, provider) in providers.iter() {
            if provider.is_connected() {
                // Get prices for common symbols
                let symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT"];
                for symbol in symbols {
                    if let Ok(price) = provider.get_price(symbol).await {
                        prices.push(price);
                    }
                }
            }
        }
        
        Ok(prices)
    }
    
    /// Get OHLCV data
    pub async fn get_ohlcv(
        &self,
        symbol: &str,
        timeframe: Timeframe,
        _from: Option<DateTime<Utc>>,
        _to: Option<DateTime<Utc>>,
        limit: i32,
        provider: Option<&str>,
    ) -> Result<Vec<Candle>> {
        let providers = self.providers.read().await;
        
        if let Some(provider_id) = provider {
            if let Some(p) = providers.get(provider_id) {
                return p.get_ohlcv(symbol, timeframe, limit).await;
            }
        }
        
        // Try first available provider
        for (_, p) in providers.iter() {
            if p.is_connected() {
                if let Ok(candles) = p.get_ohlcv(symbol, timeframe, limit).await {
                    return Ok(candles);
                }
            }
        }
        
        bail!("No provider available for OHLCV: {}", symbol)
    }
    
    /// Get order book
    pub async fn get_orderbook(&self, symbol: &str, depth: i32, provider: Option<&str>) -> Result<OrderBook> {
        let providers = self.providers.read().await;
        
        if let Some(provider_id) = provider {
            if let Some(p) = providers.get(provider_id) {
                return p.get_orderbook(symbol, depth).await;
            }
        }
        
        for (_, p) in providers.iter() {
            if p.is_connected() {
                if let Ok(ob) = p.get_orderbook(symbol, depth).await {
                    return Ok(ob);
                }
            }
        }
        
        bail!("No provider available for orderbook: {}", symbol)
    }
    
    /// Get ticker
    pub async fn get_ticker(&self, symbol: &str) -> Result<Ticker24h> {
        let providers = self.providers.read().await;
        
        for (_, p) in providers.iter() {
            if p.is_connected() {
                if let Ok(ticker) = p.get_ticker(symbol).await {
                    return Ok(ticker);
                }
            }
        }
        
        bail!("No provider available for ticker: {}", symbol)
    }
    
    /// Get all tickers
    pub async fn get_all_tickers(&self) -> Result<Vec<Ticker24h>> {
        let providers = self.providers.read().await;
        let mut tickers = Vec::new();
        
        // Try Binance first as it has good ticker data
        if let Some(p) = providers.get("binance") {
            if p.is_connected() {
                let symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT", "XRP/USDT"];
                for symbol in symbols {
                    if let Ok(ticker) = p.get_ticker(symbol).await {
                        tickers.push(ticker);
                    }
                }
            }
        }
        
        Ok(tickers)
    }
    
    /// Get provider status
    pub async fn get_status(&self) -> (i32, i32) {
        let providers = self.providers.read().await;
        let total = providers.len() as i32;
        let connected = providers.values().filter(|p| p.is_connected()).count() as i32;
        (connected, total)
    }
    
    /// List all providers
    pub async fn list_providers(&self) -> Vec<(String, String, ProviderType, bool)> {
        let providers = self.providers.read().await;
        providers.iter()
            .map(|(id, p)| (id.clone(), p.name().to_string(), p.provider_type(), p.is_connected()))
            .collect()
    }
}

// ============================================================================
// Binance Provider
// ============================================================================

use crate::config::BinanceProviderConfig;

pub struct BinanceProvider {
    config: BinanceProviderConfig,
    client: Client,
    connected: bool,
}

impl BinanceProvider {
    pub fn new(config: &BinanceProviderConfig, client: Client) -> Self {
        Self {
            config: config.clone(),
            client,
            connected: true,
        }
    }
    
    fn normalize_symbol(&self, symbol: &str) -> String {
        symbol.replace("/", "").replace("-", "").to_uppercase()
    }
}

#[async_trait]
impl DataProvider for BinanceProvider {
    fn id(&self) -> &str { "binance" }
    fn name(&self) -> &str { "Binance" }
    fn provider_type(&self) -> ProviderType { ProviderType::Cex }
    fn is_connected(&self) -> bool { self.connected }
    
    async fn connect(&mut self) -> Result<()> {
        self.connected = true;
        Ok(())
    }
    
    async fn disconnect(&mut self) -> Result<()> {
        self.connected = false;
        Ok(())
    }
    
    async fn get_price(&self, symbol: &str) -> Result<PriceTick> {
        let normalized = self.normalize_symbol(symbol);
        let url = format!("{}/api/v3/ticker/price?symbol={}", self.config.api_url, normalized);
        
        #[derive(Deserialize)]
        struct BinancePrice {
            symbol: String,
            price: String,
        }
        
        let resp: BinancePrice = self.client.get(&url).send().await?.json().await?;
        
        Ok(PriceTick {
            symbol: symbol.to_string(),
            price: resp.price.parse()?,
            bid: None,
            ask: None,
            volume_24h: None,
            change_24h: None,
            change_24h_pct: None,
            provider: "binance".to_string(),
            timestamp: Utc::now(),
        })
    }
    
    async fn get_ohlcv(&self, symbol: &str, timeframe: Timeframe, limit: i32) -> Result<Vec<Candle>> {
        let normalized = self.normalize_symbol(symbol);
        let interval = match timeframe {
            Timeframe::Minute1 => "1m",
            Timeframe::Minute5 => "5m",
            Timeframe::Minute15 => "15m",
            Timeframe::Hour1 => "1h",
            Timeframe::Hour4 => "4h",
            Timeframe::Day1 => "1d",
            _ => "1h",
        };
        
        let url = format!(
            "{}/api/v3/klines?symbol={}&interval={}&limit={}",
            self.config.api_url, normalized, interval, limit
        );
        
        let resp: Vec<Vec<serde_json::Value>> = self.client.get(&url).send().await?.json().await?;
        
        let candles: Vec<Candle> = resp.iter().map(|k| {
            Candle {
                id: Uuid::new_v4(),
                symbol: symbol.to_string(),
                timeframe: timeframe.to_string(),
                open: k[1].as_str().unwrap_or("0").parse().unwrap_or(dec!(0)),
                high: k[2].as_str().unwrap_or("0").parse().unwrap_or(dec!(0)),
                low: k[3].as_str().unwrap_or("0").parse().unwrap_or(dec!(0)),
                close: k[4].as_str().unwrap_or("0").parse().unwrap_or(dec!(0)),
                volume: k[5].as_str().unwrap_or("0").parse().unwrap_or(dec!(0)),
                quote_volume: Some(k[7].as_str().unwrap_or("0").parse().unwrap_or(dec!(0))),
                trades: k[8].as_i64(),
                taker_buy_volume: Some(k[9].as_str().unwrap_or("0").parse().unwrap_or(dec!(0))),
                taker_sell_volume: None,
                open_time: DateTime::from_timestamp_millis(k[0].as_i64().unwrap_or(0)).unwrap_or(Utc::now()),
                close_time: DateTime::from_timestamp_millis(k[6].as_i64().unwrap_or(0)).unwrap_or(Utc::now()),
                provider: "binance".to_string(),
                created_at: Utc::now(),
            }
        }).collect();
        
        Ok(candles)
    }
    
    async fn get_orderbook(&self, symbol: &str, depth: i32) -> Result<OrderBook> {
        let normalized = self.normalize_symbol(symbol);
        let url = format!(
            "{}/api/v3/depth?symbol={}&limit={}",
            self.config.api_url, normalized, depth.min(1000)
        );
        
        #[derive(Deserialize)]
        struct BinanceDepth {
            lastUpdateId: i64,
            bids: Vec<Vec<String>>,
            asks: Vec<Vec<String>>,
        }
        
        let resp: BinanceDepth = self.client.get(&url).send().await?.json().await?;
        
        let bids: Vec<OrderBookLevel> = resp.bids.iter().map(|b| {
            OrderBookLevel {
                price: b[0].parse().unwrap_or(dec!(0)),
                quantity: b[1].parse().unwrap_or(dec!(0)),
                orders: None,
            }
        }).collect();
        
        let asks: Vec<OrderBookLevel> = resp.asks.iter().map(|a| {
            OrderBookLevel {
                price: a[0].parse().unwrap_or(dec!(0)),
                quantity: a[1].parse().unwrap_or(dec!(0)),
                orders: None,
            }
        }).collect();
        
        Ok(OrderBook {
            symbol: symbol.to_string(),
            bids,
            asks,
            last_update_id: Some(resp.lastUpdateId),
            timestamp: Utc::now(),
            provider: "binance".to_string(),
        })
    }
    
    async fn get_ticker(&self, symbol: &str) -> Result<Ticker24h> {
        let normalized = self.normalize_symbol(symbol);
        let url = format!("{}/api/v3/ticker/24hr?symbol={}", self.config.api_url, normalized);
        
        #[derive(Deserialize)]
        struct BinanceTicker {
            symbol: String,
            priceChange: String,
            priceChangePercent: String,
            weightedAvgPrice: String,
            prevClosePrice: String,
            lastPrice: String,
            bidPrice: String,
            askPrice: String,
            openPrice: String,
            highPrice: String,
            lowPrice: String,
            volume: String,
            quoteVolume: String,
            openTime: i64,
            closeTime: i64,
            count: i64,
        }
        
        let resp: BinanceTicker = self.client.get(&url).send().await?.json().await?;
        
        Ok(Ticker24h {
            symbol: symbol.to_string(),
            price: resp.lastPrice.parse()?,
            price_change: resp.priceChange.parse()?,
            price_change_pct: resp.priceChangePercent.parse()?,
            high_24h: resp.highPrice.parse()?,
            low_24h: resp.lowPrice.parse()?,
            volume_24h: resp.volume.parse()?,
            quote_volume_24h: resp.quoteVolume.parse()?,
            open_price: resp.openPrice.parse()?,
            prev_close: Some(resp.prevClosePrice.parse()?),
            weighted_avg_price: Some(resp.weightedAvgPrice.parse()?),
            bid: Some(resp.bidPrice.parse()?),
            ask: Some(resp.askPrice.parse()?),
            trades_24h: Some(resp.count),
            open_time: DateTime::from_timestamp_millis(resp.openTime).unwrap_or(Utc::now()),
            close_time: DateTime::from_timestamp_millis(resp.closeTime).unwrap_or(Utc::now()),
            provider: "binance".to_string(),
            updated_at: Utc::now(),
        })
    }
    
    async fn get_trades(&self, symbol: &str, limit: i32) -> Result<Vec<Trade>> {
        let normalized = self.normalize_symbol(symbol);
        let url = format!(
            "{}/api/v3/trades?symbol={}&limit={}",
            self.config.api_url, normalized, limit.min(1000)
        );
        
        #[derive(Deserialize)]
        struct BinanceTrade {
            id: i64,
            price: String,
            qty: String,
            quoteQty: String,
            time: i64,
            isBuyerMaker: bool,
        }
        
        let resp: Vec<BinanceTrade> = self.client.get(&url).send().await?.json().await?;
        
        let trades: Vec<Trade> = resp.iter().map(|t| {
            Trade {
                id: Uuid::new_v4(),
                symbol: symbol.to_string(),
                trade_id: t.id.to_string(),
                price: t.price.parse().unwrap_or(dec!(0)),
                quantity: t.qty.parse().unwrap_or(dec!(0)),
                quote_quantity: t.quoteQty.parse().unwrap_or(dec!(0)),
                side: if t.isBuyerMaker { TradeSide::Sell } else { TradeSide::Buy },
                is_maker: t.isBuyerMaker,
                provider: "binance".to_string(),
                traded_at: DateTime::from_timestamp_millis(t.time).unwrap_or(Utc::now()),
                created_at: Utc::now(),
            }
        }).collect();
        
        Ok(trades)
    }
    
    fn supported_symbols(&self) -> Vec<String> {
        vec![
            "BTC/USDT".to_string(), "ETH/USDT".to_string(), "BNB/USDT".to_string(),
            "SOL/USDT".to_string(), "XRP/USDT".to_string(), "ADA/USDT".to_string(),
        ]
    }
}

// ============================================================================
// Jupiter Provider (Solana)
// ============================================================================

use crate::config::JupiterProviderConfig;

pub struct JupiterProvider {
    config: JupiterProviderConfig,
    client: Client,
    connected: bool,
}

impl JupiterProvider {
    pub fn new(config: &JupiterProviderConfig, client: Client) -> Self {
        Self {
            config: config.clone(),
            client,
            connected: true,
        }
    }
}

#[async_trait]
impl DataProvider for JupiterProvider {
    fn id(&self) -> &str { "jupiter" }
    fn name(&self) -> &str { "Jupiter" }
    fn provider_type(&self) -> ProviderType { ProviderType::Dex }
    fn is_connected(&self) -> bool { self.connected }
    
    async fn connect(&mut self) -> Result<()> {
        self.connected = true;
        Ok(())
    }
    
    async fn disconnect(&mut self) -> Result<()> {
        self.connected = false;
        Ok(())
    }
    
    async fn get_price(&self, symbol: &str) -> Result<PriceTick> {
        // Jupiter price API uses token IDs or symbols
        let token = match symbol.to_uppercase().as_str() {
            "SOL/USDC" | "SOL" => "So11111111111111111111111111111111111111112",
            "USDC" => "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
            _ => symbol,
        };
        
        let url = format!("{}/price?ids={}", self.config.price_api_url, token);
        
        #[derive(Deserialize)]
        struct JupiterPrice {
            data: HashMap<String, JupiterPriceData>,
        }
        
        #[derive(Deserialize)]
        struct JupiterPriceData {
            price: f64,
        }
        
        let resp: JupiterPrice = self.client.get(&url).send().await?.json().await?;
        
        let price = resp.data.get(token)
            .map(|p| Decimal::try_from(p.price).unwrap_or(dec!(0)))
            .unwrap_or(dec!(0));
        
        Ok(PriceTick {
            symbol: symbol.to_string(),
            price,
            bid: None,
            ask: None,
            volume_24h: None,
            change_24h: None,
            change_24h_pct: None,
            provider: "jupiter".to_string(),
            timestamp: Utc::now(),
        })
    }
    
    async fn get_ohlcv(&self, _symbol: &str, _timeframe: Timeframe, _limit: i32) -> Result<Vec<Candle>> {
        // Jupiter doesn't provide OHLCV data directly
        bail!("OHLCV not supported by Jupiter")
    }
    
    async fn get_orderbook(&self, _symbol: &str, _depth: i32) -> Result<OrderBook> {
        // Jupiter aggregates across AMMs, no traditional order book
        bail!("Order book not supported by Jupiter")
    }
    
    async fn get_ticker(&self, symbol: &str) -> Result<Ticker24h> {
        let price = self.get_price(symbol).await?;
        
        Ok(Ticker24h {
            symbol: symbol.to_string(),
            price: price.price,
            price_change: dec!(0),
            price_change_pct: dec!(0),
            high_24h: price.price,
            low_24h: price.price,
            volume_24h: dec!(0),
            quote_volume_24h: dec!(0),
            open_price: price.price,
            prev_close: None,
            weighted_avg_price: None,
            bid: None,
            ask: None,
            trades_24h: None,
            open_time: Utc::now() - chrono::Duration::hours(24),
            close_time: Utc::now(),
            provider: "jupiter".to_string(),
            updated_at: Utc::now(),
        })
    }
    
    async fn get_trades(&self, _symbol: &str, _limit: i32) -> Result<Vec<Trade>> {
        bail!("Trades not supported by Jupiter")
    }
    
    fn supported_symbols(&self) -> Vec<String> {
        vec![
            "SOL/USDC".to_string(), "JUP/USDC".to_string(), "RAY/USDC".to_string(),
            "ORCA/USDC".to_string(), "BONK/USDC".to_string(),
        ]
    }
}

// ============================================================================
// Coinbase Provider
// ============================================================================

use crate::config::CoinbaseProviderConfig;

pub struct CoinbaseProvider {
    config: CoinbaseProviderConfig,
    client: Client,
    connected: bool,
}

impl CoinbaseProvider {
    pub fn new(config: &CoinbaseProviderConfig, client: Client) -> Self {
        Self {
            config: config.clone(),
            client,
            connected: config.api_key.is_some(),
        }
    }
    
    fn normalize_symbol(&self, symbol: &str) -> String {
        symbol.replace("/", "-").to_uppercase()
    }
}

#[async_trait]
impl DataProvider for CoinbaseProvider {
    fn id(&self) -> &str { "coinbase" }
    fn name(&self) -> &str { "Coinbase" }
    fn provider_type(&self) -> ProviderType { ProviderType::Cex }
    fn is_connected(&self) -> bool { self.connected }
    
    async fn connect(&mut self) -> Result<()> {
        self.connected = true;
        Ok(())
    }
    
    async fn disconnect(&mut self) -> Result<()> {
        self.connected = false;
        Ok(())
    }
    
    async fn get_price(&self, symbol: &str) -> Result<PriceTick> {
        let normalized = self.normalize_symbol(symbol);
        let url = format!("{}/products/{}/ticker", self.config.api_url, normalized);
        
        #[derive(Deserialize)]
        struct CoinbaseTicker {
            price: String,
            bid: String,
            ask: String,
            volume: String,
        }
        
        let resp: CoinbaseTicker = self.client.get(&url).send().await?.json().await?;
        
        Ok(PriceTick {
            symbol: symbol.to_string(),
            price: resp.price.parse()?,
            bid: Some(resp.bid.parse()?),
            ask: Some(resp.ask.parse()?),
            volume_24h: Some(resp.volume.parse()?),
            change_24h: None,
            change_24h_pct: None,
            provider: "coinbase".to_string(),
            timestamp: Utc::now(),
        })
    }
    
    async fn get_ohlcv(&self, symbol: &str, timeframe: Timeframe, limit: i32) -> Result<Vec<Candle>> {
        let normalized = self.normalize_symbol(symbol);
        let granularity = timeframe.seconds();
        
        let url = format!(
            "{}/products/{}/candles?granularity={}",
            self.config.api_url, normalized, granularity
        );
        
        // Coinbase returns [[time, low, high, open, close, volume], ...]
        let resp: Vec<Vec<f64>> = self.client.get(&url).send().await?.json().await?;
        
        let candles: Vec<Candle> = resp.iter().take(limit as usize).map(|c| {
            Candle {
                id: Uuid::new_v4(),
                symbol: symbol.to_string(),
                timeframe: timeframe.to_string(),
                open: Decimal::try_from(c[3]).unwrap_or(dec!(0)),
                high: Decimal::try_from(c[2]).unwrap_or(dec!(0)),
                low: Decimal::try_from(c[1]).unwrap_or(dec!(0)),
                close: Decimal::try_from(c[4]).unwrap_or(dec!(0)),
                volume: Decimal::try_from(c[5]).unwrap_or(dec!(0)),
                quote_volume: None,
                trades: None,
                taker_buy_volume: None,
                taker_sell_volume: None,
                open_time: DateTime::from_timestamp(c[0] as i64, 0).unwrap_or(Utc::now()),
                close_time: DateTime::from_timestamp(c[0] as i64 + granularity, 0).unwrap_or(Utc::now()),
                provider: "coinbase".to_string(),
                created_at: Utc::now(),
            }
        }).collect();
        
        Ok(candles)
    }
    
    async fn get_orderbook(&self, symbol: &str, depth: i32) -> Result<OrderBook> {
        let normalized = self.normalize_symbol(symbol);
        let level = if depth <= 50 { 2 } else { 3 };
        
        let url = format!("{}/products/{}/book?level={}", self.config.api_url, normalized, level);
        
        #[derive(Deserialize)]
        struct CoinbaseBook {
            bids: Vec<Vec<String>>,
            asks: Vec<Vec<String>>,
            sequence: i64,
        }
        
        let resp: CoinbaseBook = self.client.get(&url).send().await?.json().await?;
        
        let bids: Vec<OrderBookLevel> = resp.bids.iter().take(depth as usize).map(|b| {
            OrderBookLevel {
                price: b[0].parse().unwrap_or(dec!(0)),
                quantity: b[1].parse().unwrap_or(dec!(0)),
                orders: b.get(2).and_then(|n| n.parse().ok()),
            }
        }).collect();
        
        let asks: Vec<OrderBookLevel> = resp.asks.iter().take(depth as usize).map(|a| {
            OrderBookLevel {
                price: a[0].parse().unwrap_or(dec!(0)),
                quantity: a[1].parse().unwrap_or(dec!(0)),
                orders: a.get(2).and_then(|n| n.parse().ok()),
            }
        }).collect();
        
        Ok(OrderBook {
            symbol: symbol.to_string(),
            bids,
            asks,
            last_update_id: Some(resp.sequence),
            timestamp: Utc::now(),
            provider: "coinbase".to_string(),
        })
    }
    
    async fn get_ticker(&self, symbol: &str) -> Result<Ticker24h> {
        let normalized = self.normalize_symbol(symbol);
        let url = format!("{}/products/{}/stats", self.config.api_url, normalized);
        
        #[derive(Deserialize)]
        struct CoinbaseStats {
            open: String,
            high: String,
            low: String,
            last: String,
            volume: String,
            volume_30day: String,
        }
        
        let resp: CoinbaseStats = self.client.get(&url).send().await?.json().await?;
        
        let price: Decimal = resp.last.parse()?;
        let open: Decimal = resp.open.parse()?;
        let change = price - open;
        let change_pct = if open > dec!(0) { (change / open) * dec!(100) } else { dec!(0) };
        
        Ok(Ticker24h {
            symbol: symbol.to_string(),
            price,
            price_change: change,
            price_change_pct: change_pct,
            high_24h: resp.high.parse()?,
            low_24h: resp.low.parse()?,
            volume_24h: resp.volume.parse()?,
            quote_volume_24h: dec!(0),
            open_price: open,
            prev_close: None,
            weighted_avg_price: None,
            bid: None,
            ask: None,
            trades_24h: None,
            open_time: Utc::now() - chrono::Duration::hours(24),
            close_time: Utc::now(),
            provider: "coinbase".to_string(),
            updated_at: Utc::now(),
        })
    }
    
    async fn get_trades(&self, symbol: &str, limit: i32) -> Result<Vec<Trade>> {
        let normalized = self.normalize_symbol(symbol);
        let url = format!("{}/products/{}/trades?limit={}", self.config.api_url, normalized, limit);
        
        #[derive(Deserialize)]
        struct CoinbaseTrade {
            trade_id: i64,
            price: String,
            size: String,
            side: String,
            time: String,
        }
        
        let resp: Vec<CoinbaseTrade> = self.client.get(&url).send().await?.json().await?;
        
        let trades: Vec<Trade> = resp.iter().map(|t| {
            let side = if t.side == "buy" { TradeSide::Buy } else { TradeSide::Sell };
            let price: Decimal = t.price.parse().unwrap_or(dec!(0));
            let quantity: Decimal = t.size.parse().unwrap_or(dec!(0));
            
            Trade {
                id: Uuid::new_v4(),
                symbol: symbol.to_string(),
                trade_id: t.trade_id.to_string(),
                price,
                quantity,
                quote_quantity: price * quantity,
                side,
                is_maker: false,
                provider: "coinbase".to_string(),
                traded_at: t.time.parse().unwrap_or(Utc::now()),
                created_at: Utc::now(),
            }
        }).collect();
        
        Ok(trades)
    }
    
    fn supported_symbols(&self) -> Vec<String> {
        vec![
            "BTC/USD".to_string(), "ETH/USD".to_string(), "SOL/USD".to_string(),
        ]
    }
}

// ============================================================================
// CoinGecko Provider
// ============================================================================

use crate::config::CoingeckoProviderConfig;

pub struct CoinGeckoProvider {
    config: CoingeckoProviderConfig,
    client: Client,
    connected: bool,
}

impl CoinGeckoProvider {
    pub fn new(config: &CoingeckoProviderConfig, client: Client) -> Self {
        Self {
            config: config.clone(),
            client,
            connected: true,
        }
    }
    
    fn symbol_to_id(&self, symbol: &str) -> &str {
        match symbol.to_uppercase().split('/').next().unwrap_or(symbol) {
            "BTC" => "bitcoin",
            "ETH" => "ethereum",
            "SOL" => "solana",
            "BNB" => "binancecoin",
            "XRP" => "ripple",
            "ADA" => "cardano",
            _ => symbol,
        }
    }
}

#[async_trait]
impl DataProvider for CoinGeckoProvider {
    fn id(&self) -> &str { "coingecko" }
    fn name(&self) -> &str { "CoinGecko" }
    fn provider_type(&self) -> ProviderType { ProviderType::Aggregator }
    fn is_connected(&self) -> bool { self.connected }
    
    async fn connect(&mut self) -> Result<()> {
        self.connected = true;
        Ok(())
    }
    
    async fn disconnect(&mut self) -> Result<()> {
        self.connected = false;
        Ok(())
    }
    
    async fn get_price(&self, symbol: &str) -> Result<PriceTick> {
        let coin_id = self.symbol_to_id(symbol);
        let url = format!(
            "{}/simple/price?ids={}&vs_currencies=usd&include_24hr_change=true&include_24hr_vol=true",
            self.config.api_url, coin_id
        );
        
        let resp: HashMap<String, HashMap<String, f64>> = self.client.get(&url).send().await?.json().await?;
        
        let data = resp.get(coin_id).ok_or_else(|| anyhow::anyhow!("Price not found"))?;
        
        Ok(PriceTick {
            symbol: symbol.to_string(),
            price: Decimal::try_from(data.get("usd").copied().unwrap_or(0.0))?,
            bid: None,
            ask: None,
            volume_24h: data.get("usd_24h_vol").map(|v| Decimal::try_from(*v).ok()).flatten(),
            change_24h: None,
            change_24h_pct: data.get("usd_24h_change").map(|v| Decimal::try_from(*v).ok()).flatten(),
            provider: "coingecko".to_string(),
            timestamp: Utc::now(),
        })
    }
    
    async fn get_ohlcv(&self, _symbol: &str, _timeframe: Timeframe, _limit: i32) -> Result<Vec<Candle>> {
        // CoinGecko has limited OHLCV support in free tier
        bail!("OHLCV requires CoinGecko Pro API")
    }
    
    async fn get_orderbook(&self, _symbol: &str, _depth: i32) -> Result<OrderBook> {
        bail!("Order book not supported by CoinGecko")
    }
    
    async fn get_ticker(&self, symbol: &str) -> Result<Ticker24h> {
        let price = self.get_price(symbol).await?;
        
        Ok(Ticker24h {
            symbol: symbol.to_string(),
            price: price.price,
            price_change: dec!(0),
            price_change_pct: price.change_24h_pct.unwrap_or(dec!(0)),
            high_24h: price.price,
            low_24h: price.price,
            volume_24h: price.volume_24h.unwrap_or(dec!(0)),
            quote_volume_24h: dec!(0),
            open_price: price.price,
            prev_close: None,
            weighted_avg_price: None,
            bid: None,
            ask: None,
            trades_24h: None,
            open_time: Utc::now() - chrono::Duration::hours(24),
            close_time: Utc::now(),
            provider: "coingecko".to_string(),
            updated_at: Utc::now(),
        })
    }
    
    async fn get_trades(&self, _symbol: &str, _limit: i32) -> Result<Vec<Trade>> {
        bail!("Trades not supported by CoinGecko")
    }
    
    fn supported_symbols(&self) -> Vec<String> {
        vec![
            "BTC/USD".to_string(), "ETH/USD".to_string(), "SOL/USD".to_string(),
            "BNB/USD".to_string(), "XRP/USD".to_string(), "ADA/USD".to_string(),
        ]
    }
}
