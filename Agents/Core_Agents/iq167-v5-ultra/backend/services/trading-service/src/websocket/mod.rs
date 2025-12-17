//! WebSocket Manager - Handles real-time connections and message broadcasting
//!
//! Manages WebSocket connections, subscriptions, and event broadcasting.

use std::collections::{HashMap, HashSet};
use std::sync::Arc;
use tokio::sync::{broadcast, RwLock};
use tracing::{info, warn};
use uuid::Uuid;

use crate::domain::{OrderEvent, FillEvent, PositionEvent};
use crate::handlers::websocket::WsMessage;

const BROADCAST_CAPACITY: usize = 1000;

/// WebSocket connection state
struct Connection {
    subscriptions: HashSet<String>,
}

/// WebSocket Manager for handling real-time connections
pub struct WebSocketManager {
    /// All active connections
    connections: RwLock<HashMap<Uuid, Connection>>,
    /// Broadcast channel for all events
    broadcast_tx: broadcast::Sender<WsMessage>,
}

impl WebSocketManager {
    /// Create a new WebSocket manager
    pub fn new() -> Self {
        let (broadcast_tx, _) = broadcast::channel(BROADCAST_CAPACITY);
        
        Self {
            connections: RwLock::new(HashMap::new()),
            broadcast_tx,
        }
    }
    
    /// Subscribe a new connection
    pub async fn subscribe(&self, conn_id: Uuid) -> broadcast::Receiver<WsMessage> {
        let mut connections = self.connections.write().await;
        connections.insert(conn_id, Connection {
            subscriptions: HashSet::new(),
        });
        
        info!(conn_id = %conn_id, "WebSocket connection subscribed");
        self.broadcast_tx.subscribe()
    }
    
    /// Unsubscribe a connection
    pub async fn unsubscribe(&self, conn_id: Uuid) {
        let mut connections = self.connections.write().await;
        connections.remove(&conn_id);
        
        info!(conn_id = %conn_id, "WebSocket connection unsubscribed");
    }
    
    /// Add a channel subscription for a connection
    pub async fn add_subscription(&self, conn_id: Uuid, channel: &str) {
        let mut connections = self.connections.write().await;
        if let Some(conn) = connections.get_mut(&conn_id) {
            conn.subscriptions.insert(channel.to_string());
            info!(conn_id = %conn_id, channel = %channel, "Added subscription");
        }
    }
    
    /// Remove a channel subscription for a connection
    pub async fn remove_subscription(&self, conn_id: Uuid, channel: &str) {
        let mut connections = self.connections.write().await;
        if let Some(conn) = connections.get_mut(&conn_id) {
            conn.subscriptions.remove(channel);
            info!(conn_id = %conn_id, channel = %channel, "Removed subscription");
        }
    }
    
    /// Send message to a specific connection
    pub async fn send_to(&self, conn_id: Uuid, msg: WsMessage) {
        // For targeted messages, we still use broadcast but the handler
        // should filter based on connection ID
        let _ = self.broadcast_tx.send(msg);
    }
    
    /// Broadcast order event to all subscribers
    pub async fn broadcast_order_event(&self, event: &OrderEvent, event_type: &str) {
        let channel = format!("orders:{}", event.fund_id);
        let msg = WsMessage::OrderUpdate(serde_json::json!({
            "event_type": event_type,
            "order_id": event.order_id,
            "fund_id": event.fund_id,
            "symbol": event.symbol,
            "side": event.side,
            "status": event.status,
            "quantity": event.quantity,
            "filled_quantity": event.filled_quantity,
            "price": event.price,
            "avg_fill_price": event.avg_fill_price,
            "timestamp": event.timestamp,
        }));
        
        let _ = self.broadcast_tx.send(msg);
    }
    
    /// Broadcast fill event to all subscribers
    pub async fn broadcast_fill_event(&self, event: &FillEvent) {
        let msg = WsMessage::FillUpdate(serde_json::json!({
            "fill_id": event.fill_id,
            "order_id": event.order_id,
            "fund_id": event.fund_id,
            "symbol": event.symbol,
            "side": event.side,
            "quantity": event.quantity,
            "price": event.price,
            "fee": event.fee,
            "venue_id": event.venue_id,
            "timestamp": event.timestamp,
        }));
        
        let _ = self.broadcast_tx.send(msg);
    }
    
    /// Broadcast position event to all subscribers
    pub async fn broadcast_position_event(&self, event: &PositionEvent, event_type: &str) {
        let msg = WsMessage::PositionUpdate(serde_json::json!({
            "event_type": event_type,
            "position_id": event.position_id,
            "fund_id": event.fund_id,
            "symbol": event.symbol,
            "side": event.side,
            "quantity": event.quantity,
            "avg_entry_price": event.avg_entry_price,
            "current_price": event.current_price,
            "unrealized_pnl": event.unrealized_pnl,
            "timestamp": event.timestamp,
        }));
        
        let _ = self.broadcast_tx.send(msg);
    }
    
    /// Get number of active connections
    pub async fn connection_count(&self) -> usize {
        self.connections.read().await.len()
    }
    
    /// Run the WebSocket manager event loop
    pub async fn run(&self) {
        // The manager doesn't need a dedicated event loop since we use
        // broadcast channels. This method can be used for periodic tasks
        // like heartbeat checks or cleanup.
        
        let mut interval = tokio::time::interval(tokio::time::Duration::from_secs(30));
        
        loop {
            interval.tick().await;
            
            // Log connection stats
            let count = self.connection_count().await;
            if count > 0 {
                info!(connections = count, "WebSocket connection stats");
            }
        }
    }
}

impl Default for WebSocketManager {
    fn default() -> Self {
        Self::new()
    }
}
