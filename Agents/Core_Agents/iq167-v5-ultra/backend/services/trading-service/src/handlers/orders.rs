//! Order Handlers - REST API endpoints for order management
//!
//! Handles HTTP requests for creating, retrieving, updating, and canceling orders.

use axum::{
    extract::{Path, Query, State},
    http::StatusCode,
    Json,
};
use tracing::{info, error, instrument};
use uuid::Uuid;

use crate::models::*;
use crate::AppState;

/// List orders with optional filters
#[instrument(skip(state))]
pub async fn list_orders(
    State(state): State<AppState>,
    Query(query): Query<OrderQuery>,
) -> Result<Json<OrderListResponse>, (StatusCode, Json<ErrorResponse>)> {
    // TODO: Get fund_id from JWT claims
    let fund_id = Uuid::nil(); // Placeholder
    
    match state.order_service.list_orders(fund_id, &query).await {
        Ok(response) => Ok(Json(response)),
        Err(e) => {
            error!(error = %e, "Failed to list orders");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to list orders".to_string(),
                    code: "LIST_ORDERS_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: chrono::Utc::now(),
                }),
            ))
        }
    }
}

/// Create a new order
#[instrument(skip(state, req))]
pub async fn create_order(
    State(state): State<AppState>,
    Json(req): Json<CreateOrderRequest>,
) -> Result<(StatusCode, Json<OrderResponse>), (StatusCode, Json<ErrorResponse>)> {
    // TODO: Get fund_id and user_id from JWT claims
    let fund_id = Uuid::nil();
    let user_id = Uuid::nil();
    
    // Validate request
    if let Err(e) = validate_create_order_request(&req) {
        return Err((
            StatusCode::BAD_REQUEST,
            Json(ErrorResponse {
                error: "Validation failed".to_string(),
                code: "VALIDATION_ERROR".to_string(),
                details: Some(serde_json::json!({ "errors": e })),
                request_id: None,
                timestamp: chrono::Utc::now(),
            }),
        ));
    }
    
    match state.order_service.create_order(fund_id, user_id, req).await {
        Ok(order) => {
            let response = state.order_service.order_to_response(order);
            Ok((StatusCode::CREATED, Json(response)))
        }
        Err(e) => {
            error!(error = %e, "Failed to create order");
            
            let (status, code) = if e.to_string().contains("Duplicate") {
                (StatusCode::CONFLICT, "DUPLICATE_ORDER")
            } else if e.to_string().contains("Invalid") || e.to_string().contains("Validation") {
                (StatusCode::BAD_REQUEST, "VALIDATION_ERROR")
            } else {
                (StatusCode::INTERNAL_SERVER_ERROR, "CREATE_ORDER_FAILED")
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

/// Get order by ID
#[instrument(skip(state))]
pub async fn get_order(
    State(state): State<AppState>,
    Path(id): Path<Uuid>,
) -> Result<Json<OrderResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.order_service.get_order(id).await {
        Ok(Some(order)) => {
            let response = state.order_service.order_to_response(order);
            Ok(Json(response))
        }
        Ok(None) => Err((
            StatusCode::NOT_FOUND,
            Json(ErrorResponse {
                error: format!("Order not found: {}", id),
                code: "ORDER_NOT_FOUND".to_string(),
                details: None,
                request_id: None,
                timestamp: chrono::Utc::now(),
            }),
        )),
        Err(e) => {
            error!(error = %e, order_id = %id, "Failed to get order");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get order".to_string(),
                    code: "GET_ORDER_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: chrono::Utc::now(),
                }),
            ))
        }
    }
}

/// Update an order
#[instrument(skip(state, req))]
pub async fn update_order(
    State(state): State<AppState>,
    Path(id): Path<Uuid>,
    Json(req): Json<UpdateOrderRequest>,
) -> Result<Json<OrderResponse>, (StatusCode, Json<ErrorResponse>)> {
    let fund_id = Uuid::nil(); // TODO: Get from JWT
    
    match state.order_service.update_order(id, fund_id, req).await {
        Ok(order) => {
            let response = state.order_service.order_to_response(order);
            Ok(Json(response))
        }
        Err(e) => {
            error!(error = %e, order_id = %id, "Failed to update order");
            
            let (status, code) = if e.to_string().contains("not found") {
                (StatusCode::NOT_FOUND, "ORDER_NOT_FOUND")
            } else if e.to_string().contains("Cannot modify") {
                (StatusCode::CONFLICT, "ORDER_NOT_MODIFIABLE")
            } else {
                (StatusCode::INTERNAL_SERVER_ERROR, "UPDATE_ORDER_FAILED")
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

/// Cancel an order
#[instrument(skip(state))]
pub async fn cancel_order(
    State(state): State<AppState>,
    Path(id): Path<Uuid>,
    Json(req): Json<CancelOrderRequest>,
) -> Result<Json<OrderResponse>, (StatusCode, Json<ErrorResponse>)> {
    let fund_id = Uuid::nil(); // TODO: Get from JWT
    
    match state.order_service.cancel_order(id, fund_id, req.reason).await {
        Ok(order) => {
            let response = state.order_service.order_to_response(order);
            Ok(Json(response))
        }
        Err(e) => {
            error!(error = %e, order_id = %id, "Failed to cancel order");
            
            let (status, code) = if e.to_string().contains("not found") {
                (StatusCode::NOT_FOUND, "ORDER_NOT_FOUND")
            } else if e.to_string().contains("Cannot cancel") {
                (StatusCode::CONFLICT, "ORDER_NOT_CANCELLABLE")
            } else {
                (StatusCode::INTERNAL_SERVER_ERROR, "CANCEL_ORDER_FAILED")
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

/// Get fills for an order
#[instrument(skip(state))]
pub async fn get_order_fills(
    State(state): State<AppState>,
    Path(id): Path<Uuid>,
) -> Result<Json<Vec<FillResponse>>, (StatusCode, Json<ErrorResponse>)> {
    match state.order_service.get_order_fills(id).await {
        Ok(fills) => {
            let responses: Vec<FillResponse> = fills.into_iter().map(|f| FillResponse {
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
            
            Ok(Json(responses))
        }
        Err(e) => {
            error!(error = %e, order_id = %id, "Failed to get order fills");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get order fills".to_string(),
                    code: "GET_FILLS_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: chrono::Utc::now(),
                }),
            ))
        }
    }
}

/// Create bulk orders
#[instrument(skip(state, req))]
pub async fn create_bulk_orders(
    State(state): State<AppState>,
    Json(req): Json<BulkOrderRequest>,
) -> Result<Json<BulkOrderResponse>, (StatusCode, Json<ErrorResponse>)> {
    let fund_id = Uuid::nil();
    let user_id = Uuid::nil();
    
    let mut created = Vec::new();
    let mut failed = Vec::new();
    
    for (index, order_req) in req.orders.into_iter().enumerate() {
        let client_order_id = order_req.client_order_id.clone();
        
        match state.order_service.create_order(fund_id, user_id, order_req).await {
            Ok(order) => {
                created.push(state.order_service.order_to_response(order));
            }
            Err(e) => {
                failed.push(BulkOrderFailure {
                    client_order_id,
                    index,
                    error: e.to_string(),
                    error_code: "CREATE_FAILED".to_string(),
                });
                
                // If atomic, rollback all created orders
                if req.atomic.unwrap_or(false) {
                    for order in &created {
                        let _ = state.order_service.cancel_order(
                            order.id,
                            fund_id,
                            Some("Atomic bulk order rollback".to_string()),
                        ).await;
                    }
                    
                    return Err((
                        StatusCode::BAD_REQUEST,
                        Json(ErrorResponse {
                            error: "Atomic bulk order failed, all orders rolled back".to_string(),
                            code: "ATOMIC_BULK_FAILED".to_string(),
                            details: Some(serde_json::json!({
                                "failed_index": index,
                                "error": e.to_string()
                            })),
                            request_id: None,
                            timestamp: chrono::Utc::now(),
                        }),
                    ));
                }
            }
        }
    }
    
    Ok(Json(BulkOrderResponse {
        total_created: created.len() as i32,
        total_failed: failed.len() as i32,
        created,
        failed,
    }))
}

/// Cancel bulk orders
#[instrument(skip(state, req))]
pub async fn cancel_bulk_orders(
    State(state): State<AppState>,
    Json(req): Json<BulkCancelRequest>,
) -> Result<Json<serde_json::Value>, (StatusCode, Json<ErrorResponse>)> {
    let fund_id = Uuid::nil();
    
    match state.order_service.cancel_bulk_orders(fund_id, req).await {
        Ok(count) => {
            Ok(Json(serde_json::json!({
                "cancelled_count": count,
                "message": format!("Successfully cancelled {} orders", count)
            })))
        }
        Err(e) => {
            error!(error = %e, "Failed to cancel bulk orders");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to cancel bulk orders".to_string(),
                    code: "BULK_CANCEL_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: chrono::Utc::now(),
                }),
            ))
        }
    }
}

/// Validate create order request
fn validate_create_order_request(req: &CreateOrderRequest) -> Result<(), Vec<String>> {
    let mut errors = Vec::new();
    
    if req.symbol.is_empty() {
        errors.push("symbol is required".to_string());
    }
    
    if req.quantity <= rust_decimal::Decimal::ZERO {
        errors.push("quantity must be positive".to_string());
    }
    
    // Validate price for limit orders
    match req.order_type {
        crate::domain::OrderType::Limit | crate::domain::OrderType::StopLimit => {
            if req.price.is_none() {
                errors.push("price is required for limit orders".to_string());
            }
        }
        _ => {}
    }
    
    // Validate stop price for stop orders
    match req.order_type {
        crate::domain::OrderType::StopLoss | 
        crate::domain::OrderType::StopLimit | 
        crate::domain::OrderType::TakeProfit => {
            if req.stop_price.is_none() {
                errors.push("stop_price is required for stop orders".to_string());
            }
        }
        _ => {}
    }
    
    if errors.is_empty() {
        Ok(())
    } else {
        Err(errors)
    }
}
