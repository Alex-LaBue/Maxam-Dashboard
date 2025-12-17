//! WebSocket Manager
//!
//! Manages WebSocket connections, subscriptions, and broadcasting

use anyhow::Result;
use dashmap::DashMap;
use std::collections::HashSet;
use std::sync::Arc;
use tokio::sync::broadcast;
use tracing::{error, info};
use uuid::Uuid;

use crate::domain::{WsEvent, PriceTick, Candle, OrderBook, Trade, Ticker24h};

/// WebSocket connection state
struct Connection {
    tx: broadcast::Sender<WsEvent>,
    subscriptions: HashSet<String>,
}

/// WebSocket manager for handling connections and broadcasting
pub struct WebSocketManager {
    connections: DashMap<Uuid, Connection>,
    broadcast_tx: broadcast::Sender<WsEvent>,
}

impl WebSocketManager {
    /// Create new WebSocket manager
    pub fn new() -> Self {
        let (broadcast_tx, _) = broadcast::channel(10000);
        
        Self {
            connections: DashMap::new(),
            broadcast_tx,
        }
    }
    
    /// Run background tasks
    pub async fn run(&self) {
        info!("WebSocket manager started");
        
        // Background heartbeat task
        let mut interval = tokio::time::interval(std::time::Duration::from_secs(30));
        
        loop {
            interval.tick().await;
            
            // Send heartbeat to all connections
            let heartbeat = WsEvent::Ping {
                timestamp: chrono::Utc::now().timestamp_millis(),
            };
            
            let _ = self.broadcast_tx.send(heartbeat);
        }
    }
    
    /// Subscribe a new connection
    pub async fn subscribe(&self, connection_id: Uuid) -> broadcast::Receiver<WsEvent> {
        let (tx, rx) = broadcast::channel(1000);
        
        self.connections.insert(connection_id, Connection {
            tx,
            subscriptions: HashSet::new(),
        });
        
        info!(connection_id = %connection_id, "Connection subscribed");
        rx
    }
    
    /// Unsubscribe a connection
    pub async fn unsubscribe(&self, connection_id: Uuid) {
        self.connections.remove(&connection_id);
        info!(connection_id = %connection_id, "Connection unsubscribed");
    }
    
    /// Add channel subscription for a connection
    pub async fn add_subscription(&self, connection_id: Uuid, channel: &str) {
        if let Some(mut conn) = self.connections.get_mut(&connection_id) {
            conn.subscriptions.insert(channel.to_string());
        }
    }
    
    /// Remove channel subscription for a connection
    pub async fn remove_subscription(&self, connection_id: Uuid, channel: &str) {
        if let Some(mut conn) = self.connections.get_mut(&connection_id) {
            conn.subscriptions.remove(channel);
        }
    }
    
    /// Send event to specific connection
    pub async fn send_to(&self, connection_id: Uuid, event: WsEvent) -> Result<()> {
        if let Some(conn) = self.connections.get(&connection_id) {
            let _ = conn.tx.send(event);
        }
        Ok(())
    }
    
    /// Broadcast price update
    pub async fn broadcast_price(&self, price: PriceTick) {
        let channel = format!("price:{}", price.symbol);
        let event = WsEvent::PriceUpdate(price);
        self.broadcast_to_channel(&channel, event).await;
    }
    
    /// Broadcast candle update
    pub async fn broadcast_candle(&self, candle: Candle) {
        let channel = format!("ohlcv:{}:{}", candle.symbol, candle.timeframe);
        let event = WsEvent::CandleUpdate(candle);
        self.broadcast_to_channel(&channel, event).await;
    }
    
    /// Broadcast order book update
    pub async fn broadcast_orderbook(&self, orderbook: OrderBook) {
        let channel = format!("orderbook:{}", orderbook.symbol);
        let event = WsEvent::OrderBookUpdate(orderbook);
        self.broadcast_to_channel(&channel, event).await;
    }
    
    /// Broadcast trade update
    pub async fn broadcast_trade(&self, trade: Trade) {
        let channel = format!("trades:{}", trade.symbol);
        let event = WsEvent::TradeUpdate(trade);
        self.broadcast_to_channel(&channel, event).await;
    }
    
    /// Broadcast ticker update
    pub async fn broadcast_ticker(&self, ticker: Ticker24h) {
        let channel = format!("ticker:{}", ticker.symbol);
        let event = WsEvent::TickerUpdate(ticker);
        self.broadcast_to_channel(&channel, event).await;
    }
    
    /// Broadcast to all connections subscribed to a channel
    async fn broadcast_to_channel(&self, channel: &str, event: WsEvent) {
        for conn in self.connections.iter() {
            if conn.subscriptions.contains(channel) {
                let _ = conn.tx.send(event.clone());
            }
        }
    }
    
    /// Broadcast to all connections
    pub async fn broadcast_all(&self, event: WsEvent) {
        let _ = self.broadcast_tx.send(event);
    }
    
    /// Get current connection count
    pub fn connection_count(&self) -> usize {
        self.connections.len()
    }
    
    /// Get subscriptions for a connection
    pub fn get_subscriptions(&self, connection_id: Uuid) -> Vec<String> {
        self.connections
            .get(&connection_id)
            .map(|c| c.subscriptions.iter().cloned().collect())
            .unwrap_or_default()
    }
}

impl Default for WebSocketManager {
    fn default() -> Self {
        Self::new()
    }
}
