//! Order Book Handlers

use axum::{
    extract::{Path, Query, State},
    http::StatusCode,
    Json,
};
use chrono::Utc;
use tracing::{error, instrument};

use crate::models::*;
use crate::AppState;

/// Get order book for a symbol
#[instrument(skip(state))]
pub async fn get_orderbook(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
    Query(query): Query<OrderBookQuery>,
) -> Result<Json<OrderBookResponse>, (StatusCode, Json<ErrorResponse>)> {
    let depth = query.depth.unwrap_or(20).min(100);
    
    match state.orderbook_service.get_orderbook(&symbol, depth, query.provider.as_deref()).await {
        Ok(orderbook) => Ok(Json(orderbook)),
        Err(e) => {
            error!(error = %e, symbol = %symbol, "Failed to get order book");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get order book".to_string(),
                    code: "ORDERBOOK_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Get order book depth summary
#[instrument(skip(state))]
pub async fn get_depth(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
    Query(query): Query<OrderBookQuery>,
) -> Result<Json<DepthResponse>, (StatusCode, Json<ErrorResponse>)> {
    let levels = query.depth.unwrap_or(50).min(100);
    
    match state.orderbook_service.get_depth(&symbol, levels).await {
        Ok(depth) => Ok(Json(depth)),
        Err(e) => {
            error!(error = %e, symbol = %symbol, "Failed to get depth");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get order book depth".to_string(),
                    code: "DEPTH_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Get bid-ask spread
#[instrument(skip(state))]
pub async fn get_spread(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
) -> Result<Json<SpreadResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.orderbook_service.get_spread(&symbol).await {
        Ok(spread) => Ok(Json(spread)),
        Err(e) => {
            error!(error = %e, symbol = %symbol, "Failed to get spread");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get spread".to_string(),
                    code: "SPREAD_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}
