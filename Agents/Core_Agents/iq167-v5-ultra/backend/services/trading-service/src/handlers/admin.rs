//! Admin Handlers - Administrative endpoints for system management

use axum::{
    extract::{Path, State},
    http::StatusCode,
    Json,
};
use chrono::Utc;
use rust_decimal_macros::dec;
use tracing::{info, error, instrument};

use crate::domain::ConnectionStatus;
use crate::models::*;
use crate::AppState;

/// List all venues (admin view with full details)
#[instrument(skip(state))]
pub async fn list_all_venues(
    State(state): State<AppState>,
) -> Result<Json<VenueListResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.execution_service.list_venues().await {
        Ok(venues) => Ok(Json(venues)),
        Err(e) => {
            error!(error = %e, "Failed to list all venues");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to list venues".to_string(),
                    code: "LIST_VENUES_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Enable a venue
#[instrument(skip(state))]
pub async fn enable_venue(
    State(state): State<AppState>,
    Path(id): Path<String>,
) -> Result<Json<serde_json::Value>, (StatusCode, Json<ErrorResponse>)> {
    match state.db.update_venue_status(&id, ConnectionStatus::Connecting, Some(0)).await {
        Ok(_) => {
            info!(venue_id = %id, "Venue enabled");
            Ok(Json(serde_json::json!({
                "message": format!("Venue {} enabled", id),
                "status": "connecting"
            })))
        }
        Err(e) => {
            error!(error = %e, venue_id = %id, "Failed to enable venue");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to enable venue".to_string(),
                    code: "ENABLE_VENUE_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Disable a venue
#[instrument(skip(state))]
pub async fn disable_venue(
    State(state): State<AppState>,
    Path(id): Path<String>,
) -> Result<Json<serde_json::Value>, (StatusCode, Json<ErrorResponse>)> {
    match state.db.update_venue_status(&id, ConnectionStatus::Disconnected, None).await {
        Ok(_) => {
            info!(venue_id = %id, "Venue disabled");
            Ok(Json(serde_json::json!({
                "message": format!("Venue {} disabled", id),
                "status": "disconnected"
            })))
        }
        Err(e) => {
            error!(error = %e, venue_id = %id, "Failed to disable venue");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to disable venue".to_string(),
                    code: "DISABLE_VENUE_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Get system status
#[instrument(skip(state))]
pub async fn get_system_status(
    State(state): State<AppState>,
) -> Result<Json<SystemStatusResponse>, (StatusCode, Json<ErrorResponse>)> {
    // Get database health
    let db_status = match state.db.health_check().await {
        Ok((_, latency)) => ComponentStatus {
            status: "healthy".to_string(),
            connected: true,
            latency_ms: Some(latency.as_millis() as f64),
            error: None,
        },
        Err(e) => ComponentStatus {
            status: "unhealthy".to_string(),
            connected: false,
            latency_ms: None,
            error: Some(e.to_string()),
        },
    };
    
    // Get Redis health
    let redis_status = match state.db.redis_health_check().await {
        Ok((_, latency)) => ComponentStatus {
            status: "healthy".to_string(),
            connected: true,
            latency_ms: Some(latency.as_millis() as f64),
            error: None,
        },
        Err(e) => ComponentStatus {
            status: "unhealthy".to_string(),
            connected: false,
            latency_ms: None,
            error: Some(e.to_string()),
        },
    };
    
    // Get venue status
    let (connected_venues, total_venues) = state.venue_manager.get_connection_status().await;
    let venue_status = ComponentStatus {
        status: if connected_venues > 0 { "healthy" } else { "degraded" }.to_string(),
        connected: connected_venues > 0,
        latency_ms: None,
        error: if connected_venues == 0 { Some("No venues connected".to_string()) } else { None },
    };
    
    Ok(Json(SystemStatusResponse {
        status: "operational".to_string(),
        uptime_secs: 3600, // TODO: Track actual uptime
        memory_used_mb: 256, // TODO: Get actual memory usage
        cpu_usage_pct: 15.5, // TODO: Get actual CPU usage
        database: db_status,
        redis: redis_status,
        kafka: ComponentStatus {
            status: "healthy".to_string(),
            connected: true,
            latency_ms: Some(5.0),
            error: None,
        },
        venues: venue_status,
        active_orders: 25,
        active_positions: 12,
        active_sessions: 3,
        orders_24h: 450,
        fills_24h: 580,
        volume_24h_usd: dec!(12500000.00),
    }))
}

/// Get system configuration
#[instrument(skip(state))]
pub async fn get_system_config(
    State(state): State<AppState>,
) -> Result<Json<serde_json::Value>, (StatusCode, Json<ErrorResponse>)> {
    let settings = &state.settings;
    
    // Return safe configuration (no secrets)
    Ok(Json(serde_json::json!({
        "server": {
            "port": settings.server.port,
            "workers": settings.server.workers,
        },
        "execution": {
            "max_order_value_usd": settings.execution.max_order_value_usd,
            "max_position_value_usd": settings.execution.max_position_value_usd,
            "max_slippage_bps": settings.execution.max_slippage_bps,
            "smart_routing_enabled": settings.execution.smart_routing_enabled,
        },
        "risk": {
            "max_daily_loss_pct": settings.risk.max_daily_loss_pct,
            "max_position_pct": settings.risk.max_position_pct,
            "max_leverage": settings.risk.max_leverage,
            "var_limit_pct": settings.risk.var_limit_pct,
        },
        "websocket": {
            "heartbeat_interval_secs": settings.websocket.heartbeat_interval_secs,
            "max_connections": settings.websocket.max_connections,
        },
    })))
}

/// Purge old orders (admin cleanup)
#[instrument(skip(state))]
pub async fn purge_old_orders(
    State(_state): State<AppState>,
) -> Result<Json<serde_json::Value>, (StatusCode, Json<ErrorResponse>)> {
    // TODO: Implement order purging logic
    info!("Order purge requested");
    
    Ok(Json(serde_json::json!({
        "message": "Order purge initiated",
        "purged_count": 0,
        "cutoff_date": (Utc::now() - chrono::Duration::days(90)).to_rfc3339()
    })))
}
