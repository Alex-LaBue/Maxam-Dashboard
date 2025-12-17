//! Session Handlers - REST API endpoints for trading session management

use axum::{
    extract::{Path, State},
    http::StatusCode,
    Json,
};
use chrono::Utc;
use rust_decimal_macros::dec;
use tracing::{error, info, instrument};
use uuid::Uuid;

use crate::domain::{TradingSession, SessionStatus};
use crate::models::*;
use crate::AppState;

/// List trading sessions
#[instrument(skip(state))]
pub async fn list_sessions(
    State(state): State<AppState>,
) -> Result<Json<SessionListResponse>, (StatusCode, Json<ErrorResponse>)> {
    let fund_id = Uuid::nil(); // TODO: Get from JWT
    
    match state.db.list_sessions(fund_id).await {
        Ok(sessions) => {
            let session_responses: Vec<SessionResponse> = sessions.into_iter().map(|s| SessionResponse {
                id: s.id,
                name: s.name,
                description: s.description,
                status: s.status,
                allowed_symbols: s.allowed_symbols,
                allowed_venues: s.allowed_venues,
                max_orders_per_minute: s.max_orders_per_minute,
                max_position_value_usd: s.max_position_value_usd,
                max_daily_loss_usd: s.max_daily_loss_usd,
                orders_executed: s.orders_executed,
                total_volume_usd: s.total_volume_usd,
                realized_pnl: s.realized_pnl,
                started_at: s.started_at,
                stopped_at: s.stopped_at,
                created_at: s.created_at,
            }).collect();
            
            Ok(Json(SessionListResponse {
                sessions: session_responses,
                total: session_responses.len() as i64,
            }))
        }
        Err(e) => {
            error!(error = %e, "Failed to list sessions");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to list sessions".to_string(),
                    code: "LIST_SESSIONS_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Create a new trading session
#[instrument(skip(state, req))]
pub async fn create_session(
    State(state): State<AppState>,
    Json(req): Json<CreateSessionRequest>,
) -> Result<(StatusCode, Json<SessionResponse>), (StatusCode, Json<ErrorResponse>)> {
    let fund_id = Uuid::nil(); // TODO: Get from JWT
    let now = Utc::now();
    
    let session = TradingSession {
        id: Uuid::new_v4(),
        fund_id,
        name: req.name,
        description: req.description,
        status: SessionStatus::Inactive,
        allowed_symbols: req.allowed_symbols.unwrap_or_default(),
        allowed_venues: req.allowed_venues.unwrap_or_default(),
        max_orders_per_minute: req.max_orders_per_minute.unwrap_or(60),
        max_position_value_usd: req.max_position_value_usd.unwrap_or(dec!(1000000)),
        max_daily_loss_usd: req.max_daily_loss_usd.unwrap_or(dec!(50000)),
        orders_executed: 0,
        total_volume_usd: dec!(0),
        realized_pnl: dec!(0),
        started_at: None,
        stopped_at: None,
        created_at: now,
        updated_at: now,
    };
    
    match state.db.create_session(&session).await {
        Ok(created) => {
            info!(session_id = %created.id, name = %created.name, "Trading session created");
            
            Ok((StatusCode::CREATED, Json(SessionResponse {
                id: created.id,
                name: created.name,
                description: created.description,
                status: created.status,
                allowed_symbols: created.allowed_symbols,
                allowed_venues: created.allowed_venues,
                max_orders_per_minute: created.max_orders_per_minute,
                max_position_value_usd: created.max_position_value_usd,
                max_daily_loss_usd: created.max_daily_loss_usd,
                orders_executed: created.orders_executed,
                total_volume_usd: created.total_volume_usd,
                realized_pnl: created.realized_pnl,
                started_at: created.started_at,
                stopped_at: created.stopped_at,
                created_at: created.created_at,
            })))
        }
        Err(e) => {
            error!(error = %e, "Failed to create session");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to create session".to_string(),
                    code: "CREATE_SESSION_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Get session by ID
#[instrument(skip(state))]
pub async fn get_session(
    State(state): State<AppState>,
    Path(id): Path<Uuid>,
) -> Result<Json<SessionResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.db.get_session(id).await {
        Ok(Some(s)) => {
            Ok(Json(SessionResponse {
                id: s.id,
                name: s.name,
                description: s.description,
                status: s.status,
                allowed_symbols: s.allowed_symbols,
                allowed_venues: s.allowed_venues,
                max_orders_per_minute: s.max_orders_per_minute,
                max_position_value_usd: s.max_position_value_usd,
                max_daily_loss_usd: s.max_daily_loss_usd,
                orders_executed: s.orders_executed,
                total_volume_usd: s.total_volume_usd,
                realized_pnl: s.realized_pnl,
                started_at: s.started_at,
                stopped_at: s.stopped_at,
                created_at: s.created_at,
            }))
        }
        Ok(None) => Err((
            StatusCode::NOT_FOUND,
            Json(ErrorResponse {
                error: format!("Session not found: {}", id),
                code: "SESSION_NOT_FOUND".to_string(),
                details: None,
                request_id: None,
                timestamp: Utc::now(),
            }),
        )),
        Err(e) => {
            error!(error = %e, session_id = %id, "Failed to get session");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get session".to_string(),
                    code: "GET_SESSION_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Start a trading session
#[instrument(skip(state))]
pub async fn start_session(
    State(state): State<AppState>,
    Path(id): Path<Uuid>,
) -> Result<Json<SessionResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.db.update_session_status(id, SessionStatus::Active).await {
        Ok(s) => {
            info!(session_id = %id, "Trading session started");
            
            Ok(Json(SessionResponse {
                id: s.id,
                name: s.name,
                description: s.description,
                status: s.status,
                allowed_symbols: s.allowed_symbols,
                allowed_venues: s.allowed_venues,
                max_orders_per_minute: s.max_orders_per_minute,
                max_position_value_usd: s.max_position_value_usd,
                max_daily_loss_usd: s.max_daily_loss_usd,
                orders_executed: s.orders_executed,
                total_volume_usd: s.total_volume_usd,
                realized_pnl: s.realized_pnl,
                started_at: s.started_at,
                stopped_at: s.stopped_at,
                created_at: s.created_at,
            }))
        }
        Err(e) => {
            error!(error = %e, session_id = %id, "Failed to start session");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to start session".to_string(),
                    code: "START_SESSION_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Stop a trading session
#[instrument(skip(state))]
pub async fn stop_session(
    State(state): State<AppState>,
    Path(id): Path<Uuid>,
) -> Result<Json<SessionResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.db.update_session_status(id, SessionStatus::Stopped).await {
        Ok(s) => {
            info!(session_id = %id, "Trading session stopped");
            
            Ok(Json(SessionResponse {
                id: s.id,
                name: s.name,
                description: s.description,
                status: s.status,
                allowed_symbols: s.allowed_symbols,
                allowed_venues: s.allowed_venues,
                max_orders_per_minute: s.max_orders_per_minute,
                max_position_value_usd: s.max_position_value_usd,
                max_daily_loss_usd: s.max_daily_loss_usd,
                orders_executed: s.orders_executed,
                total_volume_usd: s.total_volume_usd,
                realized_pnl: s.realized_pnl,
                started_at: s.started_at,
                stopped_at: s.stopped_at,
                created_at: s.created_at,
            }))
        }
        Err(e) => {
            error!(error = %e, session_id = %id, "Failed to stop session");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to stop session".to_string(),
                    code: "STOP_SESSION_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Pause a trading session
#[instrument(skip(state))]
pub async fn pause_session(
    State(state): State<AppState>,
    Path(id): Path<Uuid>,
) -> Result<Json<SessionResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.db.update_session_status(id, SessionStatus::Paused).await {
        Ok(s) => {
            info!(session_id = %id, "Trading session paused");
            
            Ok(Json(SessionResponse {
                id: s.id,
                name: s.name,
                description: s.description,
                status: s.status,
                allowed_symbols: s.allowed_symbols,
                allowed_venues: s.allowed_venues,
                max_orders_per_minute: s.max_orders_per_minute,
                max_position_value_usd: s.max_position_value_usd,
                max_daily_loss_usd: s.max_daily_loss_usd,
                orders_executed: s.orders_executed,
                total_volume_usd: s.total_volume_usd,
                realized_pnl: s.realized_pnl,
                started_at: s.started_at,
                stopped_at: s.stopped_at,
                created_at: s.created_at,
            }))
        }
        Err(e) => {
            error!(error = %e, session_id = %id, "Failed to pause session");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to pause session".to_string(),
                    code: "PAUSE_SESSION_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}
