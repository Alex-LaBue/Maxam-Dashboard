//! Services Module
//!
//! Business logic for market data operations

use anyhow::{Result, bail};
use chrono::{DateTime, Utc};
use rust_decimal::Decimal;
use rust_decimal_macros::dec;
use std::collections::HashMap;
use std::sync::Arc;
use tracing::{info, warn, error};
use uuid::Uuid;

use crate::db::Database;
use crate::domain::*;
use crate::models::*;
use crate::providers::ProviderManager;
use crate::websocket::WebSocketManager;

// ============================================================================
// Price Service
// ============================================================================

/// Service for real-time and historical price data
pub struct PriceService {
    db: Database,
    provider_manager: Arc<ProviderManager>,
    ws_manager: Arc<WebSocketManager>,
}

impl PriceService {
    pub fn new(
        db: Database,
        provider_manager: Arc<ProviderManager>,
        ws_manager: Arc<WebSocketManager>,
    ) -> Self {
        Self { db, provider_manager, ws_manager }
    }
    
    /// Get current price for a symbol
    pub async fn get_price(&self, symbol: &str, provider: Option<&str>) -> Result<PriceResponse> {
        // Check cache first
        if let Ok(Some(cached)) = self.db.get_cached_price(symbol).await {
            return Ok(self.tick_to_response(cached));
        }
        
        // Fetch from provider
        let price = self.provider_manager.get_price(symbol, provider).await?;
        
        // Cache the result
        let _ = self.db.cache_price(symbol, &price, 5).await;
        
        Ok(self.tick_to_response(price))
    }
    
    /// Get prices for multiple symbols
    pub async fn get_batch_prices(
        &self,
        symbols: &[String],
        provider: Option<&str>,
    ) -> Result<BatchPriceResponse> {
        let mut prices = HashMap::new();
        let mut missing = Vec::new();
        
        for symbol in symbols {
            match self.get_price(symbol, provider).await {
                Ok(price) => {
                    prices.insert(symbol.clone(), price);
                }
                Err(_) => {
                    missing.push(symbol.clone());
                }
            }
        }
        
        Ok(BatchPriceResponse {
            prices,
            missing,
            timestamp: Utc::now(),
        })
    }
    
    /// Get price history
    pub async fn get_price_history(
        &self,
        symbol: &str,
        from: Option<DateTime<Utc>>,
        to: Option<DateTime<Utc>>,
        limit: i32,
    ) -> Result<PriceHistoryResponse> {
        let prices = self.db.get_price_history(symbol, from, to, limit).await?;
        
        let price_points: Vec<PricePointResponse> = prices.iter().map(|p| PricePointResponse {
            price: p.price,
            volume: p.volume,
            timestamp: p.timestamp,
        }).collect();
        
        let from_time = prices.last().map(|p| p.timestamp).unwrap_or(Utc::now());
        let to_time = prices.first().map(|p| p.timestamp).unwrap_or(Utc::now());
        
        Ok(PriceHistoryResponse {
            symbol: symbol.to_string(),
            prices: price_points,
            count: prices.len(),
            from: from_time,
            to: to_time,
        })
    }
    
    /// List all available prices
    pub async fn list_prices(&self) -> Result<PriceListResponse> {
        let prices = self.provider_manager.get_all_prices().await?;
        
        let responses: Vec<PriceResponse> = prices.into_iter()
            .map(|p| self.tick_to_response(p))
            .collect();
        
        Ok(PriceListResponse {
            count: responses.len(),
            prices: responses,
            timestamp: Utc::now(),
        })
    }
    
    /// Convert PriceTick to PriceResponse
    fn tick_to_response(&self, tick: PriceTick) -> PriceResponse {
        PriceResponse {
            symbol: tick.symbol,
            price: tick.price,
            bid: tick.bid,
            ask: tick.ask,
            volume_24h: tick.volume_24h,
            change_24h: tick.change_24h,
            change_24h_pct: tick.change_24h_pct,
            market_cap: None, // Would need separate lookup
            provider: tick.provider,
            timestamp: tick.timestamp,
        }
    }
}

// ============================================================================
// OHLCV Service
// ============================================================================

/// Service for OHLCV/candlestick data
pub struct OhlcvService {
    db: Database,
    provider_manager: Arc<ProviderManager>,
}

impl OhlcvService {
    pub fn new(db: Database, provider_manager: Arc<ProviderManager>) -> Self {
        Self { db, provider_manager }
    }
    
    /// Get OHLCV candles
    pub async fn get_ohlcv(
        &self,
        symbol: &str,
        timeframe: &str,
        from: Option<DateTime<Utc>>,
        to: Option<DateTime<Utc>>,
        limit: i32,
        provider: Option<&str>,
    ) -> Result<OhlcvResponse> {
        // Try to get from database first
        let mut candles = self.db.get_ohlcv(symbol, timeframe, from, to, limit).await?;
        
        // If not enough data, fetch from provider
        if candles.is_empty() {
            let tf = Timeframe::from_str(timeframe)
                .ok_or_else(|| anyhow::anyhow!("Invalid timeframe: {}", timeframe))?;
            
            candles = self.provider_manager.get_ohlcv(symbol, tf, from, to, limit, provider).await?;
            
            // Save to database
            for candle in &candles {
                let _ = self.db.save_candle(candle).await;
            }
        }
        
        let candle_responses: Vec<CandleResponse> = candles.into_iter()
            .map(|c| self.candle_to_response(c))
            .collect();
        
        Ok(OhlcvResponse {
            symbol: symbol.to_string(),
            timeframe: timeframe.to_string(),
            count: candle_responses.len(),
            candles: candle_responses,
        })
    }
    
    /// Get latest candle
    pub async fn get_latest_candle(&self, symbol: &str, timeframe: &str) -> Result<Option<CandleResponse>> {
        let candle = self.db.get_latest_candle(symbol, timeframe).await?;
        Ok(candle.map(|c| self.candle_to_response(c)))
    }
    
    /// Get batch OHLCV for multiple symbols
    pub async fn get_batch_ohlcv(
        &self,
        symbols: &[String],
        timeframe: &str,
        from: Option<DateTime<Utc>>,
        to: Option<DateTime<Utc>>,
        limit: i32,
    ) -> Result<BatchOhlcvResponse> {
        let mut data = HashMap::new();
        let mut missing = Vec::new();
        
        for symbol in symbols {
            match self.get_ohlcv(symbol, timeframe, from, to, limit, None).await {
                Ok(ohlcv) => {
                    data.insert(symbol.clone(), ohlcv);
                }
                Err(_) => {
                    missing.push(symbol.clone());
                }
            }
        }
        
        Ok(BatchOhlcvResponse { data, missing })
    }
    
    /// Convert Candle to CandleResponse
    fn candle_to_response(&self, candle: Candle) -> CandleResponse {
        CandleResponse {
            symbol: candle.symbol,
            timeframe: candle.timeframe,
            open: candle.open,
            high: candle.high,
            low: candle.low,
            close: candle.close,
            volume: candle.volume,
            quote_volume: candle.quote_volume,
            trades: candle.trades,
            open_time: candle.open_time,
            close_time: candle.close_time,
        }
    }
}

// ============================================================================
// Order Book Service
// ============================================================================

/// Service for order book data
pub struct OrderBookService {
    db: Database,
    provider_manager: Arc<ProviderManager>,
    ws_manager: Arc<WebSocketManager>,
}

impl OrderBookService {
    pub fn new(
        db: Database,
        provider_manager: Arc<ProviderManager>,
        ws_manager: Arc<WebSocketManager>,
    ) -> Self {
        Self { db, provider_manager, ws_manager }
    }
    
    /// Get order book
    pub async fn get_orderbook(
        &self,
        symbol: &str,
        depth: i32,
        provider: Option<&str>,
    ) -> Result<OrderBookResponse> {
        // Check cache first
        if let Ok(Some(cached)) = self.db.get_cached_orderbook(symbol).await {
            return Ok(self.orderbook_to_response(cached, depth));
        }
        
        // Fetch from provider
        let orderbook = self.provider_manager.get_orderbook(symbol, depth, provider).await?;
        
        // Cache the result
        let _ = self.db.cache_orderbook(symbol, &orderbook, 2).await;
        
        Ok(self.orderbook_to_response(orderbook, depth))
    }
    
    /// Get order book depth summary
    pub async fn get_depth(&self, symbol: &str, levels: i32) -> Result<DepthResponse> {
        let ob = self.provider_manager.get_orderbook(symbol, levels, None).await?;
        
        let bid_depth = ob.total_bid_depth();
        let ask_depth = ob.total_ask_depth();
        let mid_price = ob.mid_price().unwrap_or(dec!(0));
        
        let bid_depth_usd = bid_depth * mid_price;
        let ask_depth_usd = ask_depth * mid_price;
        
        let total = bid_depth + ask_depth;
        let imbalance = if total > dec!(0) {
            (bid_depth - ask_depth) / total
        } else {
            dec!(0)
        };
        
        Ok(DepthResponse {
            symbol: symbol.to_string(),
            bid_depth,
            ask_depth,
            bid_depth_usd,
            ask_depth_usd,
            imbalance,
            levels,
            timestamp: Utc::now(),
        })
    }
    
    /// Get spread
    pub async fn get_spread(&self, symbol: &str) -> Result<SpreadResponse> {
        let ob = self.provider_manager.get_orderbook(symbol, 1, None).await?;
        
        let bid = ob.best_bid().ok_or_else(|| anyhow::anyhow!("No bid"))?;
        let ask = ob.best_ask().ok_or_else(|| anyhow::anyhow!("No ask"))?;
        let spread = ask - bid;
        let mid_price = (bid + ask) / dec!(2);
        let spread_bps = if bid > dec!(0) {
            (spread / bid) * dec!(10000)
        } else {
            dec!(0)
        };
        
        Ok(SpreadResponse {
            symbol: symbol.to_string(),
            bid,
            ask,
            spread,
            spread_bps,
            mid_price,
            timestamp: Utc::now(),
        })
    }
    
    /// Convert OrderBook to OrderBookResponse
    fn orderbook_to_response(&self, ob: OrderBook, depth: i32) -> OrderBookResponse {
        let bids: Vec<OrderBookLevelResponse> = ob.bids.iter()
            .take(depth as usize)
            .map(|l| OrderBookLevelResponse {
                price: l.price,
                quantity: l.quantity,
                total: l.price * l.quantity,
            })
            .collect();
        
        let asks: Vec<OrderBookLevelResponse> = ob.asks.iter()
            .take(depth as usize)
            .map(|l| OrderBookLevelResponse {
                price: l.price,
                quantity: l.quantity,
                total: l.price * l.quantity,
            })
            .collect();
        
        let spread = ob.best_ask().and_then(|ask| {
            ob.best_bid().map(|bid| ask - bid)
        });
        
        let spread_pct = spread.and_then(|s| {
            ob.best_bid().filter(|b| *b > dec!(0)).map(|bid| (s / bid) * dec!(100))
        });
        
        OrderBookResponse {
            symbol: ob.symbol,
            bids,
            asks,
            spread,
            spread_pct,
            mid_price: ob.mid_price(),
            timestamp: ob.timestamp,
            provider: ob.provider,
        }
    }
}

// ============================================================================
// Trade Service
// ============================================================================

/// Service for trade data
pub struct TradeService {
    db: Database,
    provider_manager: Arc<ProviderManager>,
}

impl TradeService {
    pub fn new(db: Database, provider_manager: Arc<ProviderManager>) -> Self {
        Self { db, provider_manager }
    }
    
    /// Get trades
    pub async fn get_trades(
        &self,
        symbol: &str,
        from: Option<DateTime<Utc>>,
        to: Option<DateTime<Utc>>,
        limit: i32,
    ) -> Result<TradeListResponse> {
        let trades = self.db.get_trades(symbol, from, to, limit).await?;
        
        let responses: Vec<TradeResponse> = trades.into_iter()
            .map(|t| TradeResponse {
                id: t.trade_id,
                symbol: t.symbol,
                price: t.price,
                quantity: t.quantity,
                quote_quantity: t.quote_quantity,
                side: format!("{:?}", t.side).to_lowercase(),
                is_maker: t.is_maker,
                traded_at: t.traded_at,
            })
            .collect();
        
        Ok(TradeListResponse {
            symbol: symbol.to_string(),
            trades: responses,
            count: responses.len(),
        })
    }
    
    /// Get recent trades (last 100)
    pub async fn get_recent_trades(&self, symbol: &str, limit: i32) -> Result<TradeListResponse> {
        let from = Utc::now() - chrono::Duration::hours(24);
        self.get_trades(symbol, Some(from), None, limit).await
    }
}

// ============================================================================
// Ticker Service
// ============================================================================

/// Service for ticker data
pub struct TickerService {
    db: Database,
    provider_manager: Arc<ProviderManager>,
}

impl TickerService {
    pub fn new(db: Database, provider_manager: Arc<ProviderManager>) -> Self {
        Self { db, provider_manager }
    }
    
    /// Get ticker for a symbol
    pub async fn get_ticker(&self, symbol: &str) -> Result<TickerResponse> {
        // Check cache
        if let Ok(Some(cached)) = self.db.get_cached_ticker(symbol).await {
            return Ok(self.ticker_to_response(cached));
        }
        
        // Fetch from provider
        let ticker = self.provider_manager.get_ticker(symbol).await?;
        
        // Cache
        let _ = self.db.cache_ticker(symbol, &ticker, 10).await;
        
        Ok(self.ticker_to_response(ticker))
    }
    
    /// List all tickers
    pub async fn list_tickers(&self) -> Result<TickerListResponse> {
        let tickers = self.provider_manager.get_all_tickers().await?;
        
        let responses: Vec<TickerResponse> = tickers.into_iter()
            .map(|t| self.ticker_to_response(t))
            .collect();
        
        Ok(TickerListResponse {
            count: responses.len(),
            tickers: responses,
        })
    }
    
    fn ticker_to_response(&self, ticker: Ticker24h) -> TickerResponse {
        TickerResponse {
            symbol: ticker.symbol,
            price: ticker.price,
            price_change: ticker.price_change,
            price_change_pct: ticker.price_change_pct,
            high_24h: ticker.high_24h,
            low_24h: ticker.low_24h,
            volume_24h: ticker.volume_24h,
            quote_volume_24h: ticker.quote_volume_24h,
            open_price: ticker.open_price,
            bid: ticker.bid,
            ask: ticker.ask,
            trades_24h: ticker.trades_24h,
            updated_at: ticker.updated_at,
        }
    }
}

// ============================================================================
// Indicator Service
// ============================================================================

/// Service for technical indicators
pub struct IndicatorService {
    db: Database,
    ohlcv_service: Arc<OhlcvService>,
}

impl IndicatorService {
    pub fn new(db: Database, ohlcv_service: Arc<OhlcvService>) -> Self {
        Self { db, ohlcv_service }
    }
    
    /// Calculate SMA
    pub async fn get_sma(&self, symbol: &str, period: i32, timeframe: &str, limit: i32) -> Result<SmaResponse> {
        let ohlcv = self.ohlcv_service.get_ohlcv(symbol, timeframe, None, None, period + limit, None).await?;
        
        let closes: Vec<f64> = ohlcv.candles.iter()
            .map(|c| c.close.to_string().parse().unwrap_or(0.0))
            .collect();
        
        let mut values = Vec::new();
        for i in (period as usize - 1)..closes.len().min(limit as usize + period as usize - 1) {
            let sum: f64 = closes[i - period as usize + 1..=i].iter().sum();
            let sma = Decimal::try_from(sum / period as f64).unwrap_or(dec!(0));
            
            values.push(IndicatorValueResponse {
                value: sma,
                timestamp: ohlcv.candles.get(i).map(|c| c.close_time).unwrap_or(Utc::now()),
            });
        }
        
        Ok(SmaResponse {
            symbol: symbol.to_string(),
            period,
            values,
        })
    }
    
    /// Calculate EMA
    pub async fn get_ema(&self, symbol: &str, period: i32, timeframe: &str, limit: i32) -> Result<EmaResponse> {
        let ohlcv = self.ohlcv_service.get_ohlcv(symbol, timeframe, None, None, period * 2 + limit, None).await?;
        
        let closes: Vec<f64> = ohlcv.candles.iter()
            .rev()
            .map(|c| c.close.to_string().parse().unwrap_or(0.0))
            .collect();
        
        if closes.len() < period as usize {
            bail!("Not enough data for EMA calculation");
        }
        
        let multiplier = 2.0 / (period as f64 + 1.0);
        
        // Initial SMA
        let initial_sma: f64 = closes[0..period as usize].iter().sum::<f64>() / period as f64;
        
        let mut ema = initial_sma;
        let mut values = Vec::new();
        
        for (i, close) in closes.iter().enumerate().skip(period as usize - 1) {
            ema = (close - ema) * multiplier + ema;
            
            if i >= closes.len() - limit as usize {
                values.push(IndicatorValueResponse {
                    value: Decimal::try_from(ema).unwrap_or(dec!(0)),
                    timestamp: ohlcv.candles.get(closes.len() - 1 - i).map(|c| c.close_time).unwrap_or(Utc::now()),
                });
            }
        }
        
        values.reverse();
        
        Ok(EmaResponse {
            symbol: symbol.to_string(),
            period,
            values,
        })
    }
    
    /// Calculate RSI
    pub async fn get_rsi(&self, symbol: &str, period: i32, timeframe: &str, limit: i32) -> Result<RsiResponse> {
        let ohlcv = self.ohlcv_service.get_ohlcv(symbol, timeframe, None, None, period * 2 + limit, None).await?;
        
        let closes: Vec<f64> = ohlcv.candles.iter()
            .rev()
            .map(|c| c.close.to_string().parse().unwrap_or(0.0))
            .collect();
        
        if closes.len() < period as usize + 1 {
            bail!("Not enough data for RSI calculation");
        }
        
        let mut gains = Vec::new();
        let mut losses = Vec::new();
        
        for i in 1..closes.len() {
            let change = closes[i] - closes[i - 1];
            if change > 0.0 {
                gains.push(change);
                losses.push(0.0);
            } else {
                gains.push(0.0);
                losses.push(-change);
            }
        }
        
        let mut values = Vec::new();
        let mut avg_gain: f64 = gains[0..period as usize].iter().sum::<f64>() / period as f64;
        let mut avg_loss: f64 = losses[0..period as usize].iter().sum::<f64>() / period as f64;
        
        for i in period as usize..gains.len() {
            avg_gain = (avg_gain * (period - 1) as f64 + gains[i]) / period as f64;
            avg_loss = (avg_loss * (period - 1) as f64 + losses[i]) / period as f64;
            
            let rs = if avg_loss > 0.0 { avg_gain / avg_loss } else { 100.0 };
            let rsi = 100.0 - (100.0 / (1.0 + rs));
            
            if i >= gains.len() - limit as usize {
                let rsi_value = Decimal::try_from(rsi).unwrap_or(dec!(50));
                values.push(RsiValueResponse {
                    value: rsi_value,
                    overbought: rsi_value > dec!(70),
                    oversold: rsi_value < dec!(30),
                    timestamp: ohlcv.candles.get(gains.len() - i).map(|c| c.close_time).unwrap_or(Utc::now()),
                });
            }
        }
        
        values.reverse();
        
        Ok(RsiResponse {
            symbol: symbol.to_string(),
            period,
            values,
        })
    }
}
