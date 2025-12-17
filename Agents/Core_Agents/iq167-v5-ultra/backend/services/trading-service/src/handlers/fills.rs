//! Fill Handlers - REST API endpoints for fill/trade history

use axum::{
    extract::{Path, Query, State},
    http::StatusCode,
    Json,
};
use tracing::{error, instrument};
use uuid::Uuid;

use crate::models::*;
use crate::AppState;

/// List fills with filters
#[instrument(skip(state))]
pub async fn list_fills(
    State(state): State<AppState>,
    Query(query): Query<FillQuery>,
) -> Result<Json<FillListResponse>, (StatusCode, Json<ErrorResponse>)> {
    let fund_id = Uuid::nil(); // TODO: Get from JWT
    
    let page = query.page.unwrap_or(1).max(1);
    let page_size = query.page_size.unwrap_or(50).min(100).max(1);
    
    match state.db.list_fills(
        fund_id,
        query.symbol.as_deref(),
        query.from_date,
        query.to_date,
        page,
        page_size,
    ).await {
        Ok((fills, total, total_value, total_fees)) => {
            let fill_responses: Vec<FillResponse> = fills.into_iter().map(|f| FillResponse {
                id: f.id,
                order_id: f.order_id,
                symbol: f.symbol,
                side: f.side,
                quantity: f.quantity,
                price: f.price,
                total_value: f.total_value,
                fee_amount: f.fee_amount,
                fee_currency: f.fee_currency,
                fee_rate_bps: f.fee_rate_bps,
                venue_id: f.venue_id,
                venue_type: f.venue_type,
                venue_fill_id: f.venue_fill_id,
                liquidity_type: format!("{:?}", f.liquidity_type).to_lowercase(),
                slippage_bps: f.slippage_bps,
                executed_at: f.executed_at,
                created_at: f.created_at,
            }).collect();
            
            let total_pages = ((total as f64) / (page_size as f64)).ceil() as i32;
            
            Ok(Json(FillListResponse {
                fills: fill_responses,
                total,
                page,
                page_size,
                total_pages,
                total_value,
                total_fees,
            }))
        }
        Err(e) => {
            error!(error = %e, "Failed to list fills");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to list fills".to_string(),
                    code: "LIST_FILLS_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: chrono::Utc::now(),
                }),
            ))
        }
    }
}

/// Get fill by ID
#[instrument(skip(state))]
pub async fn get_fill(
    State(state): State<AppState>,
    Path(id): Path<Uuid>,
) -> Result<Json<FillResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.db.get_fill(id).await {
        Ok(Some(f)) => {
            Ok(Json(FillResponse {
                id: f.id,
                order_id: f.order_id,
                symbol: f.symbol,
                side: f.side,
                quantity: f.quantity,
                price: f.price,
                total_value: f.total_value,
                fee_amount: f.fee_amount,
                fee_currency: f.fee_currency,
                fee_rate_bps: f.fee_rate_bps,
                venue_id: f.venue_id,
                venue_type: f.venue_type,
                venue_fill_id: f.venue_fill_id,
                liquidity_type: format!("{:?}", f.liquidity_type).to_lowercase(),
                slippage_bps: f.slippage_bps,
                executed_at: f.executed_at,
                created_at: f.created_at,
            }))
        }
        Ok(None) => Err((
            StatusCode::NOT_FOUND,
            Json(ErrorResponse {
                error: format!("Fill not found: {}", id),
                code: "FILL_NOT_FOUND".to_string(),
                details: None,
                request_id: None,
                timestamp: chrono::Utc::now(),
            }),
        )),
        Err(e) => {
            error!(error = %e, fill_id = %id, "Failed to get fill");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get fill".to_string(),
                    code: "GET_FILL_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: chrono::Utc::now(),
                }),
            ))
        }
    }
}

/// Get recent fills (last 24 hours)
#[instrument(skip(state))]
pub async fn get_recent_fills(
    State(state): State<AppState>,
    Query(query): Query<FillQuery>,
) -> Result<Json<FillListResponse>, (StatusCode, Json<ErrorResponse>)> {
    let fund_id = Uuid::nil();
    let from_date = Some(chrono::Utc::now() - chrono::Duration::hours(24));
    
    match state.db.list_fills(
        fund_id,
        query.symbol.as_deref(),
        from_date,
        None,
        1,
        100,
    ).await {
        Ok((fills, total, total_value, total_fees)) => {
            let fill_responses: Vec<FillResponse> = fills.into_iter().map(|f| FillResponse {
                id: f.id,
                order_id: f.order_id,
                symbol: f.symbol,
                side: f.side,
                quantity: f.quantity,
                price: f.price,
                total_value: f.total_value,
                fee_amount: f.fee_amount,
                fee_currency: f.fee_currency,
                fee_rate_bps: f.fee_rate_bps,
                venue_id: f.venue_id,
                venue_type: f.venue_type,
                venue_fill_id: f.venue_fill_id,
                liquidity_type: format!("{:?}", f.liquidity_type).to_lowercase(),
                slippage_bps: f.slippage_bps,
                executed_at: f.executed_at,
                created_at: f.created_at,
            }).collect();
            
            Ok(Json(FillListResponse {
                fills: fill_responses,
                total,
                page: 1,
                page_size: 100,
                total_pages: 1,
                total_value,
                total_fees,
            }))
        }
        Err(e) => {
            error!(error = %e, "Failed to get recent fills");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get recent fills".to_string(),
                    code: "GET_FILLS_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: chrono::Utc::now(),
                }),
            ))
        }
    }
}
