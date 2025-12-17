//! Providers Handlers

use axum::{
    extract::{Path, State},
    http::StatusCode,
    Json,
};
use chrono::Utc;
use tracing::{error, instrument};

use crate::models::*;
use crate::AppState;

/// List all providers
#[instrument(skip(state))]
pub async fn list_providers(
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

/// Get provider status
#[instrument(skip(state))]
pub async fn get_provider_status(
    State(state): State<AppState>,
    Path(id): Path<String>,
) -> Result<Json<ProviderResponse>, (StatusCode, Json<ErrorResponse>)> {
    let providers = state.provider_manager.list_providers().await;
    
    if let Some((pid, name, provider_type, is_connected)) = providers.into_iter().find(|(pid, _, _, _)| pid == &id) {
        Ok(Json(ProviderResponse {
            id: pid,
            name,
            provider_type: format!("{:?}", provider_type).to_lowercase(),
            is_enabled: true,
            is_connected,
            supported_symbols: 0,
            rate_limit_remaining: None,
            last_heartbeat: Some(Utc::now()),
            error_count: 0,
        }))
    } else {
        Err((
            StatusCode::NOT_FOUND,
            Json(ErrorResponse {
                error: format!("Provider not found: {}", id),
                code: "PROVIDER_NOT_FOUND".to_string(),
                details: None,
                request_id: None,
                timestamp: Utc::now(),
            }),
        ))
    }
}
