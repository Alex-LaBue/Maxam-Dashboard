//! Ticker Handlers

use axum::{
    extract::{Path, State},
    http::StatusCode,
    Json,
};
use chrono::Utc;
use rust_decimal::Decimal;
use rust_decimal_macros::dec;
use tracing::{error, instrument};

use crate::models::*;
use crate::AppState;

/// List all tickers
#[instrument(skip(state))]
pub async fn list_tickers(
    State(state): State<AppState>,
) -> Result<Json<TickerListResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.provider_manager.get_all_tickers().await {
        Ok(tickers) => {
            let responses: Vec<TickerResponse> = tickers.into_iter()
                .map(|t| TickerResponse {
                    symbol: t.symbol,
                    price: t.price,
                    price_change: t.price_change,
                    price_change_pct: t.price_change_pct,
                    high_24h: t.high_24h,
                    low_24h: t.low_24h,
                    volume_24h: t.volume_24h,
                    quote_volume_24h: t.quote_volume_24h,
                    open_price: t.open_price,
                    bid: t.bid,
                    ask: t.ask,
                    trades_24h: t.trades_24h,
                    updated_at: t.updated_at,
                })
                .collect();
            
            Ok(Json(TickerListResponse {
                count: responses.len(),
                tickers: responses,
            }))
        }
        Err(e) => {
            error!(error = %e, "Failed to list tickers");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to list tickers".to_string(),
                    code: "LIST_TICKERS_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Get ticker for a symbol
#[instrument(skip(state))]
pub async fn get_ticker(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
) -> Result<Json<TickerResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.provider_manager.get_ticker(&symbol).await {
        Ok(t) => Ok(Json(TickerResponse {
            symbol: t.symbol,
            price: t.price,
            price_change: t.price_change,
            price_change_pct: t.price_change_pct,
            high_24h: t.high_24h,
            low_24h: t.low_24h,
            volume_24h: t.volume_24h,
            quote_volume_24h: t.quote_volume_24h,
            open_price: t.open_price,
            bid: t.bid,
            ask: t.ask,
            trades_24h: t.trades_24h,
            updated_at: t.updated_at,
        })),
        Err(e) => {
            error!(error = %e, symbol = %symbol, "Failed to get ticker");
            Err((
                StatusCode::NOT_FOUND,
                Json(ErrorResponse {
                    error: format!("Ticker not found for: {}", symbol),
                    code: "TICKER_NOT_FOUND".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Get 24h statistics for all symbols
#[instrument(skip(state))]
pub async fn get_24h_stats(
    State(state): State<AppState>,
) -> Result<Json<serde_json::Value>, (StatusCode, Json<ErrorResponse>)> {
    match state.provider_manager.get_all_tickers().await {
        Ok(tickers) => {
            let total_volume: Decimal = tickers.iter()
                .map(|t| t.volume_24h)
                .sum();
            
            let gainers: Vec<_> = tickers.iter()
                .filter(|t| t.price_change_pct > dec!(0))
                .take(5)
                .map(|t| serde_json::json!({
                    "symbol": t.symbol,
                    "change_pct": t.price_change_pct
                }))
                .collect();
            
            let losers: Vec<_> = tickers.iter()
                .filter(|t| t.price_change_pct < dec!(0))
                .take(5)
                .map(|t| serde_json::json!({
                    "symbol": t.symbol,
                    "change_pct": t.price_change_pct
                }))
                .collect();
            
            Ok(Json(serde_json::json!({
                "total_symbols": tickers.len(),
                "total_volume_24h": total_volume,
                "top_gainers": gainers,
                "top_losers": losers,
                "timestamp": Utc::now()
            })))
        }
        Err(e) => {
            error!(error = %e, "Failed to get 24h stats");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get 24h statistics".to_string(),
                    code: "STATS_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}
