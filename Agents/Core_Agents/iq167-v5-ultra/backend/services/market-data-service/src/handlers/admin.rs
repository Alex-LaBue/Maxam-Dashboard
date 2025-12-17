//! Admin Handlers

use axum::{
    extract::{Path, State},
    http::StatusCode,
    Json,
};
use chrono::Utc;
use std::collections::HashMap;
use tracing::{error, info, instrument};

use crate::models::*;
use crate::AppState;

/// List all providers (admin view)
#[instrument(skip(state))]
pub async fn list_all_providers(
    State(state): State<AppState>,
) -> Result<Json<ProviderListResponse>, (StatusCode, Json<ErrorResponse>)> {
    let providers = state.provider_manager.list_providers().await;
    let (connected, total) = state.provider_manager.get_status().await;
    
    let responses: Vec<ProviderResponse> = providers.into_iter()
        .map(|(id, name, provider_type, is_connected)| ProviderResponse {
            id,
            name,
            provider_type: format!("{:?}", provider_type).to_lowercase(),
            is_enabled: true,
            is_connected,
            supported_symbols: 0,
            rate_limit_remaining: None,
            last_heartbeat: Some(Utc::now()),
            error_count: 0,
        })
        .collect();
    
    Ok(Json(ProviderListResponse {
        providers: responses,
        connected,
        total,
    }))
}

/// Enable a provider
#[instrument(skip(state))]
pub async fn enable_provider(
    State(state): State<AppState>,
    Path(id): Path<String>,
) -> Result<Json<serde_json::Value>, (StatusCode, Json<ErrorResponse>)> {
    match state.db.update_provider_status(&id, true, true).await {
        Ok(_) => {
            info!(provider = %id, "Provider enabled");
            Ok(Json(serde_json::json!({
                "status": "enabled",
                "provider_id": id,
                "timestamp": Utc::now()
            })))
        }
        Err(e) => {
            error!(error = %e, provider = %id, "Failed to enable provider");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to enable provider".to_string(),
                    code: "ENABLE_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Disable a provider
#[instrument(skip(state))]
pub async fn disable_provider(
    State(state): State<AppState>,
    Path(id): Path<String>,
) -> Result<Json<serde_json::Value>, (StatusCode, Json<ErrorResponse>)> {
    match state.db.update_provider_status(&id, false, false).await {
        Ok(_) => {
            info!(provider = %id, "Provider disabled");
            Ok(Json(serde_json::json!({
                "status": "disabled",
                "provider_id": id,
                "timestamp": Utc::now()
            })))
        }
        Err(e) => {
            error!(error = %e, provider = %id, "Failed to disable provider");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to disable provider".to_string(),
                    code: "DISABLE_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Clear cache
#[instrument(skip(state))]
pub async fn clear_cache(
    State(state): State<AppState>,
) -> Result<Json<serde_json::Value>, (StatusCode, Json<ErrorResponse>)> {
    match state.db.clear_cache().await {
        Ok(count) => {
            info!(keys_deleted = count, "Cache cleared");
            Ok(Json(serde_json::json!({
                "status": "cleared",
                "keys_deleted": count,
                "timestamp": Utc::now()
            })))
        }
        Err(e) => {
            error!(error = %e, "Failed to clear cache");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to clear cache".to_string(),
                    code: "CLEAR_CACHE_FAILED".to_string(),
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
    // Check database
    let (db_ok, db_latency) = state.db.health_check().await.unwrap_or((false, std::time::Duration::ZERO));
    let database = ComponentStatus {
        status: if db_ok { "healthy".to_string() } else { "unhealthy".to_string() },
        connected: db_ok,
        latency_ms: Some(db_latency.as_secs_f64() * 1000.0),
        error: None,
    };
    
    // Check Redis
    let (redis_ok, redis_latency) = state.db.redis_health_check().await.unwrap_or((false, std::time::Duration::ZERO));
    let redis = ComponentStatus {
        status: if redis_ok { "healthy".to_string() } else { "unhealthy".to_string() },
        connected: redis_ok,
        latency_ms: Some(redis_latency.as_secs_f64() * 1000.0),
        error: None,
    };
    
    // Check providers
    let (connected, total) = state.provider_manager.get_status().await;
    let providers = ComponentStatus {
        status: if connected > 0 { "healthy".to_string() } else { "degraded".to_string() },
        connected: connected > 0,
        latency_ms: None,
        error: if connected == 0 { Some("No providers connected".to_string()) } else { None },
    };
    
    // Kafka placeholder
    let kafka = ComponentStatus {
        status: "healthy".to_string(),
        connected: true,
        latency_ms: Some(1.0),
        error: None,
    };
    
    let overall_status = if db_ok && redis_ok && connected > 0 {
        "healthy"
    } else if db_ok || redis_ok {
        "degraded"
    } else {
        "unhealthy"
    };
    
    Ok(Json(SystemStatusResponse {
        status: overall_status.to_string(),
        uptime_secs: 0,  // Would need startup time tracking
        memory_used_mb: 0,
        cpu_usage_pct: 0.0,
        database,
        redis,
        kafka,
        providers,
        active_subscriptions: state.ws_manager.subscription_count() as i32,
        ws_connections: state.ws_manager.connection_count() as i32,
        prices_cached: 0,
        requests_per_minute: 0,
    }))
}

/// Get system configuration (safe to expose)
#[instrument(skip(state))]
pub async fn get_system_config(
    State(state): State<AppState>,
) -> Result<Json<serde_json::Value>, (StatusCode, Json<ErrorResponse>)> {
    Ok(Json(serde_json::json!({
        "service": "market-data-service",
        "version": "1.0.0",
        "server": {
            "port": state.settings.server.port,
            "workers": state.settings.server.workers
        },
        "cache": {
            "price_ttl_secs": state.settings.cache.price_ttl_secs,
            "ohlcv_ttl_secs": state.settings.cache.ohlcv_ttl_secs,
            "orderbook_ttl_secs": state.settings.cache.orderbook_ttl_secs,
            "ticker_ttl_secs": state.settings.cache.ticker_ttl_secs
        },
        "websocket": {
            "max_connections": state.settings.websocket.max_connections,
            "max_subscriptions_per_connection": state.settings.websocket.max_subscriptions_per_connection,
            "heartbeat_interval_secs": state.settings.websocket.heartbeat_interval_secs
        },
        "providers": {
            "binance_enabled": state.settings.providers.binance.enabled,
            "coinbase_enabled": state.settings.providers.coinbase.enabled,
            "jupiter_enabled": state.settings.providers.jupiter.enabled,
            "coingecko_enabled": state.settings.providers.coingecko.enabled
        }
    })))
}
