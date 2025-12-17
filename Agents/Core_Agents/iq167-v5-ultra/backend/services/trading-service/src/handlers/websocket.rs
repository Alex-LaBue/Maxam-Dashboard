//! WebSocket Handler - Real-time order/position updates

use axum::{
    extract::{
        ws::{Message, WebSocket, WebSocketUpgrade},
        State,
    },
    response::Response,
};
use futures_util::{SinkExt, StreamExt};
use serde::{Deserialize, Serialize};
use tracing::{info, warn, error};
use uuid::Uuid;

use crate::AppState;

/// WebSocket message types
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "type", content = "data")]
pub enum WsMessage {
    // Client -> Server
    Subscribe { channels: Vec<String> },
    Unsubscribe { channels: Vec<String> },
    Ping { timestamp: i64 },
    
    // Server -> Client
    Pong { timestamp: i64 },
    Subscribed { channels: Vec<String> },
    Unsubscribed { channels: Vec<String> },
    OrderUpdate(serde_json::Value),
    FillUpdate(serde_json::Value),
    PositionUpdate(serde_json::Value),
    Error { code: String, message: String },
}

/// WebSocket upgrade handler
pub async fn ws_handler(
    ws: WebSocketUpgrade,
    State(state): State<AppState>,
) -> Response {
    ws.on_upgrade(move |socket| handle_socket(socket, state))
}

/// Handle individual WebSocket connection
async fn handle_socket(socket: WebSocket, state: AppState) {
    let conn_id = Uuid::new_v4();
    info!(conn_id = %conn_id, "New WebSocket connection");
    
    let (mut sender, mut receiver) = socket.split();
    
    // Register connection with WebSocket manager
    let mut rx = state.ws_manager.subscribe(conn_id).await;
    
    // Spawn task to forward messages from channel to WebSocket
    let send_task = tokio::spawn(async move {
        while let Ok(msg) = rx.recv().await {
            let json = match serde_json::to_string(&msg) {
                Ok(j) => j,
                Err(e) => {
                    error!(error = %e, "Failed to serialize WebSocket message");
                    continue;
                }
            };
            
            if sender.send(Message::Text(json)).await.is_err() {
                break;
            }
        }
    });
    
    // Handle incoming messages
    let ws_manager = state.ws_manager.clone();
    let recv_task = tokio::spawn(async move {
        while let Some(Ok(msg)) = receiver.next().await {
            match msg {
                Message::Text(text) => {
                    match serde_json::from_str::<WsMessage>(&text) {
                        Ok(ws_msg) => {
                            handle_client_message(conn_id, ws_msg, &ws_manager).await;
                        }
                        Err(e) => {
                            warn!(conn_id = %conn_id, error = %e, "Invalid WebSocket message");
                        }
                    }
                }
                Message::Binary(_) => {
                    // Binary messages not supported
                    warn!(conn_id = %conn_id, "Binary WebSocket messages not supported");
                }
                Message::Ping(data) => {
                    // Handled automatically by axum
                    let _ = data;
                }
                Message::Pong(_) => {
                    // Heartbeat response
                }
                Message::Close(_) => {
                    info!(conn_id = %conn_id, "WebSocket connection closed by client");
                    break;
                }
            }
        }
    });
    
    // Wait for either task to complete
    tokio::select! {
        _ = send_task => {}
        _ = recv_task => {}
    }
    
    // Unregister connection
    state.ws_manager.unsubscribe(conn_id).await;
    info!(conn_id = %conn_id, "WebSocket connection terminated");
}

/// Handle messages from client
async fn handle_client_message(
    conn_id: Uuid,
    msg: WsMessage,
    ws_manager: &crate::websocket::WebSocketManager,
) {
    match msg {
        WsMessage::Subscribe { channels } => {
            info!(conn_id = %conn_id, channels = ?channels, "Subscribe request");
            for channel in &channels {
                ws_manager.add_subscription(conn_id, channel).await;
            }
            ws_manager.send_to(conn_id, WsMessage::Subscribed { channels }).await;
        }
        WsMessage::Unsubscribe { channels } => {
            info!(conn_id = %conn_id, channels = ?channels, "Unsubscribe request");
            for channel in &channels {
                ws_manager.remove_subscription(conn_id, channel).await;
            }
            ws_manager.send_to(conn_id, WsMessage::Unsubscribed { channels }).await;
        }
        WsMessage::Ping { timestamp } => {
            ws_manager.send_to(conn_id, WsMessage::Pong { timestamp }).await;
        }
        _ => {
            // Client shouldn't send server-side message types
            warn!(conn_id = %conn_id, "Unexpected message type from client");
        }
    }
}
