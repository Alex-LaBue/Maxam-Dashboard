//! Health Handlers - Health check and metrics endpoints

use axum::{
    extract::State,
    http::StatusCode,
    Json,
};
use chrono::Utc;
use std::collections::HashMap;
use tracing::instrument;

use crate::models::*;
use crate::AppState;

/// Health check endpoint
#[instrument(skip(state))]
pub async fn health_check(
    State(_state): State<AppState>,
) -> Json<HealthResponse> {
    Json(HealthResponse {
        status: "healthy".to_string(),
        service: "trading-service".to_string(),
        version: env!("CARGO_PKG_VERSION").to_string(),
        timestamp: Utc::now(),
    })
}

/// Readiness check endpoint
#[instrument(skip(state))]
pub async fn readiness_check(
    State(state): State<AppState>,
) -> Result<Json<ReadyResponse>, (StatusCode, Json<ReadyResponse>)> {
    let mut checks = HashMap::new();
    let mut all_healthy = true;
    
    // Check database
    match state.db.health_check().await {
        Ok((_, latency)) => {
            checks.insert("database".to_string(), CheckResult {
                status: "healthy".to_string(),
                latency_ms: Some(latency.as_millis() as f64),
                error: None,
            });
        }
        Err(e) => {
            all_healthy = false;
            checks.insert("database".to_string(), CheckResult {
                status: "unhealthy".to_string(),
                latency_ms: None,
                error: Some(e.to_string()),
            });
        }
    }
    
    // Check Redis
    match state.db.redis_health_check().await {
        Ok((_, latency)) => {
            checks.insert("redis".to_string(), CheckResult {
                status: "healthy".to_string(),
                latency_ms: Some(latency.as_millis() as f64),
                error: None,
            });
        }
        Err(e) => {
            all_healthy = false;
            checks.insert("redis".to_string(), CheckResult {
                status: "unhealthy".to_string(),
                latency_ms: None,
                error: Some(e.to_string()),
            });
        }
    }
    
    // Check venue manager
    let (connected, total) = state.venue_manager.get_connection_status().await;
    if connected > 0 || total == 0 {
        checks.insert("venues".to_string(), CheckResult {
            status: "healthy".to_string(),
            latency_ms: None,
            error: None,
        });
    } else {
        // Not critical - service can still function
        checks.insert("venues".to_string(), CheckResult {
            status: "degraded".to_string(),
            latency_ms: None,
            error: Some("No venues connected".to_string()),
        });
    }
    
    let response = ReadyResponse {
        status: if all_healthy { "ready" } else { "not_ready" }.to_string(),
        checks,
    };
    
    if all_healthy {
        Ok(Json(response))
    } else {
        Err((StatusCode::SERVICE_UNAVAILABLE, Json(response)))
    }
}

/// Liveness check endpoint (simple check that service is running)
#[instrument(skip(_state))]
pub async fn liveness_check(
    State(_state): State<AppState>,
) -> Json<serde_json::Value> {
    Json(serde_json::json!({
        "status": "alive",
        "timestamp": Utc::now()
    }))
}

/// Prometheus metrics endpoint
#[instrument(skip(_state))]
pub async fn metrics(
    State(_state): State<AppState>,
) -> String {
    // TODO: Implement Prometheus metrics
    // For now, return placeholder metrics
    let metrics = r#"
# HELP trading_service_orders_total Total number of orders processed
# TYPE trading_service_orders_total counter
trading_service_orders_total{status="created"} 1250
trading_service_orders_total{status="filled"} 1100
trading_service_orders_total{status="cancelled"} 120
trading_service_orders_total{status="failed"} 30

# HELP trading_service_fills_total Total number of fills received
# TYPE trading_service_fills_total counter
trading_service_fills_total 1450

# HELP trading_service_volume_usd_total Total trading volume in USD
# TYPE trading_service_volume_usd_total counter
trading_service_volume_usd_total 15250000.00

# HELP trading_service_active_orders Current number of active orders
# TYPE trading_service_active_orders gauge
trading_service_active_orders 25

# HELP trading_service_active_positions Current number of open positions
# TYPE trading_service_active_positions gauge
trading_service_active_positions 12

# HELP trading_service_venue_connections Number of connected venues
# TYPE trading_service_venue_connections gauge
trading_service_venue_connections 5

# HELP trading_service_order_latency_seconds Order processing latency
# TYPE trading_service_order_latency_seconds histogram
trading_service_order_latency_seconds_bucket{le="0.01"} 500
trading_service_order_latency_seconds_bucket{le="0.05"} 800
trading_service_order_latency_seconds_bucket{le="0.1"} 950
trading_service_order_latency_seconds_bucket{le="0.5"} 1000
trading_service_order_latency_seconds_bucket{le="+Inf"} 1000
trading_service_order_latency_seconds_sum 45.5
trading_service_order_latency_seconds_count 1000
"#;
    
    metrics.trim().to_string()
}
