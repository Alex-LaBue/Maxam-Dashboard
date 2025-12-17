//! Execution Handlers - REST API endpoints for execution management

use axum::{
    extract::{Path, State},
    http::StatusCode,
    Json,
};
use tracing::{error, instrument};
use uuid::Uuid;

use crate::models::*;
use crate::AppState;

/// Get execution status
#[instrument(skip(state))]
pub async fn get_execution_status(
    State(state): State<AppState>,
) -> Result<Json<ExecutionStatusResponse>, (StatusCode, Json<ErrorResponse>)> {
    let fund_id = Uuid::nil(); // TODO: Get from JWT
    
    match state.execution_service.get_status(fund_id).await {
        Ok(status) => Ok(Json(status)),
        Err(e) => {
            error!(error = %e, "Failed to get execution status");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get execution status".to_string(),
                    code: "GET_STATUS_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: chrono::Utc::now(),
                }),
            ))
        }
    }
}

/// List all venues
#[instrument(skip(state))]
pub async fn list_venues(
    State(state): State<AppState>,
) -> Result<Json<VenueListResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.execution_service.list_venues().await {
        Ok(venues) => Ok(Json(venues)),
        Err(e) => {
            error!(error = %e, "Failed to list venues");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to list venues".to_string(),
                    code: "LIST_VENUES_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: chrono::Utc::now(),
                }),
            ))
        }
    }
}

/// Get venue status
#[instrument(skip(state))]
pub async fn get_venue_status(
    State(state): State<AppState>,
    Path(id): Path<String>,
) -> Result<Json<VenueResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.execution_service.get_venue_status(&id).await {
        Ok(venue) => Ok(Json(venue)),
        Err(e) => {
            error!(error = %e, venue_id = %id, "Failed to get venue status");
            
            let (status, code) = if e.to_string().contains("not found") {
                (StatusCode::NOT_FOUND, "VENUE_NOT_FOUND")
            } else {
                (StatusCode::INTERNAL_SERVER_ERROR, "GET_VENUE_FAILED")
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

/// Get smart routing recommendation
#[instrument(skip(state, req))]
pub async fn smart_route_order(
    State(state): State<AppState>,
    Json(req): Json<SmartRouteRequest>,
) -> Result<Json<SmartRouteResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.execution_service.get_smart_route(req).await {
        Ok(routes) => Ok(Json(routes)),
        Err(e) => {
            error!(error = %e, "Failed to get smart route");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to calculate smart route".to_string(),
                    code: "SMART_ROUTE_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: chrono::Utc::now(),
                }),
            ))
        }
    }
}
