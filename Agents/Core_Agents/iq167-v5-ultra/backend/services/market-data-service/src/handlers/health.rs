//! Health Check Handlers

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

/// Basic health check
#[instrument(skip(state))]
pub async fn health_check(
    State(_state): State<AppState>,
) -> Json<HealthResponse> {
    Json(HealthResponse {
        status: "healthy".to_string(),
        service: "market-data-service".to_string(),
        version: env!("CARGO_PKG_VERSION").to_string(),
        timestamp: Utc::now(),
    })
}

/// Readiness check - verifies all dependencies
#[instrument(skip(state))]
pub async fn readiness_check(
    State(state): State<AppState>,
) -> Result<Json<ReadyResponse>, (StatusCode, Json<ReadyResponse>)> {
    let mut checks = HashMap::new();
    let mut all_healthy = true;
    
    // Check PostgreSQL
    match state.db.health_check().await {
        Ok((_, latency)) => {
            checks.insert("database".to_string(), CheckResult {
                status: "healthy".to_string(),
                latency_ms: Some(latency.as_secs_f64() * 1000.0),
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
                latency_ms: Some(latency.as_secs_f64() * 1000.0),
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
    
    // Check data providers
    let (connected, total) = state.provider_manager.get_status().await;
    let provider_healthy = connected > 0;
    if !provider_healthy {
        all_healthy = false;
    }
    
    checks.insert("providers".to_string(), CheckResult {
        status: if provider_healthy { "healthy".to_string() } else { "degraded".to_string() },
        latency_ms: None,
        error: if provider_healthy { None } else { Some(format!("{}/{} providers connected", connected, total)) },
    });
    
    let response = ReadyResponse {
        status: if all_healthy { "ready".to_string() } else { "not_ready".to_string() },
        checks,
    };
    
    if all_healthy {
        Ok(Json(response))
    } else {
        Err((StatusCode::SERVICE_UNAVAILABLE, Json(response)))
    }
}

/// Liveness probe - simple check that service is running
#[instrument(skip(_state))]
pub async fn liveness_check(
    State(_state): State<AppState>,
) -> StatusCode {
    StatusCode::OK
}

/// Prometheus metrics endpoint
#[instrument(skip(state))]
pub async fn metrics(
    State(state): State<AppState>,
) -> String {
    let (connected, total) = state.provider_manager.get_status().await;
    let ws_connections = state.ws_manager.connection_count();
    
    format!(
        r#"# HELP market_data_providers_connected Number of connected data providers
# TYPE market_data_providers_connected gauge
market_data_providers_connected {}

# HELP market_data_providers_total Total number of data providers
# TYPE market_data_providers_total gauge
market_data_providers_total {}

# HELP market_data_ws_connections Active WebSocket connections
# TYPE market_data_ws_connections gauge
market_data_ws_connections {}

# HELP market_data_service_info Service information
# TYPE market_data_service_info gauge
market_data_service_info{{version="{}"}} 1
"#,
        connected,
        total,
        ws_connections,
        env!("CARGO_PKG_VERSION")
    )
}
