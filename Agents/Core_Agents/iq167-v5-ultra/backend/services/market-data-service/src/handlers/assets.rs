//! Assets Handlers

use axum::{
    extract::{Path, Query, State},
    http::StatusCode,
    Json,
};
use chrono::Utc;
use tracing::{error, instrument};

use crate::models::*;
use crate::AppState;

/// List all assets
#[instrument(skip(state))]
pub async fn list_assets(
    State(state): State<AppState>,
) -> Result<Json<AssetListResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.db.list_assets(None).await {
        Ok(assets) => {
            let responses: Vec<AssetResponse> = assets.into_iter()
                .map(|a| AssetResponse {
                    id: a.id,
                    symbol: a.symbol,
                    name: a.name,
                    asset_class: format!("{:?}", a.asset_class).to_lowercase(),
                    decimals: a.decimals,
                    contract_address: a.contract_address,
                    chain: a.chain,
                    logo_url: a.logo_url,
                    market_cap_rank: a.market_cap_rank,
                    is_active: a.is_active,
                })
                .collect();
            
            Ok(Json(AssetListResponse {
                count: responses.len(),
                assets: responses,
            }))
        }
        Err(e) => {
            error!(error = %e, "Failed to list assets");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to list assets".to_string(),
                    code: "LIST_ASSETS_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Get asset by symbol
#[instrument(skip(state))]
pub async fn get_asset(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
) -> Result<Json<AssetResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.db.get_asset(&symbol).await {
        Ok(Some(a)) => Ok(Json(AssetResponse {
            id: a.id,
            symbol: a.symbol,
            name: a.name,
            asset_class: format!("{:?}", a.asset_class).to_lowercase(),
            decimals: a.decimals,
            contract_address: a.contract_address,
            chain: a.chain,
            logo_url: a.logo_url,
            market_cap_rank: a.market_cap_rank,
            is_active: a.is_active,
        })),
        Ok(None) => Err((
            StatusCode::NOT_FOUND,
            Json(ErrorResponse {
                error: format!("Asset not found: {}", symbol),
                code: "ASSET_NOT_FOUND".to_string(),
                details: None,
                request_id: None,
                timestamp: Utc::now(),
            }),
        )),
        Err(e) => {
            error!(error = %e, symbol = %symbol, "Failed to get asset");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get asset".to_string(),
                    code: "GET_ASSET_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// List all symbols
#[instrument(skip(state))]
pub async fn list_symbols(
    State(state): State<AppState>,
) -> Result<Json<SymbolListResponse>, (StatusCode, Json<ErrorResponse>)> {
    match state.db.list_symbols(None).await {
        Ok(symbols) => {
            let responses: Vec<SymbolResponse> = symbols.into_iter()
                .map(|s| SymbolResponse {
                    symbol: s.symbol,
                    base_asset: s.base_asset,
                    quote_asset: s.quote_asset,
                    asset_class: format!("{:?}", s.asset_class).to_lowercase(),
                    min_quantity: s.min_quantity,
                    max_quantity: s.max_quantity,
                    quantity_precision: s.quantity_precision,
                    price_precision: s.price_precision,
                    min_notional: s.min_notional,
                    providers: s.providers,
                    is_active: s.is_active,
                })
                .collect();
            
            Ok(Json(SymbolListResponse {
                count: responses.len(),
                symbols: responses,
            }))
        }
        Err(e) => {
            error!(error = %e, "Failed to list symbols");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to list symbols".to_string(),
                    code: "LIST_SYMBOLS_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}

/// Search symbols
#[instrument(skip(state))]
pub async fn search_symbols(
    State(state): State<AppState>,
    Query(query): Query<SymbolSearchQuery>,
) -> Result<Json<SymbolSearchResponse>, (StatusCode, Json<ErrorResponse>)> {
    if query.q.is_empty() {
        return Err((
            StatusCode::BAD_REQUEST,
            Json(ErrorResponse {
                error: "Search query is required".to_string(),
                code: "VALIDATION_ERROR".to_string(),
                details: None,
                request_id: None,
                timestamp: Utc::now(),
            }),
        ));
    }
    
    let limit = query.limit.unwrap_or(20).min(100);
    
    match state.db.search_symbols(&query.q, limit).await {
        Ok(symbols) => {
            let results: Vec<SymbolResponse> = symbols.into_iter()
                .map(|s| SymbolResponse {
                    symbol: s.symbol,
                    base_asset: s.base_asset,
                    quote_asset: s.quote_asset,
                    asset_class: format!("{:?}", s.asset_class).to_lowercase(),
                    min_quantity: s.min_quantity,
                    max_quantity: s.max_quantity,
                    quantity_precision: s.quantity_precision,
                    price_precision: s.price_precision,
                    min_notional: s.min_notional,
                    providers: s.providers,
                    is_active: s.is_active,
                })
                .collect();
            
            Ok(Json(SymbolSearchResponse {
                query: query.q,
                count: results.len(),
                results,
            }))
        }
        Err(e) => {
            error!(error = %e, "Failed to search symbols");
            Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to search symbols".to_string(),
                    code: "SEARCH_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ))
        }
    }
}
