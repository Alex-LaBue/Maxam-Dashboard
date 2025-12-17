//! Price Handlers

use axum::{
    extract::{Path, Query, State},
    http::StatusCode,
    Json,
};
use chrono::Utc;
use tracing::{error, instrument};

use crate::models::*;
use crate::AppState;

/// List all available prices
#[instrument(skip(state))]
pub async fn list_prices(
    State(state): State<AppState>,
) -> Result<Json<PriceListResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.price_service.list_prices().await {
        Ok(prices) => Ok(Json(prices)),
        Err(e) => {
            error!(error = %e, "Failed to list prices");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to list prices".to_string(),
                    code: "LIST_PRICES_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Get price for a single symbol
#[instrument(skip(state))]
pub async fn get_price(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
    Query(query): Query<PriceQuery>,
) -> Result<Json<PriceResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.price_service.get_price(&symbol, query.provider.as_deref()).await {
        Ok(price) => Ok(Json(price)),
        Err(e) => {
            error!(error = %e, symbol = %symbol, "Failed to get price");
            Err((
                StatusCode::NOT_FOUND,
                Json(ErrorResponse {
                    error: format!("Price not found for symbol: {}", symbol),
                    code: "PRICE_NOT_FOUND".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Get price history for a symbol
#[instrument(skip(state))]
pub async fn get_price_history(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
    Query(query): Query<PriceHistoryQuery>,
) -> Result<Json<PriceHistoryResponse>, (StatusCode, Json<ErrorResponse>)> {
    let limit = query.limit.unwrap_or(100).min(1000);
    
    match state.price_service.get_price_history(&symbol, query.from, query.to, limit).await {
        Ok(history) => Ok(Json(history)),
        Err(e) => {
            error!(error = %e, symbol = %symbol, "Failed to get price history");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get price history".to_string(),
                    code: "PRICE_HISTORY_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Get prices for multiple symbols
#[instrument(skip(state, req))]
pub async fn get_batch_prices(
    State(state): State<AppState>,
    Json(req): Json<BatchPriceRequest>,
) -> Result<Json<BatchPriceResponse>, (StatusCode, Json<ErrorResponse>)> {
    if req.symbols.is_empty() {
        return Err((
            StatusCode::BAD_REQUEST,
            Json(ErrorResponse {
                error: "At least one symbol is required".to_string(),
                code: "VALIDATION_ERROR".to_string(),
                details: None,
                request_id: None,
                timestamp: Utc::now(),
            }),
        ));
    }
    
    if req.symbols.len() > 100 {
        return Err((
            StatusCode::BAD_REQUEST,
            Json(ErrorResponse {
                error: "Maximum 100 symbols per request".to_string(),
                code: "VALIDATION_ERROR".to_string(),
                details: None,
                request_id: None,
                timestamp: Utc::now(),
            }),
        ));
    }
    
    match state.price_service.get_batch_prices(&req.symbols, req.provider.as_deref()).await {
        Ok(prices) => Ok(Json(prices)),
        Err(e) => {
            error!(error = %e, "Failed to get batch prices");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get batch prices".to_string(),
                    code: "BATCH_PRICES_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}
