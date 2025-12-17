//! WebSocket Handler

use axum::{
    extract::{
        ws::{Message, WebSocket, WebSocketUpgrade},
        State,
    },
    response::IntoResponse,
};
use futures_util::{SinkExt, StreamExt};
use tracing::{error, info, instrument};
use uuid::Uuid;

use crate::domain::WsEvent;
use crate::AppState;

/// WebSocket upgrade handler
#[instrument(skip(state, ws))]
pub async fn ws_handler(
    State(state): State<AppState>,
    ws: WebSocketUpgrade,
) -> impl IntoResponse {
    ws.on_upgrade(move |socket| handle_socket(socket, state))
}

/// Handle WebSocket connection
async fn handle_socket(socket: WebSocket, state: AppState) {
    let connection_id = Uuid::new_v4();
    info!(connection_id = %connection_id, "WebSocket connection established");
    
    // Split socket into sender and receiver
    let (mut sender, mut receiver) = socket.split();
    
    // Register connection with WebSocket manager
    let mut rx = state.ws_manager.subscribe(connection_id).await;
    
    // Spawn task to forward messages from broadcast to this client
    let send_task = tokio::spawn(async move {
        while let Ok(event) = rx.recv().await {
            let msg = match serde_json::to_string(&event) {
                Ok(json) => Message::Text(json),
                Err(e) => {
                    error!(error = %e, "Failed to serialize WebSocket event");
                    continue;
                }
            };
            
            if sender.send(msg).await.is_err() {
                break;
            }
        }
    });
    
    // Handle incoming messages from client
    let ws_manager = state.ws_manager.clone();
    let conn_id = connection_id;
    
    let recv_task = tokio::spawn(async move {
        while let Some(result) = receiver.next().await {
            match result {
                Ok(Message::Text(text)) => {
                    if let Err(e) = handle_client_message(&ws_manager, conn_id, &text).await {
                        error!(error = %e, "Error handling client message");
                    }
                }
                Ok(Message::Ping(data)) => {
                    // Pong is handled automatically by axum
                    info!(connection_id = %conn_id, "Received ping");
                }
                Ok(Message::Close(_)) => {
                    info!(connection_id = %conn_id, "Client closed connection");
                    break;
                }
                Err(e) => {
                    error!(error = %e, connection_id = %conn_id, "WebSocket error");
                    break;
                }
                _ => {}
            }
        }
    });
    
    // Wait for either task to complete
    tokio::select! {
        _ = send_task => {}
        _ = recv_task => {}
    }
    
    // Cleanup
    state.ws_manager.unsubscribe(connection_id).await;
    info!(connection_id = %connection_id, "WebSocket connection closed");
}

/// Handle incoming message from client
async fn handle_client_message(
    ws_manager: &crate::websocket::WebSocketManager,
    connection_id: Uuid,
    text: &str,
) -> anyhow::Result<()> {
    let event: WsEvent = serde_json::from_str(text)?;
    
    match event {
        WsEvent::Subscribe { channels } => {
            for channel in channels {
                let channel_name = format!("{:?}", channel);
                ws_manager.add_subscription(connection_id, &channel_name).await;
                info!(connection_id = %connection_id, channel = %channel_name, "Subscribed to channel");
            }
            
            // Send confirmation
            let response = WsEvent::Subscribed {
                channels: vec!["subscribed".to_string()],
            };
            ws_manager.send_to(connection_id, response).await?;
        }
        WsEvent::Unsubscribe { channels } => {
            for channel in channels {
                let channel_name = format!("{:?}", channel);
                ws_manager.remove_subscription(connection_id, &channel_name).await;
                info!(connection_id = %connection_id, channel = %channel_name, "Unsubscribed from channel");
            }
            
            let response = WsEvent::Unsubscribed {
                channels: vec!["unsubscribed".to_string()],
            };
            ws_manager.send_to(connection_id, response).await?;
        }
        WsEvent::Ping { timestamp } => {
            let response = WsEvent::Pong { timestamp };
            ws_manager.send_to(connection_id, response).await?;
        }
        _ => {
            // Ignore other message types from client
        }
    }
    
    Ok(())
}
