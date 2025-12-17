//! Technical Indicators Handlers

use axum::{
    extract::{Path, Query, State},
    http::StatusCode,
    Json,
};
use chrono::Utc;
use rust_decimal::Decimal;
use rust_decimal_macros::dec;
use std::sync::Arc;
use tracing::{error, instrument};

use crate::models::*;
use crate::services::OhlcvService;
use crate::AppState;

/// Get all technical indicators for a symbol
#[instrument(skip(state))]
pub async fn get_indicators(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
    Query(query): Query<IndicatorQuery>,
) -> Result<Json<IndicatorsResponse>, (StatusCode, Json<ErrorResponse>)> {
    let timeframe = query.timeframe.as_deref().unwrap_or("1h");
    
    // Get OHLCV data for calculations
    let ohlcv = match state.ohlcv_service.get_ohlcv(&symbol, timeframe, None, None, 200, None).await {
        Ok(data) => data,
        Err(e) => {
            error!(error = %e, symbol = %symbol, "Failed to get OHLCV for indicators");
            return Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get data for indicators".to_string(),
                    code: "INDICATORS_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ));
        }
    };
    
    if ohlcv.candles.is_empty() {
        return Err((
            StatusCode::NOT_FOUND,
            Json(ErrorResponse {
                error: format!("No data available for: {}", symbol),
                code: "NO_DATA".to_string(),
                details: None,
                request_id: None,
                timestamp: Utc::now(),
            }),
        ));
    }
    
    let closes: Vec<f64> = ohlcv.candles.iter()
        .rev()
        .map(|c| c.close.to_string().parse().unwrap_or(0.0))
        .collect();
    
    // Calculate SMAs
    let sma_20 = calculate_sma(&closes, 20);
    let sma_50 = calculate_sma(&closes, 50);
    let sma_200 = calculate_sma(&closes, 200);
    
    // Calculate EMAs
    let ema_9 = calculate_ema(&closes, 9);
    let ema_21 = calculate_ema(&closes, 21);
    let ema_55 = calculate_ema(&closes, 55);
    
    // Calculate RSI
    let rsi_14 = calculate_rsi(&closes, 14);
    
    Ok(Json(IndicatorsResponse {
        symbol,
        timeframe: timeframe.to_string(),
        sma_20,
        sma_50,
        sma_200,
        ema_9,
        ema_21,
        ema_55,
        rsi_14,
        macd: None,  // Would need more complex calculation
        bollinger: None,
        atr_14: None,
        timestamp: Utc::now(),
    }))
}

/// Get SMA for a symbol
#[instrument(skip(state))]
pub async fn get_sma(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
    Query(query): Query<IndicatorQuery>,
) -> Result<Json<SmaResponse>, (StatusCode, Json<ErrorResponse>)> {
    let period = query.period.unwrap_or(20);
    let timeframe = query.timeframe.as_deref().unwrap_or("1h");
    let limit = query.limit.unwrap_or(50).min(200);
    
    let ohlcv = match state.ohlcv_service.get_ohlcv(&symbol, timeframe, None, None, period + limit, None).await {
        Ok(data) => data,
        Err(e) => {
            return Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get data".to_string(),
                    code: "SMA_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ));
        }
    };
    
    let closes: Vec<f64> = ohlcv.candles.iter()
        .rev()
        .map(|c| c.close.to_string().parse().unwrap_or(0.0))
        .collect();
    
    let mut values = Vec::new();
    for i in (period as usize - 1)..closes.len().min(limit as usize + period as usize - 1) {
        let sum: f64 = closes[i - period as usize + 1..=i].iter().sum();
        let sma = Decimal::try_from(sum / period as f64).unwrap_or(dec!(0));
        
        values.push(IndicatorValueResponse {
            value: sma,
            timestamp: ohlcv.candles.get(ohlcv.candles.len() - 1 - i).map(|c| c.close_time).unwrap_or(Utc::now()),
        });
    }
    
    Ok(Json(SmaResponse {
        symbol,
        period,
        values,
    }))
}

/// Get EMA for a symbol
#[instrument(skip(state))]
pub async fn get_ema(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
    Query(query): Query<IndicatorQuery>,
) -> Result<Json<EmaResponse>, (StatusCode, Json<ErrorResponse>)> {
    let period = query.period.unwrap_or(20);
    let timeframe = query.timeframe.as_deref().unwrap_or("1h");
    let limit = query.limit.unwrap_or(50).min(200);
    
    let ohlcv = match state.ohlcv_service.get_ohlcv(&symbol, timeframe, None, None, period * 2 + limit, None).await {
        Ok(data) => data,
        Err(e) => {
            return Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get data".to_string(),
                    code: "EMA_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ));
        }
    };
    
    let closes: Vec<f64> = ohlcv.candles.iter()
        .rev()
        .map(|c| c.close.to_string().parse().unwrap_or(0.0))
        .collect();
    
    if closes.len() < period as usize {
        return Err((
            StatusCode::BAD_REQUEST,
            Json(ErrorResponse {
                error: "Not enough data for EMA calculation".to_string(),
                code: "INSUFFICIENT_DATA".to_string(),
                details: None,
                request_id: None,
                timestamp: Utc::now(),
            }),
        ));
    }
    
    let multiplier = 2.0 / (period as f64 + 1.0);
    let initial_sma: f64 = closes[0..period as usize].iter().sum::<f64>() / period as f64;
    
    let mut ema = initial_sma;
    let mut values = Vec::new();
    
    for (i, close) in closes.iter().enumerate().skip(period as usize - 1) {
        ema = (close - ema) * multiplier + ema;
        
        if i >= closes.len().saturating_sub(limit as usize) {
            values.push(IndicatorValueResponse {
                value: Decimal::try_from(ema).unwrap_or(dec!(0)),
                timestamp: ohlcv.candles.get(closes.len() - 1 - i).map(|c| c.close_time).unwrap_or(Utc::now()),
            });
        }
    }
    
    values.reverse();
    
    Ok(Json(EmaResponse {
        symbol,
        period,
        values,
    }))
}

/// Get RSI for a symbol
#[instrument(skip(state))]
pub async fn get_rsi(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
    Query(query): Query<IndicatorQuery>,
) -> Result<Json<RsiResponse>, (StatusCode, Json<ErrorResponse>)> {
    let period = query.period.unwrap_or(14);
    let timeframe = query.timeframe.as_deref().unwrap_or("1h");
    let limit = query.limit.unwrap_or(50).min(200);
    
    let ohlcv = match state.ohlcv_service.get_ohlcv(&symbol, timeframe, None, None, period * 2 + limit, None).await {
        Ok(data) => data,
        Err(e) => {
            return Err((
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(ErrorResponse {
                    error: "Failed to get data".to_string(),
                    code: "RSI_FAILED".to_string(),
                    details: Some(serde_json::json!({ "message": e.to_string() })),
                    request_id: None,
                    timestamp: Utc::now(),
                }),
            ));
        }
    };
    
    let closes: Vec<f64> = ohlcv.candles.iter()
        .rev()
        .map(|c| c.close.to_string().parse().unwrap_or(0.0))
        .collect();
    
    if closes.len() < period as usize + 1 {
        return Err((
            StatusCode::BAD_REQUEST,
            Json(ErrorResponse {
                error: "Not enough data for RSI calculation".to_string(),
                code: "INSUFFICIENT_DATA".to_string(),
                details: None,
                request_id: None,
                timestamp: Utc::now(),
            }),
        ));
    }
    
    let mut gains = Vec::new();
    let mut losses = Vec::new();
    
    for i in 1..closes.len() {
        let change = closes[i] - closes[i - 1];
        if change > 0.0 {
            gains.push(change);
            losses.push(0.0);
        } else {
            gains.push(0.0);
            losses.push(-change);
        }
    }
    
    let mut values = Vec::new();
    let mut avg_gain: f64 = gains[0..period as usize].iter().sum::<f64>() / period as f64;
    let mut avg_loss: f64 = losses[0..period as usize].iter().sum::<f64>() / period as f64;
    
    for i in period as usize..gains.len() {
        avg_gain = (avg_gain * (period - 1) as f64 + gains[i]) / period as f64;
        avg_loss = (avg_loss * (period - 1) as f64 + losses[i]) / period as f64;
        
        let rs = if avg_loss > 0.0 { avg_gain / avg_loss } else { 100.0 };
        let rsi = 100.0 - (100.0 / (1.0 + rs));
        
        if i >= gains.len().saturating_sub(limit as usize) {
            let rsi_value = Decimal::try_from(rsi).unwrap_or(dec!(50));
            values.push(RsiValueResponse {
                value: rsi_value,
                overbought: rsi_value > dec!(70),
                oversold: rsi_value < dec!(30),
                timestamp: ohlcv.candles.get(gains.len() - i).map(|c| c.close_time).unwrap_or(Utc::now()),
            });
        }
    }
    
    values.reverse();
    
    Ok(Json(RsiResponse {
        symbol,
        period,
        values,
    }))
}

/// Get MACD for a symbol
#[instrument(skip(state))]
pub async fn get_macd(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
    Query(query): Query<IndicatorQuery>,
) -> Result<Json<serde_json::Value>, (StatusCode, Json<ErrorResponse>)> {
    let timeframe = query.timeframe.as_deref().unwrap_or("1h");
    
    // Placeholder - would need full MACD calculation
    Ok(Json(serde_json::json!({
        "symbol": symbol,
        "timeframe": timeframe,
        "fast_period": 12,
        "slow_period": 26,
        "signal_period": 9,
        "values": [],
        "message": "MACD calculation requires more data"
    })))
}

/// Get Bollinger Bands for a symbol
#[instrument(skip(state))]
pub async fn get_bollinger(
    State(state): State<AppState>,
    Path(symbol): Path<String>,
    Query(query): Query<IndicatorQuery>,
) -> Result<Json<serde_json::Value>, (StatusCode, Json<ErrorResponse>)> {
    let period = query.period.unwrap_or(20);
    let timeframe = query.timeframe.as_deref().unwrap_or("1h");
    
    // Placeholder - would need full Bollinger calculation
    Ok(Json(serde_json::json!({
        "symbol": symbol,
        "timeframe": timeframe,
        "period": period,
        "std_dev": 2.0,
        "values": [],
        "message": "Bollinger Bands calculation requires more data"
    })))
}

// Helper functions for calculations
fn calculate_sma(closes: &[f64], period: usize) -> Option<Decimal> {
    if closes.len() < period {
        return None;
    }
    let sum: f64 = closes[closes.len() - period..].iter().sum();
    Decimal::try_from(sum / period as f64).ok()
}

fn calculate_ema(closes: &[f64], period: usize) -> Option<Decimal> {
    if closes.len() < period {
        return None;
    }
    
    let multiplier = 2.0 / (period as f64 + 1.0);
    let initial_sma: f64 = closes[0..period].iter().sum::<f64>() / period as f64;
    
    let mut ema = initial_sma;
    for close in closes.iter().skip(period) {
        ema = (close - ema) * multiplier + ema;
    }
    
    Decimal::try_from(ema).ok()
}

fn calculate_rsi(closes: &[f64], period: usize) -> Option<Decimal> {
    if closes.len() < period + 1 {
        return None;
    }
    
    let mut gains = Vec::new();
    let mut losses = Vec::new();
    
    for i in 1..closes.len() {
        let change = closes[i] - closes[i - 1];
        if change > 0.0 {
            gains.push(change);
            losses.push(0.0);
        } else {
            gains.push(0.0);
            losses.push(-change);
        }
    }
    
    let mut avg_gain: f64 = gains[0..period].iter().sum::<f64>() / period as f64;
    let mut avg_loss: f64 = losses[0..period].iter().sum::<f64>() / period as f64;
    
    for i in period..gains.len() {
        avg_gain = (avg_gain * (period - 1) as f64 + gains[i]) / period as f64;
        avg_loss = (avg_loss * (period - 1) as f64 + losses[i]) / period as f64;
    }
    
    let rs = if avg_loss > 0.0 { avg_gain / avg_loss } else { 100.0 };
    let rsi = 100.0 - (100.0 / (1.0 + rs));
    
    Decimal::try_from(rsi).ok()
}
