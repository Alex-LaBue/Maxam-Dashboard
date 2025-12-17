//! Trades Handlers

use axum::{
    extract::{Path, Query, State},
    http::StatusCode,
    Json,
};
use chrono::Utc;
use tracing::{error, instrument};

use crate::db::Database;
use crate::models::*;
use crate::AppState;

/// Get trades for a symbol
#[instrument(skip(state))]
pub async fn get_trades(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
    Query(query): Query<TradesQuery>,
) -> Result<Json<TradeListResponse>, (StatusCode, Json<ErrorResponse>)> {
    let limit = query.limit.unwrap_or(100).min(1000);
    
    match state.db.get_trades(&symbol, query.from, query.to, limit).await {
        Ok(trades) => {
            let responses: Vec<TradeResponse> = trades.into_iter()
                .map(|t| TradeResponse {
                    id: t.trade_id,
                    symbol: t.symbol,
                    price: t.price,
                    quantity: t.quantity,
                    quote_quantity: t.quote_quantity,
                    side: format!("{:?}", t.side).to_lowercase(),
                    is_maker: t.is_maker,
                    traded_at: t.traded_at,
                })
                .collect();
            
            Ok(Json(TradeListResponse {
                symbol,
                count: responses.len(),
                trades: responses,
            }))
        }
        Err(e) => {
            error!(error = %e, symbol = %symbol, "Failed to get trades");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get trades".to_string(),
                    code: "TRADES_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Get recent trades (last 24h)
#[instrument(skip(state))]
pub async fn get_recent_trades(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
    Query(query): Query<TradesQuery>,
) -> Result<Json<TradeListResponse>, (StatusCode, Json<ErrorResponse>)> {
    let limit = query.limit.unwrap_or(100).min(500);
    let from = Utc::now() - chrono::Duration::hours(24);
    
    match state.db.get_trades(&symbol, Some(from), None, limit).await {
        Ok(trades) => {
            let responses: Vec<TradeResponse> = trades.into_iter()
                .map(|t| TradeResponse {
                    id: t.trade_id,
                    symbol: t.symbol,
                    price: t.price,
                    quantity: t.quantity,
                    quote_quantity: t.quote_quantity,
                    side: format!("{:?}", t.side).to_lowercase(),
                    is_maker: t.is_maker,
                    traded_at: t.traded_at,
                })
                .collect();
            
            Ok(Json(TradeListResponse {
                symbol,
                count: responses.len(),
                trades: responses,
            }))
        }
        Err(e) => {
            error!(error = %e, symbol = %symbol, "Failed to get recent trades");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get recent trades".to_string(),
                    code: "RECENT_TRADES_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}
