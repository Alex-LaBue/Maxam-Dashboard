//! OHLCV Handlers

use axum::{
    extract::{Path, Query, State},
    http::StatusCode,
    Json,
};
use chrono::Utc;
use tracing::{error, instrument};

use crate::models::*;
use crate::AppState;

/// Get OHLCV candles for a symbol
#[instrument(skip(state))]
pub async fn get_ohlcv(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
    Query(query): Query<OhlcvQuery>,
) -> Result<Json<OhlcvResponse>, (StatusCode, Json<ErrorResponse>)> {
    let timeframe = query.timeframe.as_deref().unwrap_or("1h");
    let limit = query.limit.unwrap_or(100).min(1000);
    
    match state.ohlcv_service.get_ohlcv(&symbol, timeframe, query.from, query.to, limit, query.provider.as_deref()).await {
        Ok(ohlcv) => Ok(Json(ohlcv)),
        Err(e) => {
            error!(error = %e, symbol = %symbol, "Failed to get OHLCV");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get OHLCV data".to_string(),
                    code: "OHLCV_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Get latest candle
#[instrument(skip(state))]
pub async fn get_latest_candle(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
    Query(query): Query<OhlcvQuery>,
) -> Result<Json<CandleResponse>, (StatusCode, Json<ErrorResponse>)> {
    let timeframe = query.timeframe.as_deref().unwrap_or("1h");
    
    match state.ohlcv_service.get_latest_candle(&symbol, timeframe).await {
        Ok(Some(candle)) => Ok(Json(candle)),
        Ok(None) => Err((
            StatusCode::NOT_FOUND,
            Json(ErrorResponse {
                error: format!("No candle found for {}", symbol),
                code: "CANDLE_NOT_FOUND".to_string(),
                details: None,
                request_id: None,
                timestamp: Utc::now(),
            }),
        )),
        Err(e) => {
            error!(error = %e, symbol = %symbol, "Failed to get latest candle");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get latest candle".to_string(),
                    code: "CANDLE_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Get batch OHLCV
#[instrument(skip(state, req))]
pub async fn get_batch_ohlcv(
    State(state): State<AppState>,
    Json(req): Json<BatchOhlcvRequest>,
) -> Result<Json<BatchOhlcvResponse>, (StatusCode, Json<ErrorResponse>)> {
    let limit = req.limit.unwrap_or(100).min(500);
    
    match state.ohlcv_service.get_batch_ohlcv(&req.symbols, &req.timeframe, req.from, req.to, limit).await {
        Ok(data) => Ok(Json(data)),
        Err(e) => {
            error!(error = %e, "Failed to get batch OHLCV");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get batch OHLCV".to_string(),
                    code: "BATCH_OHLCV_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}
