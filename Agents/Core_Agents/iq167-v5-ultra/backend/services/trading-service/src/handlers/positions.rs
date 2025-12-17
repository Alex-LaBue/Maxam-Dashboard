//! Position Handlers - REST API endpoints for position management

use axum::{
    extract::{Path, Query, State},
    http::StatusCode,
    Json,
};
use tracing::{error, instrument};
use uuid::Uuid;

use crate::models::*;
use crate::AppState;

/// List all positions
#[instrument(skip(state))]
pub async fn list_positions(
    State(state): State<AppState>,
    Query(query): Query<PositionQuery>,
) -> Result<Json<PositionListResponse>, (StatusCode, Json<ErrorResponse>)> {
    let fund_id = Uuid::nil(); // TODO: Get from JWT
    
    match state.position_service.list_positions(fund_id, &query).await {
        Ok(response) => Ok(Json(response)),
        Err(e) => {
            error!(error = %e, "Failed to list positions");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to list positions".to_string(),
                    code: "LIST_POSITIONS_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: chrono::Utc::now(),
                }),
            ))
        }
    }
}

/// Get position by ID
#[instrument(skip(state))]
pub async fn get_position(
    State(state): State<AppState>,
    Path(id): Path<Uuid>,
) -> Result<Json<PositionResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.position_service.get_position(id).await {
        Ok(Some(position)) => {
            let response = state.position_service.position_to_response(position);
            Ok(Json(response))
        }
        Ok(None) => Err((
            StatusCode::NOT_FOUND,
            Json(ErrorResponse {
                error: format!("Position not found: {}", id),
                code: "POSITION_NOT_FOUND".to_string(),
                details: None,
                request_id: None,
                timestamp: chrono::Utc::now(),
            }),
        )),
        Err(e) => {
            error!(error = %e, position_id = %id, "Failed to get position");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get position".to_string(),
                    code: "GET_POSITION_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: chrono::Utc::now(),
                }),
            ))
        }
    }
}

/// Get position by symbol
#[instrument(skip(state))]
pub async fn get_position_by_symbol(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
) -> Result<Json<PositionResponse>, (StatusCode, Json<ErrorResponse>)> {
    let fund_id = Uuid::nil(); // TODO: Get from JWT
    
    match state.position_service.get_position_by_symbol(fund_id, &symbol).await {
        Ok(Some(position)) => {
            let response = state.position_service.position_to_response(position);
            Ok(Json(response))
        }
        Ok(None) => Err((
            StatusCode::NOT_FOUND,
            Json(ErrorResponse {
                error: format!("No open position for symbol: {}", symbol),
                code: "POSITION_NOT_FOUND".to_string(),
                details: None,
                request_id: None,
                timestamp: chrono::Utc::now(),
            }),
        )),
        Err(e) => {
            error!(error = %e, symbol = %symbol, "Failed to get position by symbol");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get position".to_string(),
                    code: "GET_POSITION_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: chrono::Utc::now(),
                }),
            ))
        }
    }
}

/// Get positions summary
#[instrument(skip(state))]
pub async fn get_positions_summary(
    State(state): State<AppState>,
) -> Result<Json<PositionSummary>, (StatusCode, Json<ErrorResponse>)> {
    let fund_id = Uuid::nil(); // TODO: Get from JWT
    
    match state.position_service.get_summary(fund_id).await {
        Ok(summary) => Ok(Json(summary)),
        Err(e) => {
            error!(error = %e, "Failed to get positions summary");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get positions summary".to_string(),
                    code: "GET_SUMMARY_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: chrono::Utc::now(),
                }),
            ))
        }
    }
}

/// Close a position
#[instrument(skip(state, req))]
pub async fn close_position(
    State(state): State<AppState>,
    Path(id): Path<Uuid>,
    Json(req): Json<ClosePositionRequest>,
) -> Result<Json<PositionResponse>, (StatusCode, Json<ErrorResponse>)> {
    let fund_id = Uuid::nil(); // TODO: Get from JWT
    
    match state.position_service.close_position(id, fund_id, req).await {
        Ok(position) => {
            let response = state.position_service.position_to_response(position);
            Ok(Json(response))
        }
        Err(e) => {
            error!(error = %e, position_id = %id, "Failed to close position");
            
            let (status, code) = if e.to_string().contains("not found") {
                (StatusCode::NOT_FOUND, "POSITION_NOT_FOUND")
            } else if e.to_string().contains("already closed") {
                (StatusCode::CONFLICT, "POSITION_ALREADY_CLOSED")
            } else {
                (StatusCode::INTERNAL_SERVER_ERROR, "CLOSE_POSITION_FAILED")
            };
            
            Err((
                status,
                Json(ErrorResponse {
                    error: e.to_string(),
                    code: code.to_string(),
                    details: None,
                    request_id: None,
                    timestamp: chrono::Utc::now(),
                }),
            ))
        }
    }
}
